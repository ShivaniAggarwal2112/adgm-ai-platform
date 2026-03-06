import os
import sys
import json
from openai import AzureOpenAI
import PyPDF2

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.azure_config import AZURE_OPENAI_ENDPOINT, AZURE_OPENAI_KEY, AZURE_OPENAI_DEPLOYMENT, AZURE_OPENAI_API_VERSION

class DocumentIntelligence:
    def __init__(self):
        self.openai_client = AzureOpenAI(
            azure_endpoint=AZURE_OPENAI_ENDPOINT,
            api_key=AZURE_OPENAI_KEY,
            api_version=AZURE_OPENAI_API_VERSION
        )
    
    def extract_from_business_plan(self, pdf_file):
        try:
            text = self._extract_pdf_text(pdf_file)
            if not text or len(text) < 100:
                return {'success': False, 'error': 'Could not extract text from PDF'}
            
            system_prompt = """You are a data extraction expert. Extract information from the business plan text and return ONLY a valid JSON object with these exact fields. Use null for missing values. Do not include any markdown, explanations, or code blocks - ONLY the raw JSON object:

    {"entity_name": "string or null", "parent_company": "string or null", "activities": [], "capital_available": 0, "ceo_name": "string or null", "cfo_name": "string or null", "mlro_name": "string or null", "contact_email": "string or null", "contact_phone": "string or null"}"""
            
            response = self.openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Business plan text:\n\n{text[:6000]}"}
                ],
                max_tokens=600,
                temperature=0
            )
            
            result = response.choices[0].message.content.strip()
            
            # Clean up markdown if present
            if result.startswith('```'):
                lines = result.split('\n')
                result = '\n'.join([l for l in lines if not l.startswith('```')])
            
            # Remove any "json" label
            result = result.replace('json', '').strip()
            
            # Parse JSON
            data = json.loads(result)
            
            # Convert activities to list if string
            if isinstance(data.get('activities'), str):
                data['activities'] = [data['activities']]
            
            return {'success': True, 'data': data}
            
        except json.JSONDecodeError as e:
            print(f"JSON Parse Error: {e}")
            print(f"Response was: {result[:200]}")
            return {'success': False, 'error': 'Could not parse extracted data', 'data': {}}
        except Exception as e:
            print(f"Extraction Error: {e}")
            return {'success': False, 'error': str(e), 'data': {}}
    
    def extract_from_company_cert(self, pdf_file):
        try:
            text = self._extract_pdf_text(pdf_file)
            system_prompt = """Extract company details. Return ONLY valid JSON:
{"entity_name":"string","company_jurisdiction":"string","registration_number":"string or null"}"""
            
            response = self.openai_client.chat.completions.create(
                model=AZURE_OPENAI_DEPLOYMENT,
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"Extract:\n{text[:4000]}"}
                ],
                max_tokens=200,
                temperature=0
            )
            
            result = response.choices[0].message.content.strip()
            if '```' in result:
                result = result.split('```')[1].replace('json','').strip()
            return {'success': True, 'data': json.loads(result)}
        except Exception as e:
            return {'success': False, 'error': str(e)}
    
    def _extract_pdf_text(self, pdf_file):
        try:
            temp_path = f"data/uploads/{pdf_file.filename}"
            os.makedirs('data/uploads', exist_ok=True)
            pdf_file.save(temp_path)
            
            with open(temp_path, 'rb') as f:
                reader = PyPDF2.PdfReader(f)
                text = ""
                for page in reader.pages:
                    text += page.extract_text()
            
            if os.path.exists(temp_path):
                os.remove(temp_path)
            return text
        except:
            return ""