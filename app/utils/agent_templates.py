"""Pre-defined templates and situations for agent conversations."""

# Situation templates for structured conversations
SITUATION_TEMPLATES = {
    "restaurant": {
        "name": "Restaurant",
        "goal": "Successfully order food",
        "stages": [
            {
                "name": "greeting",
                "agent_prompts": [
                    "வணக்கம்! என்ன வேண்டும்?",
                    "வணக்கம்! உங்களுக்கு என்ன வேண்டும்?"
                ],
                "vocabulary": ["வணக்கம்", "வேண்டும்"],
                "expected_user": "greeting or order"
            },
            {
                "name": "order",
                "agent_prompts": [
                    "எத்தனை வேண்டும்?",
                    "வேறு ஏதாவது வேண்டுமா?"
                ],
                "vocabulary": ["இட்லி", "தோசை", "எத்தனை"],
                "expected_user": "quantity or confirmation"
            },
            {
                "name": "confirmation",
                "agent_prompts": [
                    "சரி! {item} வருகிறது.",
                    "நல்லது! உடனே கொண்டு வருகிறேன்."
                ],
                "vocabulary": ["சரி", "நல்லது"],
                "expected_user": "thanks"
            }
        ],
        "common_vocabulary": [
            {"tamil": "இட்லி", "english": "idli", "transliteration": "idli"},
            {"tamil": "தோசை", "english": "dosa", "transliteration": "dosai"},
            {"tamil": "வடை", "english": "vada", "transliteration": "vadai"},
            {"tamil": "சாம்பார்", "english": "sambar", "transliteration": "sambhar"},
            {"tamil": "வேண்டும்", "english": "want", "transliteration": "vendum"},
            {"tamil": "எத்தனை", "english": "how many", "transliteration": "ethanai"}
        ]
    },
    
    "shopping": {
        "name": "Shopping",
        "goal": "Successfully purchase items",
        "stages": [
            {
                "name": "browsing",
                "agent_prompts": [
                    "என்ன வாங்க வேண்டும்?",
                    "எது வேண்டும்?"
                ],
                "vocabulary": ["வாங்க", "வேண்டும்"],
                "expected_user": "item request"
            },
            {
                "name": "price",
                "agent_prompts": [
                    "இது {price} ரூபாய்.",
                    "விலை {price} ரூபாய்."
                ],
                "vocabulary": ["விலை", "ரூபாய்", "எவ்வளவு"],
                "expected_user": "price inquiry or purchase"
            }
        ],
        "common_vocabulary": [
            {"tamil": "வாங்க", "english": "buy", "transliteration": "vaanga"},
            {"tamil": "விலை", "english": "price", "transliteration": "vilai"},
            {"tamil": "ரூபாய்", "english": "rupees", "transliteration": "rupai"}
        ]
    },
    
    "greeting": {
        "name": "Greetings",
        "goal": "Exchange greetings and introductions",
        "stages": [
            {
                "name": "hello",
                "agent_prompts": [
                    "வணக்கம்!",
                    "வணக்கம்! எப்படி இருக்கிறீர்கள்?"
                ],
                "vocabulary": ["வணக்கம்", "எப்படி", "இருக்கிறீர்கள்"],
                "expected_user": "greeting response"
            },
            {
                "name": "introduction",
                "agent_prompts": [
                    "உங்கள் பெயர் என்ன?",
                    "எங்கே வசிக்கிறீர்கள்?"
                ],
                "vocabulary": ["பெயர்", "என்ன", "வசிக்கிறீர்கள்"],
                "expected_user": "personal info"
            }
        ],
        "common_vocabulary": [
            {"tamil": "வணக்கம்", "english": "hello", "transliteration": "vanakkam"},
            {"tamil": "நன்றி", "english": "thank you", "transliteration": "nandri"},
            {"tamil": "பெயர்", "english": "name", "transliteration": "peyar"}
        ]
    }
}


def get_situation_template(situation_name: str):
    """Get situation template by name."""
    return SITUATION_TEMPLATES.get(situation_name.lower())


def get_all_situation_names():
    """Get list of all available situations."""
    return list(SITUATION_TEMPLATES.keys())
