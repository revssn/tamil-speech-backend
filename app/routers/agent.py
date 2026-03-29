"""Agent conversation routes (REST endpoints)."""

from fastapi import APIRouter, Depends, HTTPException, UploadFile, File
from sqlalchemy.ext.asyncio import AsyncSession
from typing import List
import uuid

from app.database import get_session
from app.models.user import User
from app.models.agent import (
    AgentSession, 
    AgentSessionCreate,
    AgentResponse
)
from app.routers.auth import get_current_user
from app.services.agent_service import AgentService
from pydantic import BaseModel

router = APIRouter(prefix="/agent", tags=["Agent"])


class SessionResponse(BaseModel):
    """Response model for agent session."""
    id: str
    session_type: str
    situation_id: str | None
    situation_name: str | None
    status: str
    started_at: str
    total_turns: int
    average_score: float
    words_practiced: List[str]


class SessionSummary(BaseModel):
    """Summary of completed agent session."""
    id: str
    session_type: str
    situation_name: str | None
    duration_seconds: int
    total_turns: int
    average_score: float
    words_practiced: List[str]
    messages_count: int
    goal_completed: bool


@router.post("/sessions", response_model=SessionResponse)
async def create_agent_session(
    request: AgentSessionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """
    Create a new conversational agent session.
    
    Types:
    - "situation": Guided conversation with specific scenario (restaurant, shopping, etc.)
    - "free": Open-ended conversation practice
    """
    from sqlalchemy import select
    from app.models.situation import Situation
    
    agent_service = AgentService()
    
    try:
        # Resolve situation_id: could be UUID string, name/key, or None
        resolved_situation_id = None
        
        if request.situation_id:
            # Try parsing as UUID first
            try:
                resolved_situation_id = uuid.UUID(request.situation_id)
            except ValueError:
                # Not a UUID — look up by name/key in the database
                result = await db.execute(
                    select(Situation).where(
                        (Situation.name_en.ilike(f"%{request.situation_id}%")) |
                        (Situation.category.ilike(f"%{request.situation_id}%"))
                    )
                )
                situation = result.scalar_one_or_none()
                if situation:
                    resolved_situation_id = situation.id
                else:
                    # No matching situation found, proceed as free conversation
                    print(f"⚠️ No situation found for key: {request.situation_id}, using free mode")
        
        session = await agent_service.create_session(
            db=db,
            user_id=current_user.id,
            session_type=request.session_type,
            situation_id=resolved_situation_id
        )
        
        return SessionResponse(
            id=str(session.id),
            session_type=session.session_type,
            situation_id=str(session.situation_id) if session.situation_id else None,
            situation_name=session.situation_name,
            status=session.status,
            started_at=session.started_at.isoformat(),
            total_turns=session.total_turns,
            average_score=session.average_score,
            words_practiced=session.words_practiced
        )
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to create session: {str(e)}")


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_agent_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get agent session details."""
    agent_service = AgentService()
    
    try:
        session_uuid = uuid.UUID(session_id)
        session = await agent_service.get_session(db, session_uuid)
        
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if session.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized")
        
        return SessionResponse(
            id=str(session.id),
            session_type=session.session_type,
            situation_id=str(session.situation_id) if session.situation_id else None,
            situation_name=session.situation_name,
            status=session.status,
            started_at=session.started_at.isoformat(),
            total_turns=session.total_turns,
            average_score=session.average_score,
            words_practiced=session.words_practiced
        )
    
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid session ID")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get session: {str(e)}")


@router.post("/sessions/{session_id}/end", response_model=SessionSummary)
async def end_agent_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """End an agent session and get summary."""
    agent_service = AgentService()
    
    try:
        session_uuid = uuid.UUID(session_id)
        
        # Get session first to check ownership
        session = await agent_service.get_session(db, session_uuid)
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if session.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized")
        
        # End session
        session = await agent_service.end_session(db, session_uuid)
        
        return SessionSummary(
            id=str(session.id),
            session_type=session.session_type,
            situation_name=session.situation_name,
            duration_seconds=session.duration_seconds,
            total_turns=session.total_turns,
            average_score=session.average_score,
            words_practiced=list(set(session.words_practiced)),  # Unique words
            messages_count=len(session.messages),
            goal_completed=session.goal_completed
        )
    
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid session ID")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to end session: {str(e)}")


@router.get("/sessions/{session_id}/messages")
async def get_session_messages(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get all messages from a session."""
    agent_service = AgentService()
    
    try:
        session_uuid = uuid.UUID(session_id)
        session = await agent_service.get_session(db, session_uuid)
        
        if not session:
            raise HTTPException(status_code=404, detail="Session not found")
        
        if session.user_id != current_user.id:
            raise HTTPException(status_code=403, detail="Not authorized")
        
        return {
            "session_id": str(session.id),
            "messages": session.messages,
            "total": len(session.messages)
        }
    
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid session ID")
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get messages: {str(e)}")


@router.get("/sessions/user/history")
async def get_user_sessions(
    limit: int = 10,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get user's conversation history."""
    from sqlalchemy import select
    
    try:
        result = await db.execute(
            select(AgentSession)
            .where(AgentSession.user_id == current_user.id)
            .order_by(AgentSession.started_at.desc())
            .limit(limit)
        )
        sessions = result.scalars().all()
        
        return {
            "sessions": [
                {
                    "id": str(session.id),
                    "session_type": session.session_type,
                    "situation_name": session.situation_name,
                    "status": session.status,
                    "started_at": session.started_at.isoformat(),
                    "ended_at": session.ended_at.isoformat() if session.ended_at else None,
                    "total_turns": session.total_turns,
                    "average_score": session.average_score,
                    "duration_seconds": session.duration_seconds
                }
                for session in sessions
            ],
            "total": len(sessions)
        }
    
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to get history: {str(e)}")


@router.post("/test-audio", response_model=AgentResponse)
async def test_agent_audio(
    audio: UploadFile = File(...),
    session_id: str = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """
    Test endpoint: Send audio to agent and get response.
    
    This is for testing/debugging. For real-time chat, use WebSocket.
    """
    agent_service = AgentService()
    
    try:
        # Read audio
        audio_data = await audio.read()
        
        # Get or create session
        if session_id:
            session_uuid = uuid.UUID(session_id)
        else:
            # Create temporary free conversation session
            session = await agent_service.create_session(
                db=db,
                user_id=current_user.id,
                session_type="free"
            )
            session_uuid = session.id
        
        # Process audio
        response = await agent_service.process_user_audio(
            db=db,
            session_id=session_uuid,
            audio_data=audio_data
        )
        
        return AgentResponse(
            tamil=response["tamil"],
            english=response["english"],
            transliteration=response["transliteration"],
            audio_base64=response.get("audio_base64"),
            visemes=response.get("visemes"),
            teaching_tip=response.get("teaching_tip"),
            new_vocabulary=response.get("new_vocabulary", []),
            user_score=response.get("user_score")
        )
    
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to process audio: {str(e)}")