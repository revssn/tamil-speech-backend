import asyncio
import uuid
from app.database import get_session, create_db_and_tables as init_db
from app.models.situation import Situation
from sqlalchemy import select

# Data from learning_data.dart
SEED_DATA = [
    {
        "name_en": "Greeting Words",
        "name_ta": "வாழ்த்து வார்த்தைகள்",
        "description": "Basic greeting vocabulary",
        "difficulty": "beginner",
        "category": "greetings",
        "vocabulary": [
            {"tamil": "வணக்கம்", "english": "Hello", "phonetic": "vanakkam"},
            {"tamil": "நன்றி", "english": "Thank you", "phonetic": "nandri"},
            {"tamil": "மன்னிக்கவும்", "english": "Sorry", "phonetic": "mannikkavum"},
            {"tamil": "இல்லை", "english": "No", "phonetic": "illai"},
            {"tamil": "ஆம்", "english": "Yes", "phonetic": "aam"}
        ]
    },
    {
        "name_en": "Greeting Phrases",
        "name_ta": "வாழ்த்து சொற்றொடர்கள்",
        "description": "Common greeting phrases",
        "difficulty": "beginner",
        "category": "greetings",
        "vocabulary": [
            {"tamil": "நல்ல காலை", "english": "Good morning", "phonetic": "nalla kaalai"},
            {"tamil": "இனிய இரவு", "english": "Good night", "phonetic": "iniya iravu"},
            {"tamil": "பிறகு சந்திப்போம்", "english": "See you later", "phonetic": "piragu sandhippom"}
        ]
    },
    {
        "name_en": "Full Sentences",
        "name_ta": "முழு வாக்கியங்கள்",
        "description": "Complete greeting sentences",
        "difficulty": "beginner",
        "category": "greetings",
        "vocabulary": []
    },
    {
        "name_en": "Introduction",
        "name_ta": "அறிமுகம்",
        "description": "Introduce yourself",
        "difficulty": "beginner",
        "category": "greetings",
        "vocabulary": []
    },
    {
        "name_en": "Daily Words",
        "name_ta": "தினசரி வார்த்தைகள்",
        "description": "Everyday vocabulary",
        "difficulty": "intermediate",
        "category": "daily",
        "vocabulary": [
             {"tamil": "சாப்பிடு", "english": "Eat", "phonetic": "saappidu"},
             {"tamil": "குடி", "english": "Drink", "phonetic": "kudi"},
             {"tamil": "தூங்கு", "english": "Sleep", "phonetic": "thoongu"}
        ]
    },
     {
        "name_en": "Daily Sentences",
        "name_ta": "தினசரி வாக்கியங்கள்",
        "description": "Everyday sentences",
        "difficulty": "intermediate",
        "category": "daily",
        "vocabulary": []
    },
    {
        "name_en": "Family Members",
        "name_ta": "குடும்ப உறுப்பினர்கள்",
        "description": "Family vocabulary",
        "difficulty": "beginner",
        "category": "family",
        "vocabulary": [
             {"tamil": "அம்மா", "english": "Mother", "phonetic": "amma"},
             {"tamil": "அப்பா", "english": "Father", "phonetic": "appa"},
             {"tamil": "அண்ணா", "english": "Elder brother", "phonetic": "anna"},
             {"tamil": "அக்கா", "english": "Elder sister", "phonetic": "akka"}
        ]
    },
    {
        "name_en": "Family Sentences",
        "name_ta": "குடும்ப வாக்கியங்கள்",
        "description": "Talk about family",
        "difficulty": "beginner",
        "category": "family",
        "vocabulary": []
    },
    {
        "name_en": "Season Names",
        "name_ta": "பருவகால பெயர்கள்",
        "description": "Learn seasons",
        "difficulty": "intermediate",
        "category": "seasons",
        "vocabulary": [
            {"tamil": "கோடை", "english": "Summer", "phonetic": "kodai"},
            {"tamil": "குளிர்", "english": "Winter", "phonetic": "kulir"},
            {"tamil": "மழை", "english": "Rain", "phonetic": "mazhai"}
        ]
    },
    {
        "name_en": "Weather Sentences",
        "name_ta": "வானிலை வாக்கியங்கள்",
        "description": "Describe weather",
        "difficulty": "intermediate",
        "category": "seasons",
        "vocabulary": []
    },
    {
        "name_en": "Food Items",
        "name_ta": "உணவு பொருட்கள்",
        "description": "Common foods",
        "difficulty": "beginner",
        "category": "food",
        "vocabulary": [
             {"tamil": "சோறு", "english": "Rice", "phonetic": "soru"},
             {"tamil": "தண்ணீர்", "english": "Water", "phonetic": "thanneer"},
             {"tamil": "இட்லி", "english": "Idli", "phonetic": "idli"},
             {"tamil": "தோசை", "english": "Dosa", "phonetic": "dosai"},
             {"tamil": "வடை", "english": "Vada", "phonetic": "vadai"},
             {"tamil": "சாம்பார்", "english": "Sambar", "phonetic": "sambar"},
             {"tamil": "சட்னி", "english": "Chutney", "phonetic": "chutney"},
             {"tamil": "காபி", "english": "Coffee", "phonetic": "coffee"}
        ]
    },
    {
        "name_en": "Food Sentences",
        "name_ta": "உணவு வாக்கியங்கள்",
        "description": "Order and discuss food",
        "difficulty": "beginner",
        "category": "food",
        "vocabulary": []
    },
     {
        "name_en": "Shopping Words",
        "name_ta": "கடை வார்த்தைகள்",
        "description": "Words for shopping",
        "difficulty": "intermediate",
        "category": "shopping",
        "vocabulary": [
             {"tamil": "கடை", "english": "Shop", "phonetic": "kadai"},
             {"tamil": "வாங்க", "english": "Buy", "phonetic": "vaanga"},
             {"tamil": "விலை", "english": "Price", "phonetic": "vilai"},
             {"tamil": "ரூபாய்", "english": "Rupee", "phonetic": "rubai"},
             {"tamil": "எவ்வளவு", "english": "How much", "phonetic": "evvalavu"}
        ]
    },
    {
        "name_en": "Shopping Sentences",
        "name_ta": "கடை வாக்கியங்கள்",
        "description": "Ask for price and items",
        "difficulty": "intermediate",
        "category": "shopping",
        "vocabulary": []
    }
]

async def seed_data():
    print("Initializing database...")
    await init_db()
    
    print("Starting seed..." )
    async for session in get_session():
        # Check if data exists
        result = await session.execute(select(Situation))
        existing = result.scalars().all()
        
        if existing:
            print(f"Database already has {len(existing)} situations.")
            # We will merge/update if needed, or just skip. 
            # For this task, let's assume we want to ensure these specific ones exist.
            # But avoiding duplicates is key.
            existing_names = {s.name_en for s in existing}
        else:
            existing_names = set()

        for data in SEED_DATA:
            if data["name_en"] in existing_names:
                print(f"Skipping {data['name_en']} (already exists)")
                continue
                
            print(f"Adding {data['name_en']}...")
            situation = Situation(
                id=uuid.uuid4(),
                **data
            )
            session.add(situation)
        
        await session.commit()
        print("Seed completed!")
        break

if __name__ == "__main__":
    asyncio.run(seed_data())
