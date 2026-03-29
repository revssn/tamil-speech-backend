from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession
from sqlmodel import select
from typing import List, Dict, Any, Optional
import uuid

from app.database import get_session
from app.models.user import User
from app.routers.auth import get_current_user
from app.services.error_analyzer import ErrorAnalyzer

# Define the router
router = APIRouter(
    prefix="/errors",
    tags=["errors"],
    responses={404: {"description": "Not found"}},
)

@router.get("/profile", response_model=Dict[str, Any])
async def get_error_profile(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get the user's error profile (weak phonemes, etc)."""
    analyzer = ErrorAnalyzer()
    profile = await analyzer.get_user_error_profile(db, current_user.id)
    
    if not profile:
        return {
            "weak_phonemes": [],
            "weak_words": [],
            "total_attempts": 0,
            "average_score": 0.0,
            "error_frequency": {}
        }
        
    return profile.dict()

@router.get("/recommendations", response_model=List[Dict[str, Any]])
async def get_recommendations(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get content recommendations based on error profile."""
    analyzer = ErrorAnalyzer()
    return await analyzer.get_recommendations(db, current_user.id)

@router.get("/history", response_model=List[Dict[str, Any]])
async def get_error_history(
    limit: int = 20,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get history of pronunciation errors."""
    analyzer = ErrorAnalyzer()
    history = await analyzer.get_user_error_history(db, current_user.id, limit=limit)
    return [log.dict() for log in history]

@router.get("/letter-breakdown")
async def get_letter_breakdown(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_session)
):
    """Get error breakdown by letter and position (start/middle/end)."""
    from app.models.error import LetterPositionError
    
    stmt = select(LetterPositionError).where(LetterPositionError.user_id == current_user.id)
    result = await db.execute(stmt)
    errors = result.scalars().all()
    
    data = {
        "vowels": {},
        "consonants": {}
    }
    
    for err in errors:
        category = "vowels" if err.is_vowel else "consonants"
        if err.letter not in data[category]:
            data[category][err.letter] = {"start": None, "middle": None, "end": None}
        
        accuracy = 0.0
        if err.total_attempts > 0:
            accuracy = (1 - (err.error_count / err.total_attempts)) * 100
            
        data[category][err.letter][err.position] = {
            "error_count": err.error_count,
            "total_attempts": err.total_attempts,
            "accuracy": round(accuracy, 1)
        }
        
    return data

