#!/usr/bin/env python3
import os
import sys
import json
import time
import requests
import wave
import audioop
from pathlib import Path
from io import BytesIO
from elevenlabs.client import ElevenLabs

ENV_FILE = "/etc/asterisk/asterisk.env"
RECORDING_BASENAME = f"/tmp/voicebot_input_{int(time.time())}"
RECORDING_WAV = RECORDING_BASENAME + ".wav"
TMP_ID = int(time.time())
TTS_MP3 = f"/tmp/voicebot_reply_{TMP_ID}.mp3"
TTS_WAV_RAW = f"/tmp/voicebot_reply_raw_{TMP_ID}.wav"
TTS_WAV_ASTERISK = f"/tmp/voicebot_reply_{TMP_ID}.wav"
TTS_PLAYBACK_BASENAME = TTS_WAV_ASTERISK[:-4]


def load_env(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            print(key, value)
            os.environ[key.strip()] = value.strip().strip("\"").strip()


def agi_read_environment():
    while True:
        line = sys.stdin.readline().strip()
        if line == "":
            break


def agi_cmd(command):
    sys.stdout.write(command + "\n")
    sys.stdout.flush()
    return sys.stdin.readline().strip()


def verbose(message, level=1):
    safe = str(message).replace('"', "'").replace("\n", " ")[:1000]
    agi_cmd(f'VERBOSE "{safe}" {level}')


def record_audio():
    verbose("Recording caller audio for STT")
    # RECORD FILE filename format escape_digits timeout offset_samples beep s=silence
    # Asterisk does not want the extension in RECORD FILE.
    response = agi_cmd(f"RECORD FILE {RECORDING_BASENAME} wav # 20000 0 BEEP s=2")
    verbose(f"Record response: {response}")
    return RECORDING_WAV


def transcribe_with_elevenlabs(audio_path):
    elevenlabs = ElevenLabs(
      api_key=os.getenv("ELL_API_KEY"),
    )

    with open(audio_path, "rb") as audio_file:
        transcription = elevenlabs.speech_to_text.convert(
            file=audio_file,
            model_id="scribe_v2", # Model to use
            tag_audio_events=True, # Tag audio events like laughter, applause, etc.
            language_code="ces", # Language of the audio file. If set to None, the model will detect the language automatically.
            diarize=False, # Whether to annotate who is speaking
        )
    text = getattr(transcription, "text", None)
    if text is None:
        text = str(transcription)

    return text.strip()

def generate_llm_response(user_text):
    api_key = os.environ.get("OAI_API_KEY")
    api_base = os.environ.get("LLM_API_BASE", "https://api.openai.com/v1").rstrip("/")

    # Cheapest current OpenAI chat-capable model. Override with LLM_MODEL if needed.
    model = os.environ.get("LLM_MODEL", "gpt-5.4-mini")

    if not api_key:
        raise RuntimeError("Missing LLM_API_KEY")

    url = f"{api_base}/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Jsi stručný hlasový asistent v PBX laboratoři. "
                    "Vždy odpovídej česky. "
                    "Odpověz jednou nebo dvěma krátkými větami vhodnými pro přečtení nahlas. "
                    "Nepoužívej markdown, odrážky ani angličtinu, pokud to uživatel výslovně nechce."
                ),
            },
            {
                "role": "user",
                "content": str(user_text or ""),
            },
        ],
        "temperature": 0.3,
        "max_completion_tokens": 120,
    }

    response = requests.post(url, headers=headers, json=payload, timeout=30)
    if response.status_code >= 400:
        raise RuntimeError(f"LLM failed: {response.status_code} {response.text}")

    data = response.json()
    return data["choices"][0]["message"]["content"].strip()

def synthesize_with_elevenlabs(text):
    api_key = os.environ.get("ELL_API_KEY")
    voice_id = os.environ.get("ELL_VOICE_ID", "bF7C2fCv7Zf30iT84wZ1")

    if not api_key:
        raise RuntimeError("Missing ELEVENLABS_API_KEY")
    if not voice_id:
        raise RuntimeError("Missing ELEVENLABS_VOICE_ID")

    url = f"https://api.elevenlabs.io/v1/text-to-speech/{voice_id}"
    headers = {
        "xi-api-key": api_key,
        "Content-Type": "application/json",
        "Accept": "audio/mpeg"
    }
    payload = {
        "text": text,
        "model_id": "eleven_multilingual_v2",
        "voice_settings": {
            "stability": 0.5,
            "similarity_boost": 0.75
        }
    }

    response = requests.post(url, headers=headers, json=payload, timeout=60)
    if response.status_code >= 400:
        raise RuntimeError(f"TTS failed: {response.status_code} {response.text}")

    with open(TTS_MP3, "wb") as f:
        f.write(response.content)

    return TTS_MP3

def convert_audio_for_asterisk(input_mp3):
    # Convert to 8 kHz mono signed linear WAV for predictable Asterisk playback.
    # Requires ffmpeg.
    import subprocess

    command = [
        "ffmpeg",
        "-y",
        "-i", input_mp3,
        "-ar", "8000",
        "-ac", "1",
        "-sample_fmt", "s16",
        TTS_WAV_ASTERISK
    ]

    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"ffmpeg conversion failed: {result.stderr}")

    return TTS_PLAYBACK_BASENAME


def main():
    agi_read_environment()
    load_env(ENV_FILE)

    try:
        agi_cmd("ANSWER")
        agi_cmd('STREAM FILE "vm-intro" ""')
        audio_path = record_audio()

        if not os.path.exists(audio_path):
            raise RuntimeError(f"Recording not found: {audio_path}")

        user_text = transcribe_with_elevenlabs(audio_path)
        if not user_text:
            agi_cmd('STREAM FILE "sorry" ""')
            agi_cmd("HANGUP")
            return
        verbose(f"User said: {user_text}", 1)

        reply_text = generate_llm_response(user_text)
        verbose(f"LLM reply: {reply_text}", 1)

        mp3_path = synthesize_with_elevenlabs(reply_text)
        playback_file = convert_audio_for_asterisk(mp3_path)

        agi_cmd(f'STREAM FILE "{playback_file}" ""')
        agi_cmd('STREAM FILE "auth-thankyou" ""')
        agi_cmd("HANGUP")

    except Exception as exc:
        verbose(f"Voicebot error: {exc}", 1)
        agi_cmd('STREAM FILE "sorry" ""')
        agi_cmd("HANGUP")


if __name__ == "__main__":
    main()
    # load_env(ENV_FILE)
    # synthesize_with_elevenlabs("Ahoj, jak se mas?")
    # playback_file = convert_audio_for_asterisk(TTS_MP3)


