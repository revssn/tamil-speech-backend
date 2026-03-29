"""Azure Speech-to-Text with multilingual support and code-switching detection."""

import azure.cognitiveservices.speech as speechsdk
import tempfile
import os
import json
from typing import Optional
from app.config import settings


class MultilingualSTTResult:
    """Result from multilingual speech recognition."""
    def __init__(self, text: str, language: str, confidence: float, 
                 duration: Optional[float], segments: list):
        self.text = text
        self.language = language
        self.confidence = confidence
        self.duration = duration
        self.segments = segments
        self.has_code_switching = len(segments) > 1 if segments else False


class AzureMultilingualSTTProvider:
    """Azure STT provider with automatic language detection."""
    
    def __init__(self):
        self.speech_key = settings.azure_speech_key
        self.region = settings.azure_speech_region
        
        if not self.speech_key or not self.region:
            raise ValueError("Azure Speech credentials not configured")
    
    async def transcribe_with_detection(
        self,
        audio_data: bytes,
        primary_language: str = "ta-IN",
        secondary_language: str = "en-US",
        audio_format: str = "wav"
    ) -> MultilingualSTTResult:
        """
        Transcribe audio with automatic language detection.
        
        Args:
            audio_data: Audio bytes
            primary_language: Expected primary language (ta-IN)
            secondary_language: Fallback language (en-US)
            audio_format: Audio format (wav, mp3)
        
        Returns:
            MultilingualSTTResult with text, language, and segments
        """
        
        # Save audio to temp file (Azure SDK requirement)
        with tempfile.NamedTemporaryFile(
            suffix=f'.{audio_format}', 
            delete=False
        ) as temp_file:
            temp_file.write(audio_data)
            temp_path = temp_file.name
        
        try:
            # Configure speech recognition
            speech_config = speechsdk.SpeechConfig(
                subscription=self.speech_key,
                region=self.region
            )
            
            # Enable continuous language detection for code-switching
            speech_config.set_property(
                speechsdk.PropertyId.SpeechServiceConnection_LanguageIdMode,
                "AtStart"
            )
            
            # Configure auto language detection
            auto_detect_config = speechsdk.languageconfig.AutoDetectSourceLanguageConfig(
                languages=[primary_language, secondary_language]
            )
            
            audio_config = speechsdk.AudioConfig(filename=temp_path)
            
            # Create recognizer with auto-detection
            recognizer = speechsdk.SpeechRecognizer(
                speech_config=speech_config,
                auto_detect_source_language_config=auto_detect_config,
                audio_config=audio_config
            )
            
            # Recognize
            result = recognizer.recognize_once()
            
            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                # Get detected language
                detected_lang = result.properties.get(
                    speechsdk.PropertyId.SpeechServiceConnection_AutoDetectSourceLanguageResult,
                    primary_language
                )
                
                print(f"🎤 Azure STT Recognized: Language={detected_lang}, Text='{result.text}'")

                # Parse detailed JSON result
                json_result = json.loads(
                    result.properties.get(
                        speechsdk.PropertyId.SpeechServiceResponse_JsonResult,
                        "{}"
                    )
                )
                
                # Extract confidence
                confidence = 0.0
                if json_result.get("NBest"):
                    confidence = json_result["NBest"][0].get("Confidence", 0.0)
                    print(f"🎤 Azure STT Confidence: {confidence}")
                
                # Parse language segments
                segments = self._parse_segments(json_result)
                
                # Calculate duration
                duration = 0.0
                if result.duration:
                    if hasattr(result.duration, 'total_seconds'):
                        duration = result.duration.total_seconds()
                    else:
                        duration = float(result.duration) / 10000000.0
                
                return MultilingualSTTResult(
                    text=result.text,
                    language=detected_lang,
                    confidence=confidence,
                    duration=duration,
                    segments=segments
                )
            
            elif result.reason == speechsdk.ResultReason.NoMatch:
                print(f"⚠️ Azure STT NoMatch: Could not recognize speech. (Primary={primary_language})")
                try:
                     nomatch_details = speechsdk.NoMatchDetails(result)
                     print(f"⚠️ NoMatch Reason: {nomatch_details.reason}")
                except:
                     pass
                     
                return MultilingualSTTResult(
                    text="",
                    language=primary_language,
                    confidence=0.0,
                    duration=None,
                    segments=[]
                )
            
            else:
                cancellation = result.cancellation_details
                print(f"❌ Azure STT Error: {cancellation.reason} - {cancellation.error_details}")
                raise Exception(
                    f"Speech recognition failed: {cancellation.reason} - {cancellation.error_details}"
                )
        
        finally:
            # Cleanup temp file
            if os.path.exists(temp_path):
                try:
                    os.unlink(temp_path)
                except:
                    pass
    
    def _parse_segments(self, json_result: dict) -> list:
        """
        Parse language segments for code-switching analysis.
        
        Returns:
            [
                {"text": "I want", "language": "en-US"},
                {"text": "இட்லி", "language": "ta-IN"}
            ]
        """
        words = json_result.get("NBest", [{}])[0].get("Words", [])
        
        if not words:
            return []
        
        segments = []
        current_segment = None
        
        for word in words:
            lang = word.get("Language", "unknown")
            word_text = word.get("Word", "")
            
            if current_segment and current_segment["language"] == lang:
                # Continue current segment
                current_segment["text"] += " " + word_text
                current_segment["confidence"] = min(
                    current_segment["confidence"],
                    word.get("Confidence", 1.0)
                )
            else:
                # Start new segment
                if current_segment:
                    segments.append(current_segment)
                
                current_segment = {
                    "text": word_text,
                    "language": lang,
                    "confidence": word.get("Confidence", 1.0)
                }
        
        # Add last segment
        if current_segment:
            segments.append(current_segment)
        
        return segments