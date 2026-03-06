import json
import os
from src.document_intelligence import DocumentIntelligence

class WizardEngine:
    def __init__(self):
        with open('data/forms/gira_schema.json', 'r') as f:
            self.schema = json.load(f)
        self.doc_intel = DocumentIntelligence()
    
    def get_step(self, step_num):
        """Retrieve schema details for a specific step."""
        return next((s for s in self.schema['steps'] if s['step'] == step_num), None)
    
    def extract_from_uploads(self, files):
        """Extract data from uploaded business plan documents."""
        extracted = {}
        if 'business_plan' in files and files['business_plan'].filename:
            result = self.doc_intel.extract_from_business_plan(files['business_plan'])
            if result['success']:
                extracted.update(result['data'])
        return extracted
    
    def validate_step(self, step_num, data):
        """
        POC Validation: Skips file/repeatable fields, 
        ensures required text fields are present, 
        and validates activity selection in Step 3.
        """
        step = self.get_step(step_num)
        if not step:
            return {'valid': False, 'message': 'Invalid step'}
        
        # POC: Skip all file validations, only check text fields
        for field in step['fields']:
            if field.get('type') in ['file', 'repeatable']:
                continue
            if field.get('required') and not data.get(field['id']):
                return {'valid': False, 'message': f"{field['label']} is required"}
        
        # Step 3: Just check activities selected
        if step_num == 3:
            activities = [k for k in data.keys() if k.startswith('activity_') and data[k]]
            if not activities:
                return {'valid': False, 'message': 'Select at least one activity'}
        
        return {'valid': True}
    
    def generate_checklist(self, data):
        """Generate a document checklist based on applicant data."""
        checklist = {
            'mandatory': self.schema['required_documents']['all_applicants'].copy(),
            'conditional': []
        }
        
        if data.get('activity_banking'):
            checklist['conditional'].extend(self.schema['required_documents']['banking'])
        if data.get('entity_type') == 'Branch of Foreign Company':
            checklist['conditional'].extend(self.schema['required_documents']['branch'])
        
        return checklist
    
    def calculate_fees(self, data):
        """Calculate application and annual fees based on business activity."""
        base = 15000
        if data.get('activity_banking'):
            base = 50000
        elif data.get('activity_insurance'):
            base = 30000
        
        return {
            'application_fee': base,
            'annual_fee_estimate': int(base * 0.6),
            'total_first_year': int(base * 1.6)
        }
