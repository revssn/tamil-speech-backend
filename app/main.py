"""Main FastAPI application."""

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Depends
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.ext.asyncio import AsyncSession

from contextlib import asynccontextmanager
from app.config import settings
from app.database import get_session, create_db_and_tables
from app.routers import auth, speech, progress, conversation, errors, agent, chat
from app.websocket.conversation_ws import handle_conversation_websocket
from app.websocket.agent_ws import handle_agent_websocket

@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifecycle events."""
    # Startup
    print("🚀 Starting Tamil Speech Learning API...")
    print(f"📊 Database: {settings.database_url.split('@')[1] if '@' in settings.database_url else 'configured'}")
    print(f"🎤 STT Provider: {settings.stt_provider}")
    print(f"🔊 TTS Provider: {settings.tts_provider}")
    print(f"🤖 LLM Provider: Gemini (configured: {'✅' if settings.gemini_api_key else '❌'})")
    
    await create_db_and_tables()
    print("✅ Database tables created/verified")
    print("🌟 API ready at http://localhost:8000")
    print("📚 API docs at http://localhost:8000/docs")
    
    yield
    
    # Shutdown
    print("👋 Shutting down Tamil Speech Learning API...")

app = FastAPI(
    title="Tamil Speech Learning API",
    description="Backend API for Tamil language learning with speech recognition and conversational AI agent",
    version="2.0.0",
    lifespan=lifespan
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, specify your Flutter app's origin
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(auth.router)
app.include_router(speech.router)
app.include_router(progress.router)
app.include_router(conversation.router)
app.include_router(errors.router)
app.include_router(agent.router)
app.include_router(chat.router)


# WebSocket routes
@app.websocket("/ws/conversation/{session_id}")
async def conversation_websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession = Depends(get_session)
):
    """
    WebSocket endpoint for traditional structured conversation.
    
    Used by the existing conversation system (not the new agent).
    """
    await handle_conversation_websocket(websocket, session_id, db)


@app.websocket("/ws/agent/{session_id}")
async def agent_websocket_endpoint(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession = Depends(get_session)
):
    """
    WebSocket endpoint for conversational agent.
    
    New real-time AI conversation system with:
    - Multi-language detection (Tamil + English)
    - Gemini LLM for natural responses
    - Context-aware teaching
    - Pronunciation feedback
    """
    await handle_agent_websocket(websocket, session_id, db)





# Root endpoint
@app.get("/")
async def root():
    """API root endpoint with basic info."""
    return {
        "message": "Tamil Speech Learning API",
        "version": "2.0.0",
        "status": "running",
        "features": {
            "speech_training": "Traditional word/sentence/paragraph practice",
            "error_analysis": "Pronunciation error tracking and recommendations",
            "conversational_agent": "AI-powered real-time conversations",
            "multi_language": "Tamil + English code-switching support"
        },
        "endpoints": {
            "docs": "/docs",
            "health": "/health",
            "auth": "/auth/*",
            "speech": "/speech/*",
            "errors": "/errors/*",
            "agent": "/agent/*",
            "websocket_agent": "/ws/agent/{session_id}"
        }
    }


# Health check
@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    Returns status of all services.
    """
    # Check if essential services are configured
    azure_configured = bool(settings.azure_speech_key and settings.azure_speech_region)
    gemini_configured = bool(settings.gemini_api_key)
    
    return {
        "status": "healthy",
        "version": "2.0.0",
        "database": {
            "status": "connected",
            "type": "PostgreSQL (async)"
        },
        "services": {
            "auth": {
                "status": "ok",
                "description": "User authentication and JWT tokens"
            },
            "speech": {
                "status": "ok" if azure_configured else "not_configured",
                "stt_provider": settings.stt_provider,
                "tts_provider": settings.tts_provider,
                "multi_language": True
            },
            "agent": {
                "status": "ok" if (azure_configured and gemini_configured) else "not_configured",
                "llm_provider": "Gemini 1.5 Flash",
                "gemini_configured": gemini_configured,
                "features": [
                    "Real-time conversation",
                    "Code-switching detection",
                    "Context-aware responses",
                    "Pronunciation feedback"
                ]
            },
            "errors": {
                "status": "ok",
                "description": "Error analysis and recommendations"
            },
            "progress": {
                "status": "ok",
                "description": "Learning progress tracking"
            }
        },
        "websockets": {
            "conversation": "/ws/conversation/{session_id}",
            "agent": "/ws/agent/{session_id}"
        }
    }


# API info endpoint
@app.get("/api/info")
async def api_info():
    """
    Detailed API information.
    
    Returns available endpoints and their purposes.
    """
    return {
        "version": "2.0.0",
        "authentication": {
            "type": "JWT Bearer Token",
            "endpoints": {
                "register": "POST /auth/register",
                "login": "POST /auth/login",
                "me": "GET /auth/me"
            }
        },
        "speech_training": {
            "description": "Traditional speech practice (words, sentences, paragraphs)",
            "endpoints": {
                "tts": "POST /speech/tts - Text to speech with visemes",
                "tts_audio": "POST /speech/tts/audio - Get audio file directly",
                "transcribe": "POST /speech/transcribe - Transcribe audio to text",
                "evaluate": "POST /speech/evaluate - Evaluate pronunciation"
            }
        },
        "conversational_agent": {
            "description": "AI-powered conversation partner",
            "endpoints": {
                "create_session": "POST /agent/sessions",
                "get_session": "GET /agent/sessions/{id}",
                "end_session": "POST /agent/sessions/{id}/end",
                "history": "GET /agent/sessions/user/history",
                "websocket": "WS /ws/agent/{session_id}"
            },
            "features": [
                "Multi-language detection (Tamil + English)",
                "Real-time speech-to-speech",
                "Context-aware teaching",
                "Pronunciation feedback",
                "Situation-based or free conversation"
            ]
        },
        "error_analysis": {
            "description": "Pronunciation error tracking and recommendations",
            "endpoints": {
                "profile": "GET /errors/profile",
                "recommendations": "GET /errors/recommendations",
                "history": "GET /errors/history"
            }
        },
        "progress_tracking": {
            "description": "Learning progress and statistics",
            "endpoints": {
                "progress": "GET /progress",
                "stats": "GET /progress/stats",
                "situations": "GET /situations"
            }
        }
    }


# Configuration check endpoint (for debugging)
@app.get("/api/config/check")
async def check_configuration():
    """
    Check configuration status (useful for debugging).
    
    Does not expose sensitive keys, only their presence.
    """
    return {
        "azure_speech": {
            "key_configured": bool(settings.azure_speech_key),
            "region": settings.azure_speech_region if settings.azure_speech_region else "not_set"
        },
        "gemini": {
            "key_configured": bool(settings.gemini_api_key)
        },
        "database": {
            "url_configured": bool(settings.database_url),
            "type": "PostgreSQL"
        },
        "jwt": {
            "secret_configured": bool(settings.jwt_secret_key),
            "algorithm": settings.jwt_algorithm,
            "token_expire_minutes": settings.jwt_access_token_expire_minutes
        },
        "providers": {
            "stt": settings.stt_provider,
            "tts": settings.tts_provider
        }
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=8000,
        reload=True,
        log_level="info"
    )