"""Test script for conversational agent."""

import asyncio
import httpx
import json
import base64


BASE_URL = "http://localhost:8000"
TOKEN = "your-test-token"  # Get this from login


async def test_agent_flow():
    """Test complete agent conversation flow."""
    
    async with httpx.AsyncClient() as client:
        headers = {"Authorization": f"Bearer {TOKEN}"}
        
        # 1. Create session
        print("Creating agent session...")
        response = await client.post(
            f"{BASE_URL}/agent/sessions",
            headers=headers,
            json={
                "session_type": "free",
                "situation_id": None
            }
        )
        print(f"Session created: {response.status_code}")
        session = response.json()
        session_id = session["id"]
        print(f"Session ID: {session_id}\n")
        
        # 2. Test audio processing
        print("Testing audio input...")
        # You would load actual audio file here
        # For now, this is a placeholder
        
        # 3. Get session details
        print("Getting session details...")
        response = await client.get(
            f"{BASE_URL}/agent/sessions/{session_id}",
            headers=headers
        )
        print(f"Session details: {response.json()}\n")
        
        # 4. End session
        print("Ending session...")
        response = await client.post(
            f"{BASE_URL}/agent/sessions/{session_id}/end",
            headers=headers
        )
        print(f"Session summary: {response.json()}\n")
        
        # 5. Get user history
        print("Getting user history...")
        response = await client.get(
            f"{BASE_URL}/agent/sessions/user/history",
            headers=headers
        )
        print(f"History: {response.json()}\n")


if __name__ == "__main__":
    asyncio.run(test_agent_flow())