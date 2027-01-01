"""
Offline speech-to-text (PocketSphinx via SpeechRecognition).

    VOICE_AVAILABLE                        -> bool (False if the optional packages are missing)
    transcribe_audio(wav_bytes)            -> (text, error)   exactly one of the two is None

Optional install:  pip install -r requirements-voice.txt
PocketSphinx accuracy is moderate on technical vocabulary, so the app always shows the
transcript as an editable draft.
"""

import io

try:
    import speech_recognition as sr
    import pocketsphinx  # noqa: F401  (checks the engine is installed)

    VOICE_AVAILABLE = True
except Exception:
    sr = None
    VOICE_AVAILABLE = False


def transcribe_audio(audio_bytes):
    if not VOICE_AVAILABLE:
        return None, "Voice input is not available: install requirements-voice.txt or type your answer."
    if not audio_bytes:
        return None, "No audio was recorded."
    recognizer = sr.Recognizer()
    try:
        with sr.AudioFile(io.BytesIO(audio_bytes)) as source:
            audio = recognizer.record(source)
    except Exception as e:
        return None, f"Could not read the recording ({type(e).__name__}). Please try again or type your answer."
    try:
        text = recognizer.recognize_sphinx(audio)
    except sr.UnknownValueError:
        return None, "Could not understand the audio. Speak clearly and try again, or type your answer."
    except Exception as e:
        return None, f"Offline speech recognition failed ({type(e).__name__}). Please type your answer."
    text = (text or "").strip()
    if not text:
        return None, "No speech was detected in the recording."
    return text, None
