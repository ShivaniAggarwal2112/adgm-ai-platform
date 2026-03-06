import os

# ============================================================
# AZURE OPENAI
# ============================================================
AZURE_OPENAI_ENDPOINT = os.getenv('AZURE_OPENAI_ENDPOINT', 'https://sagg-mlncd9b5-eastus2.cognitiveservices.azure.com/')
AZURE_OPENAI_KEY = os.getenv('AZURE_OPENAI_KEY', '')
AZURE_OPENAI_DEPLOYMENT = os.getenv('AZURE_OPENAI_DEPLOYMENT', 'gpt-5-chat')
AZURE_OPENAI_API_VERSION = os.getenv('AZURE_OPENAI_API_VERSION', '2024-02-01')

# ============================================================
# AZURE AI SEARCH
# ============================================================
AZURE_SEARCH_ENDPOINT = os.getenv('AZURE_SEARCH_ENDPOINT', 'https://finance-banking-bot-search.search.windows.net')
AZURE_SEARCH_KEY = os.getenv('AZURE_SEARCH_KEY', '')

INDEXES = {
    'general': 'general-finance-index',
    'licensing': 'adgm-licensing-index',
    'compliance': 'adgm-compliance-index',
    'digital_assets': 'adgm-digital-assets-index',
    'permanent_uploads': 'permanent-uploads-index'
}

# ============================================================
# REDIS CACHE
# ============================================================
REDIS_HOST = os.getenv('REDIS_HOST', 'knowledge-bot-redis.redis.cache.windows.net')
REDIS_PORT = int(os.getenv('REDIS_PORT', '6380'))
REDIS_PASSWORD = os.getenv('REDIS_PASSWORD', '')
REDIS_SSL = True
SESSION_EXPIRY_HOURS = 24
MAX_CONVERSATION_HISTORY = 10
FAQ_THRESHOLD = 10
FAQ_EXPIRY_HOURS = 24

# ============================================================
# APP SETTINGS
# ============================================================
SECRET_KEY = os.getenv('SECRET_KEY', 'change-this-in-production-use-long-random-string')
CHUNK_SIZE = 1000
CHUNK_OVERLAP = 200
MAX_TOKENS = 200
TEMPERATURE = 0.3
HIGH_CONFIDENCE = 70
LOW_CONFIDENCE = 30

# ============================================================
# FINANCE KEYWORDS
# ============================================================
FINANCE_KEYWORDS = [
    'bank', 'finance', 'regulation', 'compliance', 'license', 'kyc', 'aml',
    'capital', 'adgm', 'fsra', 'asset', 'wealth', 'fund', 'crypto', 'digital',
    'payment', 'insurance', 'investment', 'audit', 'risk', 'governance',
    'tax', 'securities', 'custody', 'clearing', 'settlement', 'fintech',
    'virtual', 'token', 'exchange', 'broker', 'dealer', 'advisor', 'manager'
]
