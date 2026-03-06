import os
import sys
import time
from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from openai import AzureOpenAI
from deep_translator import GoogleTranslator

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.azure_config import *

class ChatbotEngine:
    def __init__(self):
        self.openai_client = AzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_KEY,
            api_version=AZURE_OPENAI_API_VERSION  # Uses config value consistently
        )
        self.search_credential = AzureKeyCredential(AZURE_SEARCH_KEY)

    # ============================================================
    # TRANSLATION
    # ============================================================
    def translate_text(self, text, target_lang='en'):
        try:
            if not text or len(text) < 2:
                return text
            translator = GoogleTranslator(source='auto', target=target_lang)
            return translator.translate(text)
        except Exception as e:
            print(f"Translation error: {e}")
            return text

    def detect_arabic(self, text):
        return any('\u0600' <= char <= '\u06FF' for char in text)

    # ============================================================
    # SEARCH
    # ============================================================
    def search_domain(self, query, domain, top_k=3):
        index_name = INDEXES.get(domain)
        if not index_name:
            return [], []
        try:
            search_client = SearchClient(
                endpoint=AZURE_SEARCH_ENDPOINT,
                index_name=index_name,
                credential=self.search_credential
            )
            results = search_client.search(
                search_text=query,
                top=top_k,
                select=["content", "title", "source", "source_url"]
            )
            contexts = []
            sources = []
            for result in results:
                if result.get('content'):
                    contexts.append(result['content'])
                source_info = {
                    'title': result.get('title', 'Unknown'),
                    'filename': result.get('source', ''),
                    'url': result.get('source_url', ''),
                    'domain': domain
                }
                if source_info not in sources:
                    sources.append(source_info)
            return contexts, sources
        except Exception as e:
            print(f"Search error for domain {domain}: {e}")
            return [], []

    def search_multi_domain(self, query, primary_domain='licensing'):
        """Search across all domains with priority ordering"""
        all_contexts = []
        all_sources = []

        # Priority 1: Primary selected domain
        if primary_domain not in ('general', 'compliance'):
            contexts, sources = self.search_domain(query, primary_domain, top_k=3)
            all_contexts.extend(contexts)
            all_sources.extend(sources)

        # Priority 2: ADGM Compliance (general ADGM knowledge)
        contexts, sources = self.search_domain(query, 'compliance', top_k=2)
        all_contexts.extend(contexts)
        all_sources.extend(sources)

        # Priority 3: General Finance (baseline)
        contexts, sources = self.search_domain(query, 'general', top_k=2)
        all_contexts.extend(contexts)
        all_sources.extend(sources)

        return all_contexts, all_sources

    # ============================================================
    # AI GENERATION
    # ============================================================
    def generate_answer(self, query, contexts, conversation_context=""):
        if not contexts:
            return None
        context_text = "\n\n".join([f"Context {i+1}:\n{ctx}" for i, ctx in enumerate(contexts[:5])])
        system_prompt = """You are an ADGM financial regulations expert assistant.

Rules:
- Answer ONLY based on the provided regulatory documents
- Be concise: 2-3 sentences or clear bullet points
- Be professional and precise
- If the context is insufficient, clearly say so
- Use conversation history to understand follow-up questions"""

        user_prompt = f"""{conversation_context}
Current Question: {query}

Reference Documents:
{context_text}

Answer:"""

        try:
            response = self.openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=MAX_TOKENS,
                temperature=TEMPERATURE
            )
            return response.choices[0].message.content
        except Exception as e:
            return f"Error generating answer: {str(e)}"

    def get_confidence_score(self, question, answer, contexts):
        """Score answer quality after generation"""
        if not contexts or not answer or answer.startswith("Error"):
            return 0
        try:
            response = self.openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {
                        "role": "system",
                        "content": "You are an evaluator. Given a question and answer, respond with ONLY a number between 0-100. 0=completely wrong or irrelevant, 100=perfectly and accurately answered."
                    },
                    {
                        "role": "user",
                        "content": f"Question: {question}\n\nAnswer: {answer}\n\nScore (0-100):"
                    }
                ],
                max_tokens=5,
                temperature=0
            )
            score_text = response.choices[0].message.content.strip()
            digits = ''.join(filter(str.isdigit, score_text))
            score = int(digits) if digits else 50
            return min(max(score, 0), 100)
        except:
            return 50

    def get_followup_questions(self, question, answer, domain):
        """Generate 3 contextual follow-up questions"""
        try:
            response = self.openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {
                        "role": "system",
                        "content": "Generate exactly 3 short, relevant follow-up questions a user might ask next about this ADGM regulatory topic. Return ONLY the questions, one per line, no numbering, no extra text."
                    },
                    {
                        "role": "user",
                        "content": f"Domain: {domain}\nQuestion: {question}\nAnswer: {answer}\n\nGenerate 3 follow-up questions:"
                    }
                ],
                max_tokens=120,
                temperature=0.7
            )
            questions = response.choices[0].message.content.strip().split('\n')
            return [q.strip() for q in questions if q.strip() and len(q.strip()) > 5][:3]
        except:
            return [
                "What are the specific requirements?",
                "How long does this process take?",
                "What documents are needed?"
            ]

    # ============================================================
    # MAIN ASK METHOD
    # ============================================================
    def ask(self, question, domain='licensing', translate_to_arabic=False, session_id=None, conversation_context=""):
        start_time = time.time()

        # Arabic input detection and translation
        if self.detect_arabic(question):
            question = self.translate_text(question, 'en')
            translate_to_arabic = True  # Auto-set output to Arabic

        # Search documents across priority levels
        contexts, sources = self.search_multi_domain(question, domain)

        if contexts:
            # Always generate answer if documents found
            answer = self.generate_answer(question, contexts, conversation_context)
            answer_source = "ADGM Official Documents"

            # Score quality AFTER generating
            confidence = self.get_confidence_score(question, answer, contexts)

            if confidence >= HIGH_CONFIDENCE:
                answer_source = "ADGM Official Documents"
                answer_level = "high"
            elif confidence >= LOW_CONFIDENCE:
                answer_source = "ADGM Documents + General Finance"
                answer_level = "medium"
            else:
                answer_source = "Limited Coverage - Verify at ADGM"
                answer_level = "low"
                answer = answer + "\n\n⚠️ Low confidence answer - please verify at www.adgm.com"
        else:
            answer = "No relevant ADGM documents found for this query. Please visit www.adgm.com or contact ADGM directly."
            answer_source = "No documents found"
            answer_level = "none"
            confidence = 0

        # Generate follow-up questions
        followup_questions = []
        if answer_level in ["high", "medium", "low"]:
            followup_questions = self.get_followup_questions(question, answer, domain)

        # Translate output to Arabic if needed
        if translate_to_arabic and answer:
            answer = self.translate_text(answer, 'ar')

        return {
            "answer": answer,
            "sources": sources,
            "confidence": confidence,
            "answer_level": answer_level,
            "answer_source": answer_source,
            "followup_questions": followup_questions,
            "response_time": round(time.time() - start_time, 2),
            "domain": domain
        }
