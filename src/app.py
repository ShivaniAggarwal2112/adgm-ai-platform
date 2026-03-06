import os
import sys
import json
import uuid
from datetime import datetime
from flask import Flask, render_template, request, jsonify, session, redirect, send_file
from werkzeug.utils import secure_filename
from dotenv import load_dotenv

load_dotenv()
print("AZURE_OPENAI_KEY:", os.getenv('AZURE_OPENAI_KEY')[:10] if os.getenv('AZURE_OPENAI_KEY') else "NOT SET")

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from config.azure_config import SECRET_KEY

# Import modules
from src.chatbot_engine import ChatbotEngine
from src.wizard_engine import WizardEngine
from src.pdf_generator import PDFGenerator

app = Flask(__name__)
app.secret_key = SECRET_KEY
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024
app.config['UPLOAD_FOLDER'] = 'data/uploads'

# Initialize engines
chatbot = ChatbotEngine()
wizard = WizardEngine()
pdf_gen = PDFGenerator()

# In-memory storage
sessions_data = {}

# ============================================================
# HOMEPAGE & NAVIGATION
# ============================================================

@app.route('/')
def home():
    """Landing page"""
    return render_template('pages/home.html')

@app.route('/chatbot')
def chatbot_page():
    """Chatbot interface"""
    if 'session_id' not in session:
        session['session_id'] = str(uuid.uuid4())
    return render_template('pages/chatbot.html')

@app.route('/wizard')
def wizard_home():
    """Wizard landing"""
    return render_template('pages/wizard_intro.html')

@app.route('/resources')
def resources():
    """Resource center"""
    return render_template('pages/resources.html')

@app.route('/login')
def login():
    """Login placeholder"""
    return render_template('pages/login_placeholder.html')

# ============================================================
# CHATBOT API
# ============================================================

@app.route('/api/chat', methods=['POST'])
def chat():
    """Handle chat messages"""
    data = request.get_json()
    question = data.get('question', '').strip()
    translate = data.get('translate_to_arabic', False)
    
    if not question:
        return jsonify({'error': 'No question'}), 400
    
    session_id = session.get('session_id', str(uuid.uuid4()))
    
    # Get conversation history
    history = sessions_data.get(session_id, {}).get('chat_history', [])
    context = "\n".join([f"User: {h['q']}\nBot: {h['a']}" for h in history[-5:]])
    
    try:
        # Use chatbot engine
        result = chatbot.ask(
            question=question,
            domain='licensing',
            translate_to_arabic=translate,
            session_id=session_id,
            conversation_context=context
        )
        
        # Store in history
        if session_id not in sessions_data:
            sessions_data[session_id] = {'chat_history': [], 'wizard_data': {}}
        sessions_data[session_id]['chat_history'].append({
            'q': question,
            'a': result['answer'],
            't': datetime.now().isoformat()
        })
        
        # Check if should suggest wizard
        if any(word in question.lower() for word in ['license', 'apply', 'application', 'gira']):
            result['suggest_wizard'] = True
        
        return jsonify(result)
        
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/chat/clear', methods=['POST'])
def clear_chat():
    """Clear chat history"""
    session_id = session.get('session_id')
    if session_id and session_id in sessions_data:
        sessions_data[session_id]['chat_history'] = []
    return jsonify({'status': 'cleared'})

# ============================================================
# WIZARD API
# ============================================================

@app.route('/wizard/start', methods=['POST'])
def wizard_start():
    """Initialize wizard"""
    session_id = session.get('session_id', str(uuid.uuid4()))
    session['session_id'] = session_id
    
    if session_id not in sessions_data:
        sessions_data[session_id] = {'chat_history': [], 'wizard_data': {}}
    
    sessions_data[session_id]['wizard_data'] = {
        'started': datetime.now().isoformat(),
        'current_step': 0,
        'data': {},
        'uploaded_files': [],
        'extracted_fields': []
    }
    
    return jsonify({'redirect': '/wizard/upload'})

@app.route('/wizard/upload')
def wizard_upload():
    """Smart upload page"""
    return render_template('pages/wizard_upload.html')

@app.route('/wizard/skip-upload', methods=['POST'])
def wizard_skip_upload():
    """Skip upload"""
    return jsonify({'redirect': '/wizard/step/1'})

@app.route('/wizard/process-uploads', methods=['POST'])
def wizard_process_uploads():
    """Process uploaded docs"""
    session_id = session.get('session_id')
    if not session_id:
        return jsonify({'error': 'No session'}), 400
    
    try:
        extracted = {}
        
        if 'business_plan' in request.files and request.files['business_plan'].filename:
            result = wizard.doc_intel.extract_from_business_plan(request.files['business_plan'])
            if result.get('success') and result.get('data'):
                extracted.update(result['data'])
        
        if extracted:
            sessions_data[session_id]['wizard_data']['data'].update(extracted)
            sessions_data[session_id]['wizard_data']['extracted_fields'] = list(extracted.keys())
        
        return jsonify({
            'success': True,
            'extracted_count': len(extracted),
            'redirect': '/wizard/step/1'
        })
        
    except Exception as e:
        print(f"Upload error: {e}")
        return jsonify({
            'success': True,
            'extracted_count': 0,
            'redirect': '/wizard/step/1'
        })

@app.route('/wizard/step/<int:step_num>')
def wizard_step(step_num):
    """Show wizard step"""
    session_id = session.get('session_id')
    if not session_id or session_id not in sessions_data:
        return redirect('/wizard')
    
    wiz_data = sessions_data[session_id]['wizard_data']
    step_data = wizard.get_step(step_num)
    
    if not step_data:
        return "Invalid step", 404
    
    return render_template('pages/wizard_step.html',
        step=step_data,
        step_num=step_num,
        total_steps=8,
        saved_data=wiz_data['data'],
        extracted_fields=wiz_data.get('extracted_fields', [])
    )

@app.route('/wizard/save', methods=['POST'])
def wizard_save():
    """Save wizard step"""
    session_id = session.get('session_id')
    if not session_id:
        return jsonify({'error': 'No session'}), 400
    
    data = request.get_json()
    step_num = data.get('step')
    form_data = data.get('data')
    
    # Validate
    validation = wizard.validate_step(step_num, form_data)
    if not validation['valid']:
        return jsonify({'error': validation['message']}), 400
    
    # Save
    sessions_data[session_id]['wizard_data']['data'].update(form_data)
    sessions_data[session_id]['wizard_data']['current_step'] = step_num + 1
    
    if step_num == 8:
        return jsonify({'complete': True, 'redirect': '/wizard/complete'})
    
    return jsonify({'success': True, 'next_step': step_num + 1})

@app.route('/wizard/complete')
def wizard_complete():
    """Generate final outputs"""
    session_id = session.get('session_id')
    if not session_id:
        return redirect('/wizard')
    
    wiz_data = sessions_data[session_id]['wizard_data']['data']
    
    # Generate PDF
    try:
        pdf_path = pdf_gen.generate_gira(wiz_data, session_id)
        pdf_filename = os.path.basename(pdf_path)
    except Exception as e:
        print(f"PDF generation error: {e}")
        pdf_filename = None
    
    # Generate checklist
    checklist = wizard.generate_checklist(wiz_data)
    
    # Calculate fees
    fees = wizard.calculate_fees(wiz_data)
    
    return render_template('pages/wizard_complete.html',
        pdf_filename=pdf_filename,
        checklist=checklist,
        fees=fees,
        session=session
    )

@app.route('/wizard/download/<filename>')
def wizard_download(filename):
    """Download generated PDF"""
    filepath = os.path.join('data/generated', secure_filename(filename))
    if os.path.exists(filepath):
        return send_file(filepath, as_attachment=True, download_name='ADGM_GIRA_Application.pdf')
    return "File not found", 404

# ============================================================
# HEALTH
# ============================================================

@app.route('/health')
def health():
    return jsonify({
        'status': 'healthy',
        'service': 'ADGM AI Platform MVP2',
        'version': '2.0',
        'sessions': len(sessions_data)
    })

if __name__ == '__main__':
    os.makedirs('data/uploads', exist_ok=True)
    os.makedirs('data/generated', exist_ok=True)
    app.run(debug=False, host='0.0.0.0', port=5000)
