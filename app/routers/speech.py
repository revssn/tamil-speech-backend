"""Speech routes for TTS, STT, and pronunciation evaluation."""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import Response
from sqlalchemy.ext.asyncio import AsyncSession
from typing import Optional
import uuid

from app.database import get_session
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.speech_service import get_speech_service
from app.services.error_analyzer import ErrorAnalyzer
from pydantic import BaseModel

router = APIRouter(prefix="/speech", tags=["Speech"])


class TTSRequest(BaseModel):
    """Request model for text-to-speech."""
    text: str
    language: str = "ta-IN"
    voice: Optional[str] = None
    audio_format: str = "wav"
    include_visemes: bool = False


class TTSResponse(BaseModel):
    """Response model for text-to-speech."""
    text: str
    audio_format: str
    duration: float
    visemes: Optional[list] = None
class VisemeRequest(BaseModel):
    """Request model for viseme generation."""
    text: str
    language: str = "ta-IN"
    voice: Optional[str] = None


class VisemeResponse(BaseModel):
    """Response model for viseme data."""
    visemes: list
    text: str

class TranscriptionResponse(BaseModel):
    """Response model for speech transcription."""
    text: str
    confidence: float
    language: str
    duration: Optional[float]


class EvaluationResponse(BaseModel):
    """Response model for pronunciation evaluation."""
    expected_text: str
    spoken_text: str
    confidence: float
    score: float
    similarity: float
    is_perfect: bool
    feedback: str


@router.post("/tts", response_model=TTSResponse)
async def text_to_speech(
    request: TTSRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Convert text to speech.

    Synthesizes Tamil text to audio with optional viseme data for lip sync.
    """
    speech_service = get_speech_service()

    try:
        if request.include_visemes:
            result = await speech_service.synthesize_with_visemes(
                text=request.text,
                language=request.language,
                voice=request.voice,
                audio_format=request.audio_format
            )
        else:
            result = await speech_service.synthesize_speech(
                text=request.text,
                language=request.language,
                voice=request.voice,
                audio_format=request.audio_format
            )

        return TTSResponse(
            text=request.text,
            audio_format=result.audio_format,
            duration=result.duration,
            visemes=result.visemes
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS failed: {str(e)}")


@router.post("/tts/audio")
async def text_to_speech_audio(
    text: str = Form(...),
    language: str = Form("ta-IN"),
    voice: Optional[str] = Form(None),
    audio_format: str = Form("wav"),
    current_user: User = Depends(get_current_user)
):
    """
    Convert text to speech and return audio file directly.

    Returns the audio file as a binary response.
    """
    speech_service = get_speech_service()

    try:
        result = await speech_service.synthesize_speech(
            text=text,
            language=language,
            voice=voice,
            audio_format=audio_format
        )

        # Determine media type
        media_type = "audio/mpeg" if audio_format == "mp3" else "audio/wav"

        return Response(
            content=result.audio_data,
            media_type=media_type,
            headers={
                "Content-Disposition": f"attachment; filename=speech.{audio_format}"
            }
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"TTS failed: {str(e)}")

@router.post("/viseme", response_model=VisemeResponse)
async def generate_viseme(
    request: VisemeRequest,
    current_user: User = Depends(get_current_user)
):
    """
    Generate viseme data for lip-sync animation.
    
    Returns viseme timing data without audio for lighter requests.
    """
    speech_service = get_speech_service()
    
    try:
        result = await speech_service.synthesize_with_visemes(
            text=request.text,
            language=request.language,
            voice=request.voice,
            audio_format="wav"  # Format doesn't matter for viseme-only
        )
        
        return VisemeResponse(
            visemes=result.visemes if result.visemes else [],
            text=request.text
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Viseme generation failed: {str(e)}")
@router.post("/transcribe", response_model=TranscriptionResponse)
async def transcribe_audio(
    audio: UploadFile = File(...),
    language: str = Form("ta-IN"),
    current_user: User = Depends(get_current_user)
):
    """
    Transcribe audio to text.

    Upload an audio file to get the Tamil text transcription.
    """
    speech_service = get_speech_service()

    try:
        # Read audio file
        audio_data = await audio.read()

        # Get audio format from filename
        audio_format = audio.filename.split(".")[-1] if audio.filename else "wav"

        # Transcribe
        result = await speech_service.transcribe_audio(
            audio_data=audio_data,
            language=language,
            audio_format=audio_format
        )

        return TranscriptionResponse(
            text=result.text,
            confidence=result.confidence,
            language=result.language,
            duration=result.duration
        )

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Transcription failed: {str(e)}")


@router.post("/evaluate", response_model=EvaluationResponse)
async def evaluate_pronunciation(
    audio: UploadFile = File(...),
    expected_text: str = Form(...),
    language: str = Form("ta-IN"),
    situation_id: Optional[str] = Form(None),
    content_type: str = Form("word"),  # New: word, phrase, conversation
    content_id: Optional[str] = Form(None),  # New: for progress tracking
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """
    Evaluate pronunciation by comparing audio to expected text.

    Upload audio and provide the expected text to get a pronunciation score.
    Automatically logs errors and updates progress tracking.
    """
    speech_service = get_speech_service()
    error_analyzer = ErrorAnalyzer()

    try:
        # Read audio file
        audio_data = await audio.read()

        # Get audio format
        audio_format = audio.filename.split(".")[-1] if audio.filename else "wav"

        # Log incoming request data for debugging
        print(f"🎤 Evaluate Request: expected='{expected_text}', situation='{situation_id}', content='{content_id}'")

        # Evaluate pronunciation
        evaluation = await speech_service.evaluate_pronunciation(
            audio_data=audio_data,
            expected_text=expected_text,
            language=language
        )
        
        print(f"📊 Evaluation Score: {evaluation['score']}, Type: {content_type}")

        # Log error for analysis (don't let this crash the evaluation)
        try:
            situation_uuid = None
            if situation_id:
                try:
                    situation_uuid = uuid.UUID(situation_id)
                except ValueError:
                    # Not a UUID, try to find by name/key
                    print(f"⚠️ Invalid situation_id UUID: {situation_id}. Attempting lookup by name...")
                    from sqlalchemy import select
                    from app.models.situation import Situation
                    
                    # Known mapping from frontend ID to DB Name
                    SITUATION_MAPPING = {
                        "greetings_words": "Greeting Words",
                        "greetings_phrases": "Greeting Phrases", 
                        "greetings_sentences": "Full Sentences",
                        "greetings_paragraphs": "Introduction",
                        "daily_words": "Daily Words",
                        "daily_sentences": "Daily Sentences",
                        "family_words": "Family Members",
                        "family_sentences": "Family Sentences",
                        "seasons_words": "Season Names",
                        "seasons_sentences": "Weather Sentences",
                        "food_words": "Food Items",
                        "food_sentences": "Food Sentences",
                        "shop_words": "Shopping Words",
                         "shop_sentences": "Shopping Sentences"
                    }
                    
                    search_term = SITUATION_MAPPING.get(situation_id, situation_id)
                    
                    # Search by english name or category (common keys)
                    # We accept exact match or contains for flexibility
                    result = await db.execute(
                        select(Situation).where(
                            (Situation.name_en == search_term) | 
                            (Situation.name_en.ilike(f"%{search_term}%"))
                        )
                    )
                    situation = result.scalar_one_or_none()
                    
                    if situation:
                         situation_uuid = situation.id
                         print(f"✅ Found situation UUID {situation_uuid} for key '{situation_id}'")
                    else:
                         print(f"❌ Could not find situation for key '{situation_id}'")

            await error_analyzer.analyze_pronunciation_error(
                db=db,
                user_id=current_user.id,
                expected_text=expected_text,
                spoken_text=evaluation["spoken_text"],
                situation_id=situation_uuid,
                audio_duration=None
            )
        except Exception as log_err:
            import traceback
            traceback.print_exc()
            print(f"Warning: Error logging failed: {log_err}")

        # Update progress if situation_id is provided
        try:
            if situation_id and situation_uuid:
                from app.services.progress_service import ProgressService
                progress_service = ProgressService()
                
                # Use expected_text as content_id if not provided, for word practice
                final_content_id = content_id
                if not final_content_id and content_type == "word":
                     final_content_id = expected_text
                
                # Lower threshold slightly to 80% to be friendlier
                completed = evaluation["score"] >= 80.0
                
                print(f"📈 Updating Progress: situ={situation_uuid}, id={final_content_id}, completed={completed}")
                
                await progress_service.record_attempt(
                    db=db,
                    user_id=current_user.id,
                    situation_id=situation_uuid,
                    content_type=content_type,
                    score=evaluation["score"],
                    content_id=final_content_id,
                    completed=completed
                )
            else:
                print("⚠️ Skipping progress: No situation_id provided")

        except Exception as prog_err:
            import traceback
            traceback.print_exc()
            print(f"Warning: Progress tracking failed: {prog_err}")

        return EvaluationResponse(**evaluation)

    except Exception as e:
        import traceback
        traceback.print_exc()
        raise HTTPException(
            status_code=500,
            detail=f"Pronunciation evaluation failed: {str(e)}"
        )