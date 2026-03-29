"""Conversational agent service."""

from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select
from sqlalchemy.orm.attributes import flag_modified
import uuid
from typing import Optional, Dict, List
from datetime import datetime, timezone
import base64

from app.models.agent import AgentSession, AgentMessage
from app.models.situation import Situation
from app.providers.stt.azure_multilingual import AzureMultilingualSTTProvider
from app.providers.llm.gemini import GeminiProvider
from app.providers.tts.azure import AzureTTSProvider
from app.services.error_analyzer import ErrorAnalyzer

class AgentService:
    """Service for managing conversational agent sessions."""
    
    def __init__(self):
        self.stt_provider = AzureMultilingualSTTProvider()
        self.llm_provider = GeminiProvider()
        self.tts_provider = AzureTTSProvider()
        self.error_analyzer = ErrorAnalyzer()
    
    async def create_session(
        self,
        db: AsyncSession,
        user_id: uuid.UUID,
        session_type: str,
        situation_id: Optional[uuid.UUID] = None
    ) -> AgentSession:
        """Create a new agent conversation session."""
        
        situation_name = None
        if situation_id:
            result = await db.execute(
                select(Situation).where(Situation.id == situation_id)
            )
            situation = result.scalar_one_or_none()
            if situation:
                situation_name = situation.name_en
        
        session = AgentSession(
            user_id=user_id,
            session_type=session_type,
            situation_id=situation_id,
            situation_name=situation_name
        )
        
        db.add(session)
        await db.commit()
        await db.refresh(session)
        
        return session
    
    async def get_session(
        self,
        db: AsyncSession,
        session_id: uuid.UUID
    ) -> Optional[AgentSession]:
        """Get agent session by ID."""
        result = await db.execute(
            select(AgentSession).where(AgentSession.id == session_id)
        )
        return result.scalar_one_or_none()
    
    async def get_situation_context(
        self,
        db: AsyncSession,
        situation_id: uuid.UUID
    ) -> Optional[Dict]:
        """Get situation context for agent."""
        result = await db.execute(
            select(Situation).where(Situation.id == situation_id)
        )
        situation = result.scalar_one_or_none()
        
        if not situation:
            return None
        
        return {
            "name": situation.name_en,
            "name_tamil": situation.name_ta,
            "description": situation.description,
            "goal": f"Help user practice {situation.name_en.lower()} conversation",
            "vocabulary": situation.vocabulary or [],
            "difficulty": situation.difficulty
        }
    
    async def get_user_error_context(
        self,
        db: AsyncSession,
        user_id: uuid.UUID
    ) -> Dict:
        """Get user's error profile for context."""
        profile = await self.error_analyzer.get_user_error_profile(db, user_id)
        
        if not profile:
            return {
                "weak_words": [],
                "average_score": 0.0,
                "total_attempts": 0
            }
        
        return {
            "weak_words": [w["word"] for w in profile.weak_words[:10]],
            "average_score": profile.average_score,
            "total_attempts": profile.total_attempts
        }
    
    async def process_user_audio(
        self,
        db: AsyncSession,
        session_id: uuid.UUID,
        audio_data: bytes
    ) -> Dict:
        """
        Process user audio input and generate agent response.
        
        Returns complete response with audio, text, and teaching feedback.
        """
        
        # Get session
        session = await self.get_session(db, session_id)
        if not session:
            raise ValueError("Session not found")
        
        # Step 1: Transcribe with language detection
        transcription = await self.stt_provider.transcribe_with_detection(
            audio_data=audio_data,
            primary_language="ta-IN",
            secondary_language="en-US"
        )
        
        # Step 2: Get context
        situation_context = None
        if session.situation_id:
            situation_context = await self.get_situation_context(
                db, 
                session.situation_id
            )
        
        user_profile = await self.get_user_error_context(db, session.user_id)
        
        # Step 4: Analyze pronunciation (if Tamil was spoken)
        pronunciation_score = None
        if transcription.language == "ta-IN" or transcription.has_code_switching:
            # For now, use confidence as score
            # In future, can add more sophisticated analysis
            pronunciation_score = transcription.confidence * 100

        # Step 3: Log user message
        user_message = {
            "role": "user",
            "tamil": transcription.text,
            "detected_language": transcription.language,
            "confidence": transcription.confidence,
            "has_code_switching": transcription.has_code_switching,
            "segments": transcription.segments,
            "score": pronunciation_score,  # ✅ ADDED SCORE HERE
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        session.messages.append(user_message)
        flag_modified(session, "messages")
        session.total_turns += 1
        
        # Step 5: Check if input is empty
        if not transcription.text or not transcription.text.strip():
            print("⚠️ Transcription empty, skipping LLM generation")
            agent_response = {
                "tamil": "மன்னிக்கவும், நான் கேட்கவில்லை.",
                "english": "Sorry, I didn't hear that.",
                "transliteration": "mannikkavum, naan ketkavillai.",
                "teaching_tip": "Try speaking clearly into the microphone.",
                "new_vocabulary": []
            }
        else:
            # Generate response with Gemini
            agent_response = await self.llm_provider.generate_conversation_response(
                user_input=transcription.text,
                conversation_history=session.messages,
                situation_context=situation_context,
                user_profile=user_profile
            )
        
        # Step 6: Convert response to speech
        tts_result = await self.tts_provider.synthesize_with_visemes(
            text=agent_response["tamil"],
            language="ta-IN",
            audio_format="mp3"
        )
        
        # Convert audio to base64
        audio_base64 = base64.b64encode(tts_result.audio_data).decode('utf-8')
        
        # Step 7: Log agent message
        agent_message = {
            "role": "assistant",
            "tamil": agent_response["tamil"],
            "english": agent_response["english"],
            "transliteration": agent_response["transliteration"],
            "teaching_tip": agent_response.get("teaching_tip"),
            "timestamp": datetime.now(timezone.utc).isoformat()
        }
        session.messages.append(agent_message)
        flag_modified(session, "messages")
        
        # Step 8: Update session stats
        session.words_practiced.extend(agent_response.get("new_vocabulary", []))
        flag_modified(session, "words_practiced")
        if pronunciation_score:
            # Update average score
            total_scores = sum(
                msg.get("score", 0) for msg in session.messages 
                if msg["role"] == "user" and msg.get("score")
            )
            score_count = sum(
                1 for msg in session.messages 
                if msg["role"] == "user" and msg.get("score")
            )
            if score_count > 0:
                session.average_score = total_scores / score_count
        
        await db.commit()
        await db.refresh(session)
        
        # Return complete response
        return {
            "tamil": agent_response["tamil"],
            "english": agent_response["english"],
            "transliteration": agent_response["transliteration"],
            "audio_base64": audio_base64,
            "visemes": tts_result.visemes,
            "teaching_tip": agent_response.get("teaching_tip"),
            "new_vocabulary": agent_response.get("new_vocabulary", []),
            "user_score": pronunciation_score,
            "user_transcription": transcription.text,
            "detected_language": transcription.language,
            "has_code_switching": transcription.has_code_switching
        }
    
        return session
    
    async def end_session(
        self,
        db: AsyncSession,
        session_id: uuid.UUID
    ) -> AgentSession:
        """End an agent session and generate summary."""
        
        session = await self.get_session(db, session_id)
        if not session:
            raise ValueError("Session not found")
        
        session.status = "completed"
        session.ended_at = datetime.now(timezone.utc)
        
        # Ensure started_at is timezone aware
        if session.started_at.tzinfo is None:
             session.started_at = session.started_at.replace(tzinfo=timezone.utc)

        session.duration_seconds = int(
            (session.ended_at - session.started_at).total_seconds()
        )
        
        # Calculate final score
        final_score = session.average_score or 0.0
        
        # Record progress for this situation
        if session.situation_id:
            try:
                from app.services.progress_service import ProgressService
                progress_service = ProgressService()
                
                # Mark as completed if they actually conversed (e.g. > 2 turns)
                is_completed = session.total_turns >= 2
                session.goal_completed = is_completed
                
                print(f"📈 Ending Session: Updating progress for situation {session.situation_id}. Completed={is_completed}, Score={final_score}")
                
                await progress_service.record_attempt(
                    db=db,
                    user_id=session.user_id,
                    situation_id=session.situation_id,
                    content_type="conversation",
                    score=final_score,
                    content_id=None, # Represents the whole situation/conversation
                    completed=is_completed
                )
            except Exception as e:
                print(f"⚠️ Failed to update progress ending session: {e}")

        await db.commit()
        await db.refresh(session)
        
        return session