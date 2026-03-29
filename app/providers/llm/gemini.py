"""Google Gemini LLM provider for Tamil conversation generation."""

import google.generativeai as genai
import json
from typing import Optional, List, Dict
from app.config import settings
from app.providers.base import LLMProvider, LLMResponse


class GeminiProvider(LLMProvider):
    """Google Gemini LLM provider for Tamil conversations."""
    
    def __init__(self):
        self.api_key = settings.gemini_api_key
        
        if not self.api_key:
            raise ValueError("Gemini API key not configured")
        
        genai.configure(api_key=self.api_key)
        # Using 'gemini-flash-latest' to ensure we always get a valid model
        # The user has access to gemini-2.5-flash as well, so this should resolve correctly
        self.model = genai.GenerativeModel('gemini-flash-latest')

    async def generate(
        self,
        prompt: str,
        system_prompt: Optional[str] = None,
        max_tokens: int = 500,
        temperature: float = 0.7,
        **kwargs
    ) -> LLMResponse:
        full_prompt = prompt
        if system_prompt:
            full_prompt = f"{system_prompt}\n\n{prompt}"
            
        response = await self.model.generate_content_async(full_prompt)
        
        return LLMResponse(
            text=response.text,
            model="gemini-flash-latest",
            tokens_used=0,
            finish_reason="stop"
        )

    async def chat(
        self,
        messages: List[Dict[str, str]],
        system_prompt: Optional[str] = None,
        max_tokens: int = 500,
        temperature: float = 0.7,
        **kwargs
    ) -> LLMResponse:
        prompt = ""
        if system_prompt:
             prompt += f"System: {system_prompt}\n"
             
        for msg in messages:
            role = "User" if msg["role"] == "user" else "Model"
            prompt += f"{role}: {msg['content']}\n"
            
        response = await self.model.generate_content_async(prompt)
        
        return LLMResponse(
            text=response.text,
            model="gemini-flash-latest",
            tokens_used=0,
            finish_reason="stop"
        )
    
    async def generate_conversation_response(
        self,
        user_input: str,
        conversation_history: List[Dict],
        situation_context: Optional[Dict] = None,
        user_profile: Optional[Dict] = None,
        template_mode: bool = False
    ) -> Dict:
        """
        Generate a Tamil conversation response.
        
        Args:
            user_input: What the user just said
            conversation_history: Previous messages
            situation_context: Current situation info (restaurant, shopping, etc.)
            user_profile: User's error profile and weak words
            template_mode: If True, uses simpler templated responses
        
        Returns:
            {
                "tamil": "வணக்கம்! என்ன வேண்டும்?",
                "english": "Hello! What would you like?",
                "transliteration": "vanakkam! enna vendum?",
                "teaching_tip": "Optional pronunciation tip",
                "new_vocabulary": ["வணக்கம்", "வேண்டும்"]
            }
        """
        
        prompt = self._build_prompt(
            user_input=user_input,
            conversation_history=conversation_history,
            situation_context=situation_context,
            user_profile=user_profile,
            template_mode=template_mode
        )
        
        try:
            response = await self.model.generate_content_async(prompt)
            
            # Parse JSON response
            response_text = response.text.strip()
            print(f"🤖 Raw Gemini response:\n{response_text[:500]}")
            
            # Remove markdown code blocks if present
            if response_text.startswith("```json"):
                response_text = response_text[7:]
            if response_text.startswith("```"):
                response_text = response_text[3:]
            if response_text.endswith("```"):
                response_text = response_text[:-3]
            
            response_text = response_text.strip()
            
            result = json.loads(response_text)
            
            # Ensure all required fields
            return {
                "tamil": result.get("tamil", ""),
                "english": result.get("english", ""),
                "transliteration": result.get("transliteration", ""),
                "teaching_tip": result.get("teaching_tip"),
                "new_vocabulary": result.get("new_vocabulary", []),
                "goal_progress": result.get("goal_progress")
            }
        
        except json.JSONDecodeError as e:
            print(f"❌ Gemini JSON parse error: {e}")
            print(f"❌ Raw text was: {response_text[:300]}")
            # Try to extract useful info from non-JSON response
            return {
                "tamil": "மன்னிக்கவும், மீண்டும் சொல்லுங்கள்?",
                "english": "Sorry, can you say that again?",
                "transliteration": "mannikkavum, meendum sollungal?",
                "teaching_tip": None,
                "new_vocabulary": []
            }
        except Exception as e:
            import traceback
            print(f"❌ Gemini generation error: {type(e).__name__}: {e}")
            traceback.print_exc()
            
            # Print available models if not found
            if "not found" in str(e).lower() or "404" in str(e):
                try:
                    print("⚠️ Listing available models to debug:")
                    for m in genai.list_models():
                        if 'generateContent' in m.supported_generation_methods:
                            print(f"- {m.name}")
                except:
                    pass

            # Fallback response
            return {
                "tamil": "மன்னிக்கவும், மீண்டும் சொல்லுங்கள்?",
                "english": "Sorry, can you say that again?",
                "transliteration": "mannikkavum, meendum sollungal?",
                "teaching_tip": None,
                "new_vocabulary": []
            }
    
    def _build_prompt(
        self,
        user_input: str,
        conversation_history: List[Dict],
        situation_context: Optional[Dict],
        user_profile: Optional[Dict],
        template_mode: bool
    ) -> str:
        """Build the prompt for Gemini."""
        
        # Format conversation history
        history_text = ""
        for msg in conversation_history[-5:]:  # Last 5 messages for context
            role = "Teacher" if msg["role"] == "assistant" else "Student"
            history_text += f"{role}: {msg.get('tamil', '')} ({msg.get('english', '')})\n"
        
        # Format situation context
        situation_text = "General conversation"
        goal_text = "Help user practice Tamil"
        vocabulary = []
        
        if situation_context:
            situation_text = situation_context.get("name", "General")
            goal_text = situation_context.get("goal", "Practice Tamil")
            vocabulary = situation_context.get("vocabulary", [])
        
        # Format user profile
        weak_words = []
        if user_profile:
            weak_words = user_profile.get("weak_words", [])[:5]  # Top 5 weak words
        
        # Build prompt
        prompt = f"""You are a Tamil language teacher having a conversation with a beginner student.

SITUATION: {situation_text}
GOAL: {goal_text}
VOCABULARY TO USE: {', '.join(vocabulary) if vocabulary else 'General Tamil words'}

STUDENT PROFILE:
- Level: Beginner (doesn't know Tamil well)
- Weak words needing practice: {', '.join(weak_words) if weak_words else 'None identified yet'}

CONVERSATION SO FAR:
{history_text}

STUDENT JUST SAID: "{user_input}"

INSTRUCTIONS:
1. Respond naturally in Tamil as a friendly teacher
2. Keep sentences SHORT and SIMPLE (5-8 words max)
3. ALWAYS include English translation and romanized pronunciation
4. Use vocabulary from the situation context when possible
5. If student makes errors, gently encourage without explicit correction
6. Help guide toward the conversation goal
7. Introduce ONE new word at a time
8. Be encouraging and supportive

RESPOND in this EXACT JSON format (no markdown, pure JSON):
{{
    "tamil": "Your Tamil response in Tamil script",
    "english": "English translation",
    "transliteration": "romanized pronunciation (e.g., vanakkam)",
    "teaching_tip": "Optional: Brief pronunciation tip if needed",
    "new_vocabulary": ["list", "of", "new", "Tamil", "words", "used"],
    "goal_progress": "Optional: Comment on progress toward goal"
}}

Remember:
- Use Tamil script (தமிழ்) not romanized text
- Keep it simple for beginners
- Be encouraging
- Focus on conversation flow
"""
        
        return prompt