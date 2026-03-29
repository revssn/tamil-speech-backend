"""Simple REST-based chat endpoint for conversational agent.

No WebSockets, no sessions. The frontend maintains chat history
and sends it with each request. Clean and reliable.
"""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional, List, Dict
import base64
import json
import traceback

from app.database import get_session
from app.models.user import User
from app.routers.auth import get_current_user
from app.providers.stt.azure_multilingual import AzureMultilingualSTTProvider
from app.providers.llm.gemini import GeminiProvider
from app.providers.tts.azure import AzureTTSProvider
from pydantic import BaseModel

router = APIRouter(prefix="/chat", tags=["Chat"])


class ChatMessage(BaseModel):
    role: str  # "user" or "assistant"
    text: str  # Tamil text
    english: Optional[str] = None


class ChatRequest(BaseModel):
    audio_base64: str
    history: List[ChatMessage] = []
    situation: Optional[str] = None  # e.g. "restaurant", "shopping"


class ChatResponse(BaseModel):
    # User's speech
    user_text: str
    user_language: str
    
    # Agent's response
    tamil: str
    english: str
    transliteration: str
    teaching_tip: Optional[str] = None
    
    # Audio of agent's response
    audio_base64: str
    
    # Updated history for the frontend to store
    history: List[dict]


@router.post("/send", response_model=ChatResponse)
async def chat_send(
    request: ChatRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Send audio + chat history, get back agent response + audio.
    
    Flow:
    1. Transcribe user audio (Azure STT)
    2. Send transcription + history to Gemini
    3. Convert Gemini response to speech (Azure TTS)
    4. Return everything
    """
    
    stt = AzureMultilingualSTTProvider()
    llm = GeminiProvider()
    tts = AzureTTSProvider()
    
    # 1. Decode and transcribe audio
    print(f"📨 Request history size: {len(request.history)}")
    try:
        audio_data = base64.b64decode(request.audio_base64)
        print(f"🎤 Received audio: {len(audio_data)} bytes")
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid audio data: {e}")
    
    try:
        transcription = await stt.transcribe_with_detection(
            audio_data=audio_data,
            primary_language="ta-IN",
            secondary_language="en-US"
        )
        user_text = transcription.text
        user_language = transcription.language
        print(f"📝 Transcribed: '{user_text}' (lang={user_language}, conf={transcription.confidence})")
        
        if not user_text.strip():
            raise HTTPException(
                status_code=400, 
                detail="Could not understand speech. Please try speaking again."
            )
    except HTTPException:
        raise
    except Exception as e:
        print(f"❌ STT Error: {e}")
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Speech recognition failed: {e}")
    
    # 2. Build conversation history for Gemini
    history_for_llm = []
    for msg in request.history:
        history_for_llm.append({
            "role": msg.role,
            "tamil": msg.text,
            "english": msg.english or ""
        })
    
    # Add current user message
    history_for_llm.append({
        "role": "user",
        "tamil": user_text,
        "english": ""
    })
    
    # Build situation context
    situation_context = None
    if request.situation:
        situation_context = {
            "name": request.situation,
            "goal": f"Help user practice {request.situation} conversation",
            "vocabulary": [],
            "difficulty": "beginner"
        }
    
    # 3. Generate response with Gemini
    try:
        agent_response = await llm.generate_conversation_response(
            user_input=user_text,
            conversation_history=history_for_llm,
            situation_context=situation_context,
            user_profile=None
        )
        print(f"🤖 Gemini response: {agent_response.get('tamil', 'EMPTY')}")
    except Exception as e:
        print(f"❌ LLM Error: {e}")
        traceback.print_exc()
        # Return a meaningful fallback instead of crashing
        agent_response = {
            "tamil": "வணக்கம்! நான் புரிந்துகொண்டேன்.",
            "english": "Hello! I understood.",
            "transliteration": "vanakkam! naan purindhukonDen.",
            "teaching_tip": None,
            "new_vocabulary": []
        }
    
    # 4. Convert response to speech
    try:
        tts_result = await tts.synthesize(
            text=agent_response["tamil"],
            language="ta-IN",
            audio_format="mp3"
        )
        audio_base64 = base64.b64encode(tts_result.audio_data).decode('utf-8')
        print(f"🔊 TTS generated: {len(tts_result.audio_data)} bytes")
    except Exception as e:
        print(f"❌ TTS Error: {e}")
        traceback.print_exc()
        audio_base64 = ""
    
    # 5. Build updated history
    updated_history = [msg.dict() for msg in request.history]
    updated_history.append({
        "role": "user",
        "text": user_text,
        "english": None
    })
    updated_history.append({
        "role": "assistant",
        "text": agent_response["tamil"],
        "english": agent_response.get("english", "")
    })
    
    return ChatResponse(
        user_text=user_text,
        user_language=user_language,
        tamil=agent_response["tamil"],
        english=agent_response.get("english", ""),
        transliteration=agent_response.get("transliteration", ""),
        teaching_tip=agent_response.get("teaching_tip"),
        audio_base64=audio_base64,
        history=updated_history
    )
