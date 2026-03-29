"""Azure Speech-to-Text provider implementation."""

import azure.cognitiveservices.speech as speechsdk
from app.providers.base import STTProvider, TranscriptionResult
from app.config import settings
from typing import Optional
import io
from fastapi.concurrency import run_in_threadpool


class AzureSTTProvider(STTProvider):
    """Azure Speech Services STT implementation."""

    def __init__(self):
        """Initialize Azure Speech Config."""
        if not settings.azure_speech_key or not settings.azure_speech_region:
            raise ValueError("Azure Speech credentials not configured")

        self.speech_config = speechsdk.SpeechConfig(
            subscription=settings.azure_speech_key,
            region=settings.azure_speech_region
        )

    async def transcribe(
        self,
        audio_data: bytes,
        language: str = "ta-IN",
        audio_format: str = "wav"
    ) -> TranscriptionResult:
        """
        Transcribe audio to text using Azure Speech Services.

        Args:
            audio_data: Audio bytes in WAV format
            language: Language code (default: Tamil India)
            audio_format: Audio format (currently only WAV supported)

        Returns:
            TranscriptionResult with transcribed text
        """
        import tempfile
        import os
        import struct

        # Configure speech recognition
        self.speech_config.speech_recognition_language = language

        # Save audio to temp file so Azure can properly parse WAV headers
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=f".{audio_format}", delete=False) as tmp:
                tmp.write(audio_data)
                temp_path = tmp.name

            # Diagnostic: Parse and log WAV header
            try:
                with open(temp_path, 'rb') as f:
                    header = f.read(44)
                    if len(header) >= 44:
                        riff = header[0:4].decode('ascii', errors='replace')
                        file_size = struct.unpack('<I', header[4:8])[0]
                        wave = header[8:12].decode('ascii', errors='replace')
                        audio_fmt = struct.unpack('<H', header[20:22])[0]
                        num_channels = struct.unpack('<H', header[22:24])[0]
                        sample_rate = struct.unpack('<I', header[24:28])[0]
                        byte_rate = struct.unpack('<I', header[28:32])[0]
                        bits_per_sample = struct.unpack('<H', header[34:36])[0]
                        data_size = struct.unpack('<I', header[40:44])[0]
                        print(f"🔍 WAV HEADER: RIFF={riff}, WAVE={wave}, Format={audio_fmt} "
                              f"(1=PCM), Channels={num_channels}, SampleRate={sample_rate}, "
                              f"BitsPerSample={bits_per_sample}, ByteRate={byte_rate}, "
                              f"DataSize={data_size}, FileSize={file_size}")
                    else:
                        print(f"⚠️ WAV file too small: {len(header)} bytes header")
            except Exception as diag_err:
                print(f"⚠️ WAV diagnostic failed: {diag_err}")

            # Create audio config from file (correctly handles WAV headers)
            audio_config = speechsdk.audio.AudioConfig(filename=temp_path)

            # Create speech recognizer
            recognizer = speechsdk.SpeechRecognizer(
                speech_config=self.speech_config,
                audio_config=audio_config
            )

            # Perform recognition
            result = await run_in_threadpool(recognizer.recognize_once)

            # Diagnostic: Log the full result
            print(f"🔍 Azure STT Result: reason={result.reason}, text='{result.text}'")
            if result.reason == speechsdk.ResultReason.NoMatch:
                no_match_detail = result.no_match_details
                print(f"🔍 NoMatch reason: {no_match_detail.reason}")

            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                # Calculate confidence (Azure provides this in JSON)
                confidence = 1.0  # Default if not available
                if hasattr(result, 'properties'):
                    json_result = result.properties.get(
                        speechsdk.PropertyId.SpeechServiceResponse_JsonResult
                    )
                    if json_result:
                        import json
                        data = json.loads(json_result)
                        confidence = data.get('NBest', [{}])[0].get('Confidence', 1.0)
                        print(f"🔍 Azure confidence: {confidence}, full text: '{result.text}'")

                # Calculate duration
                duration = 0.0
                if result.duration:
                    if hasattr(result.duration, 'total_seconds'):
                       duration = result.duration.total_seconds()
                    else:
                       duration = float(result.duration) / 10000000.0

                return TranscriptionResult(
                    text=result.text,
                    confidence=confidence,
                    language=language,
                    duration=duration
                )
            elif result.reason == speechsdk.ResultReason.NoMatch:
                return TranscriptionResult(
                    text="",
                    confidence=0.0,
                    language=language,
                    duration=0.0
                )
            else:
                raise Exception(f"Speech recognition failed: {result.reason}")
        finally:
            # Clean up temp file (may fail on Windows if SDK still holds lock)
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass

    async def transcribe_with_phonemes(
        self,
        audio_data: bytes,
        language: str = "ta-IN",
        audio_format: str = "wav"
    ) -> TranscriptionResult:
        """
        Transcribe with phoneme-level details for pronunciation assessment.

        Args:
            audio_data: Audio bytes
            language: Language code
            audio_format: Audio format

        Returns:
            TranscriptionResult with phoneme information
        """
        # Configure for pronunciation assessment
        self.speech_config.speech_recognition_language = language

        # Enable pronunciation assessment
        pronunciation_config = speechsdk.PronunciationAssessmentConfig(
            reference_text="",  # We'll do open-ended assessment
            grading_system=speechsdk.PronunciationAssessmentGradingSystem.HundredMark,
            granularity=speechsdk.PronunciationAssessmentGranularity.Phoneme,
            enable_miscue=True
        )

        import tempfile
        import os

        # Save audio to temp file so Azure can properly parse WAV headers
        temp_path = None
        try:
            with tempfile.NamedTemporaryFile(suffix=f".{audio_format}", delete=False) as tmp:
                tmp.write(audio_data)
                temp_path = tmp.name

            # Create audio config from file (correctly handles WAV headers)
            audio_config = speechsdk.audio.AudioConfig(filename=temp_path)

            # Create speech recognizer
            recognizer = speechsdk.SpeechRecognizer(
                speech_config=self.speech_config,
                audio_config=audio_config
            )

            # Apply pronunciation assessment
            pronunciation_config.apply_to(recognizer)

            # Perform recognition
            result = await run_in_threadpool(recognizer.recognize_once)

            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                phonemes = []
                confidence = 1.0

                # Extract phoneme data from pronunciation assessment
                if hasattr(result, 'properties'):
                    json_result = result.properties.get(
                        speechsdk.PropertyId.SpeechServiceResponse_JsonResult
                    )
                    if json_result:
                        import json
                        data = json.loads(json_result)

                        # Extract phonemes from NBest results
                        nbest = data.get('NBest', [])
                        if nbest:
                            confidence = nbest[0].get('Confidence', 1.0)
                            words = nbest[0].get('Words', [])
                            for word in words:
                                word_phonemes = word.get('Phonemes', [])
                                phonemes.extend([p.get('Phoneme') for p in word_phonemes])

                # Calculate duration
                duration = 0.0
                if result.duration:
                    if hasattr(result.duration, 'total_seconds'):
                       duration = result.duration.total_seconds()
                    else:
                       duration = float(result.duration) / 10000000.0

                return TranscriptionResult(
                    text=result.text,
                    confidence=confidence,
                    language=language,
                    duration=duration,
                    phonemes=phonemes if phonemes else None
                )
            elif result.reason == speechsdk.ResultReason.NoMatch:
                return TranscriptionResult(
                    text="",
                    confidence=0.0,
                    language=language,
                    duration=0.0,
                    phonemes=[]
                )
            else:
                raise Exception(f"Speech recognition with phonemes failed: {result.reason}")
        finally:
            # Clean up temp file (may fail on Windows if SDK still holds lock)
            if temp_path:
                try:
                    os.remove(temp_path)
                except OSError:
                    pass
