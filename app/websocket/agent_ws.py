"""WebSocket handler for real-time agent conversations."""

from fastapi import WebSocket, WebSocketDisconnect, Depends
from sqlalchemy.ext.asyncio import AsyncSession
import json
import base64
import uuid
from typing import Optional
from sqlalchemy.orm.attributes import flag_modified

from app.database import get_session
from app.services.agent_service import AgentService
from app.models.user import User


class AgentConnectionManager:
    """Manages WebSocket connections for agent conversations."""
    
    def __init__(self):
        self.active_connections: dict[str, WebSocket] = {}
    
    async def connect(self, session_id: str, websocket: WebSocket):
        """Accept and store WebSocket connection."""
        await websocket.accept()
        self.active_connections[session_id] = websocket
    
    def disconnect(self, session_id: str):
        """Remove WebSocket connection."""
        if session_id in self.active_connections:
            del self.active_connections[session_id]
    
    async def send_message(self, session_id: str, message: dict):
        """Send message to specific session."""
        if session_id in self.active_connections:
            await self.active_connections[session_id].send_json(message)
    
    async def send_error(self, session_id: str, error: str):
        """Send error message."""
        await self.send_message(session_id, {
            "type": "error",
            "error": error
        })


manager = AgentConnectionManager()


async def handle_agent_websocket(
    websocket: WebSocket,
    session_id: str,
    db: AsyncSession
):
    """
    Handle WebSocket connection for agent conversation.
    
    Message format from client:
    {
        "type": "audio",
        "audio": "base64_encoded_audio_data",
        "format": "wav"
    }
    
    Response format to client:
    {
        "type": "response",
        "tamil": "வணக்கம்!",
        "english": "Hello!",
        "transliteration": "vanakkam",
        "audio": "base64_audio",
        "visemes": [...],
        "teaching_tip": "...",
        "new_vocabulary": [...],
        "user_score": 95.0,
        "user_transcription": "வணக்கம்"
    }
    """
    
    agent_service = AgentService()
    
    # Validate session exists
    try:
        session_uuid = uuid.UUID(session_id)
        session = await agent_service.get_session(db, session_uuid)
        
        if not session:
            await websocket.close(code=1008, reason="Session not found")
            return
        
        if session.status != "active":
            await websocket.close(code=1008, reason="Session is not active")
            return
    
    except ValueError:
        await websocket.close(code=1008, reason="Invalid session ID")
        return
    
    # Accept connection
    await manager.connect(session_id, websocket)
    
    # Send initial greeting
    try:
        # Generate initial greeting from agent
        situation_context = None
        if session.situation_id:
            situation_context = await agent_service.get_situation_context(
                db, session.situation_id
            )
        
        user_profile = await agent_service.get_user_error_context(db, session.user_id)
        
        # Generate greeting
        greeting = await agent_service.llm_provider.generate_conversation_response(
            user_input="",  # Empty for greeting
            conversation_history=[],
            situation_context=situation_context,
            user_profile=user_profile
        )
        
        # Convert to speech
        tts_result = await agent_service.tts_provider.synthesize_with_visemes(
            text=greeting["tamil"],
            language="ta-IN",
            audio_format="mp3"
        )
        
        audio_base64 = base64.b64encode(tts_result.audio_data).decode('utf-8')
        
        # Send greeting
        await manager.send_message(session_id, {
            "type": "greeting",
            "tamil": greeting["tamil"],
            "english": greeting["english"],
            "transliteration": greeting["transliteration"],
            "audio": audio_base64,
            "visemes": tts_result.visemes,
            "teaching_tip": greeting.get("teaching_tip")
        })
        
        # Log greeting in session
        session.messages.append({
            "role": "assistant",
            "tamil": greeting["tamil"],
            "english": greeting["english"],
            "transliteration": greeting["transliteration"]
        })
        flag_modified(session, "messages")
        await db.commit()
    
    except Exception as e:
        print(f"Error sending greeting: {e}")
        await manager.send_error(session_id, "Failed to generate greeting")
    
    # Main message loop
    try:
        while True:
            # Receive message from client
            data = await websocket.receive_json()
            
            message_type = data.get("type")
            
            if message_type == "audio":
                try:
                    # Decode audio
                    audio_base64 = data.get("audio", "")
                    audio_data = base64.b64decode(audio_base64)
                    
                    # Send processing status
                    await manager.send_message(session_id, {
                        "type": "processing",
                        "message": "Processing your speech..."
                    })
                    
                    # Process audio and get response
                    response = await agent_service.process_user_audio(
                        db=db,
                        session_id=session_uuid,
                        audio_data=audio_data
                    )
                    
                    # Send response
                    await manager.send_message(session_id, {
                        "type": "response",
                        "tamil": response["tamil"],
                        "english": response["english"],
                        "transliteration": response["transliteration"],
                        "audio": response.get("audio_base64"),
                        "visemes": response.get("visemes"),
                        "teaching_tip": response.get("teaching_tip"),
                        "new_vocabulary": response.get("new_vocabulary", []),
                        "user_score": response.get("user_score"),
                        "user_transcription": response.get("user_transcription"),
                        "detected_language": response.get("detected_language"),
                        "has_code_switching": response.get("has_code_switching")
                    })
                
                except Exception as e:
                    print(f"Error processing audio: {e}")
                    await manager.send_error(
                        session_id, 
                        f"Failed to process audio: {str(e)}"
                    )
            
            elif message_type == "ping":
                # Heartbeat
                await manager.send_message(session_id, {
                    "type": "pong"
                })
            
            elif message_type == "end":
                # End session
                await agent_service.end_session(db, session_uuid)
                await manager.send_message(session_id, {
                    "type": "session_ended",
                    "message": "Session ended successfully"
                })
                break
            
            else:
                await manager.send_error(
                    session_id,
                    f"Unknown message type: {message_type}"
                )
    
    except WebSocketDisconnect:
        print(f"Client disconnected from session {session_id}")
    
    except Exception as e:
        print(f"WebSocket error: {e}")
        try:
            await manager.send_error(session_id, str(e))
        except:
            pass
    
    finally:
        manager.disconnect(session_id)
        
        # Update session status if still active
        try:
            session = await agent_service.get_session(db, session_uuid)
            if session and session.status == "active":
                await agent_service.end_session(db, session_uuid)
        except:
            pass