"""Models for conversational agent."""

from sqlmodel import SQLModel, Field
from sqlalchemy import Column, JSON
from typing import Optional, List, Dict
from datetime import datetime, timezone
import uuid


class AgentSession(SQLModel, table=True):
    """Agent conversation session."""
    
    __tablename__ = "agent_sessions"
    
    id: uuid.UUID = Field(
        default_factory=uuid.uuid4,
        primary_key=True,
        index=True,
        nullable=False
    )
    user_id: uuid.UUID = Field(foreign_key="users.id", index=True, nullable=False)
    
    # Session info
    session_type: str = Field(nullable=False)  # "situation" or "free"
    situation_id: Optional[uuid.UUID] = Field(
        foreign_key="situations.id",
        nullable=True
    )
    situation_name: Optional[str] = None
    
    # Session state
    status: str = Field(default="active")  # active, paused, completed
    started_at: datetime = Field(default_factory=datetime.utcnow)
    ended_at: Optional[datetime] = None
    
    # Conversation data
    messages: List[Dict] = Field(default_factory=list, sa_column=Column(JSON))
    # Format: [{"role": "assistant", "tamil": "...", "english": "...", "score": 95}]
    
    # Progress tracking
    total_turns: int = Field(default=0)
    goal_completed: bool = Field(default=False)
    current_stage: int = Field(default=0)
    
    # Learning metrics
    words_practiced: List[str] = Field(default_factory=list, sa_column=Column(JSON))
    errors_captured: List[Dict] = Field(default_factory=list, sa_column=Column(JSON))
    average_score: float = Field(default=0.0)
    duration_seconds: int = Field(default=0)


class AgentSessionCreate(SQLModel):
    """Schema for creating agent session."""
    session_type: str
    situation_id: Optional[str] = None  # Can be UUID string or situation name/key
    situation_name: Optional[str] = None


class AgentMessage(SQLModel):
    """Single message in agent conversation."""
    role: str  # "user" or "assistant"
    tamil: str
    english: Optional[str] = None
    transliteration: Optional[str] = None
    score: Optional[float] = None
    timestamp: datetime = Field(default_factory=datetime.utcnow)


class AgentResponse(SQLModel):
    """Response from agent."""
    tamil: str
    english: str
    transliteration: str
    audio_base64: Optional[str] = None
    visemes: Optional[List] = None
    teaching_tip: Optional[str] = None
    new_vocabulary: List[str] = []
    user_score: Optional[float] = None
    goal_progress: Optional[str] = None