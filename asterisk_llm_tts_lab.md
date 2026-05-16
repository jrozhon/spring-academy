# Introductory Lab: Integrating Asterisk PBX with LLMs and Text-to-Speech

**Duration:** 150 minutes  
**Goal:** Build a local Asterisk PBX, add an IVR, then connect a voice call flow to speech recognition, LLM response generation, and text-to-speech playback.

> **Note:** ElevenLabs is commonly known for text-to-speech and also provides speech-to-text capabilities depending on account/API availability. If your account does not expose STT, use the fallback STT provider suggested by your instructor while keeping the same Asterisk integration pattern.

## Lab Architecture

```text
[SIP Phone 10]       [SIP Phone 11]
       |                      |
       +----------+-----------+
                  |
            [Asterisk PBX]
                  |
       +----------+-----------+
       |                      |
 [Local IVR/Dialplan]   [AGI Python Scripts]
                              |
                  +-----------+-----------+
                  |                       |
          [Speech-to-Text API]       [LLM API]
                  |                       |
                  +-----------+-----------+
                              |
                       [TTS API]
                              |
                        [Audio Reply]
                              |
                         [Caller]
````

## Learning Outcomes

By the end of this lab, you will be able to:

1. Configure local SIP extensions using `pjsip.conf`.
2. Build an Asterisk dialplan using `extensions.conf`.
3. Create a simple IVR menu.
4. Record caller audio from an Asterisk call.
5. Send recorded audio to a speech-to-text API.
6. Generate a response using an LLM API.
7. Convert generated text into speech.
8. Play the generated response back to the caller.

## Prerequisites

### Software

- Linux VM or physical Linux host, preferably Debian/Ubuntu-based.
- Asterisk installed.
- Python 3.10+ managed with `uv`.
- A SIP softphones, for example:
  - Linphone,
- A SIP hardphone (optional),
- API keys for:
  - ElevenLabs API
  - An LLM provider compatible with your chosen Python client

### Recommended Network Setup

Use a local lab network where your SIP phones and Asterisk server can reach each other directly.

Example:

| Device | Example IP |
|---|---:|
| Asterisk server | `10.100.0.41-53` |
| username | `student` |
| password | `student` |
| SIP phone 10 | `DHCP` |
| SIP phone 11 | `DHCP` |

### Files You Will Edit

| File | Purpose |
|---|---|
| `/etc/asterisk/pjsip.conf` | SIP endpoint configuration |
| `/etc/asterisk/extensions.conf` | Dialplan and IVR logic |
| `/usr/share/asterisk/agi-bin/voicebot.py` | AGI wrapper script launched by Asterisk |
| `/opt/asterisk-voicebot/` | `uv` project containing the Python runtime and dependencies |
| `/etc/asterisk/asterisk.env` | API keys and runtime configuration |

## Safety and Cost Notes

- API calls may consume paid credits.
- Do not commit API keys to Git.
- Do not expose your PBX to the public internet during this introductory lab.
- Keep all SIP endpoints on a private lab network.

## Time Plan

| Block | Topic | Duration |
|---|---|---:|
| 1 | Asterisk basics, local extensions, dialplan, IVR | 55 min |
| 2 | Speech-to-text API integration with Asterisk | 45 min |
| 3 | LLM response generation and TTS playback | 50 min |
|  | **Total** | **150 min** |

# Block 1 — Asterisk Basics, PJSIP Extensions, Dialplan, and IVR

**Duration:** 55 minutes

## 1.1 Confirm Asterisk Is Running

Open a terminal on the Asterisk server.

```bash
sudo systemctl status asterisk
```

If it is not running:

```bash
sudo systemctl enable --now asterisk
```

Open the Asterisk CLI:

```bash
sudo asterisk -rvvv
```

Useful CLI commands:

```asterisk
core show version
pjsip show endpoints
dialplan show
core reload
```

## 1.2 Configure Local SIP Extensions

Create two local SIP users: `10` and `11`.

Back up the existing configuration first:

```bash
sudo cp /etc/asterisk/pjsip.conf /etc/asterisk/pjsip.conf.bak
```

Edit the file:

```bash
sudo nvim /etc/asterisk/pjsip.conf
```

Add the following minimal lab configuration:

```ini
[transport-udp]
type = transport
protocol = udp
bind = 0.0.0.0

[endpoint-internal](!)
type = endpoint
context = from-internal
allow = !all, alaw
direct_media = no

[auth-internal](!)
type = auth
auth_type = userpass

[aor-internal](!)
type = aor
max_contacts = 3

[10](endpoint-internal)
auth = 10
aors = 10

[10](auth-internal)
username = 10
password = 10

[10](aor-internal)

[11](endpoint-internal)
auth = 11
aors = 11

[11](auth-internal)
username = 11
password = 11

[11](aor-internal)
```

> If your existing `pjsip.conf` already contains a transport named `transport-udp`, do not define it twice. Keep one transport definition only.

Restart Asterisk (there is no direct way to reload pjsip when transport is modified):

```bash
sudo asterisk -rx "core restart now"
```

or via systemctl:

```bash
sudo systemctl restart asterisk
```

Check transports/endpoints/auths/aors:

```bash
sudo asterisk -rx "pjsip show transports"
sudo asterisk -rx "pjsip show endpoints"
sudo asterisk -rx "pjsip show auths"
sudo asterisk -rx "pjsip show aors"
```

## 1.3 Register SIP Phones

Configure two SIP softphones.

### Phone 1

| Setting | Value |
|---|---|
| SIP username | `10` |
| Authentication username | `10` |
| Password | `10` |
| Domain / SIP server | Asterisk server IP |
| Transport | UDP |

### Phone 2

| Setting | Value |
|---|---|
| SIP username | `11` |
| Authentication username | `11` |
| Password | `11` |
| Domain / SIP server | Asterisk server IP |
| Transport | UDP |

Verify registration:

```bash
sudo asterisk -rx "pjsip show contacts"
```

You should see contacts for both `1001` and `1002`.

## 1.4 Configure a Basic Dialplan

Back up `extensions.conf`:

```bash
sudo cp /etc/asterisk/extensions.conf /etc/asterisk/extensions.conf.bak
```

Edit the file:

```bash
sudo nvim /etc/asterisk/extensions.conf
```

Add this context:

```ini
[from-internal]
exten => _1X,1,Answer()
  same => n,Dial(PJSIP/${EXTEN})
  same => n,Hangup()
```

Reload the dialplan:

```bash
sudo asterisk -rx "dialplan reload"
```

Test:

1. Call `11` from phone `10`.
2. Call `10` from phone `11`.

Expected result:

- Local extension calls should ring.

## 1.5 Create a Simple IVR

First, you need to add some modules to enable playing sounds correctly and setting timeout properly. Modify `/etc/asterisk/modules.conf` so that it contains these two lines:

```ini
load = func_timeout.so
load = codec_alaw.so
```

Then, add extension `20` to the same `[from-internal]` context:

```ini
exten => 20,1,Goto(ivr,s,1)

[ivr]
exten => s,1,Answer()
 same => n,Set(TIMEOUT(response)=8)
 same => n,Set(TIMEOUT(digit)=3)
 same => n,Background(hello-world)
 same => n,WaitExten(8)

exten => 1,1,NoOp(IVR selected option 1: call 10)
 same => n,Dial(PJSIP/10,20)
 same => n,Hangup()

exten => 2,1,NoOp(IVR selected option 2: call 11)
 same => n,Dial(PJSIP/11,20)
 same => n,Hangup()

exten => 9,1,NoOp(IVR selected option 9: voicebot placeholder)
 same => n,Playback(hello-world)
 same => n,Hangup()

exten => i,1,Playback(pbx-invalid)
 same => n,Goto(s,1)

exten => t,1,Playback(vm-goodbye)
 same => n,Hangup()
```

Reload:

```bash
sudo asterisk -rx "dialplan reload"
```

Test:

1. Call `20`.
2. Press `1` to call `10`.
3. Call `20` again.
4. Press `2` to call `11`.
5. Call `20` again.
6. Press `9` to reach the future AI voicebot placeholder.

### Checkpoint 1

You are ready to continue if:

- Both phones register successfully.
- `10` and `11` can call each other.
- `20` provides a working IVR menu.

# Block 2 — Speech-to-Text Integration Using ElevenLabs API and Asterisk

**Duration:** 45 minutes

In this block, you will record the caller's voice, send it to an STT API, and log the transcribed text.

## 2.1 What Is AGI in Asterisk?

### AGI Conceptual Explanation

In Asterisk, **AGI** means **Asterisk Gateway Interface**. It is a simple way for Asterisk to hand call control to an external program, such as a Python script.

Think of AGI as a bridge between the phone call and your own code:

1. A caller reaches a dialplan step such as `AGI(voicebot.py)`.
2. Asterisk starts the script and sends it information about the current call.
3. The script sends commands back to Asterisk, for example:
   - answer the call,
   - play an audio file,
   - record caller speech,
   - hang up the call.
4. The script can also call external services, such as STT, LLM, or TTS APIs.

In this lab, the AGI script is the connection point between Asterisk and the AI voicebot. Asterisk handles the SIP call, IVR, recording, and playback, while the AGI script handles the API calls and response logic.

### Minimal AGI Example

Before building the full AI voicebot, it is useful to test AGI with the smallest possible script. This example answers the call, writes a message to the Asterisk CLI, plays the built-in `hello-world` prompt, and hangs up.

Create a test AGI script:

```bash
sudo nvim /usr/share/asterisk/agi-bin/hello_agi.py
```

Add:

```python
#!/usr/bin/env python3
import sys


def read_agi_environment():
    while True:
        line = sys.stdin.readline().strip()
        if line == "":
            break


def agi_cmd(command):
    sys.stdout.write(command + "\n")
    sys.stdout.flush()
    return sys.stdin.readline().strip()


read_agi_environment()
agi_cmd('VERBOSE "Hello from a simple AGI script" 1')
agi_cmd('ANSWER')
agi_cmd('STREAM FILE hello-world ""')
agi_cmd('HANGUP')
```

Make it executable:

```bash
sudo chmod +x /usr/share/asterisk/agi-bin/hello_agi.py
sudo chown asterisk:asterisk /usr/share/asterisk/agi-bin/hello_agi.py
```

Add a temporary test extension to the `[from-internal]` context in `/etc/asterisk/extensions.conf`:

```ini
exten => 30,1,NoOp(Simple AGI test)
 same => n,AGI(hello_agi.py)
 same => n,Hangup()
```

Again, running AGI requires some special modules so add following to  `/etc/asterisk/modules.conf` :

```ini
load = res_speech.so
load = res_agi.so
```

Restart Asterisk (so that modules get loaded):

```bash
sudo systemctl restart asterisk
```

Test it from a SIP phone by dialing `30`. You should hear the built-in `hello-world` audio, and the Asterisk CLI should show the verbose message from the script.

### Commonly Used AGI Commands

AGI scripts communicate with Asterisk by printing commands to standard output and reading one response line from standard input. These are some of the most useful commands for introductory labs.

| AGI command      | What it does                                                 | Example                                        |
| ---------------- | ------------------------------------------------------------ | ---------------------------------------------- |
| `ANSWER`         | Answers the current call if it has not already been answered. | `ANSWER`                                       |
| `HANGUP`         | Hangs up the current call.                                   | `HANGUP`                                       |
| `VERBOSE`        | Prints a message to the Asterisk CLI. Useful for debugging.  | `VERBOSE "Hello from AGI" 1`                   |
| `STREAM FILE`    | Plays an audio file from the Asterisk sounds directory. Do not include the file extension. | `STREAM FILE hello-world ""`                   |
| `RECORD FILE`    | Records caller audio to a file. Asterisk expects the filename without the extension. | `RECORD FILE /tmp/input wav # 8000 0 BEEP s=2` |
| `GET DATA`       | Plays a prompt and waits for DTMF digits from the caller.    | `GET DATA enter-password 5000 4`               |
| `WAIT FOR DIGIT` | Waits for one DTMF digit for a given number of milliseconds. | `WAIT FOR DIGIT 5000`                          |
| `SAY NUMBER`     | Speaks a number using Asterisk's installed sound prompts.    | `SAY NUMBER 123 ""`                            |
| `SAY DIGITS`     | Speaks digits individually. Useful for phone numbers or codes. | `SAY DIGITS 1234 ""`                           |
| `SET VARIABLE`   | Sets an Asterisk channel variable from the AGI script.       | `SET VARIABLE TRANSCRIPT "hello"`              |
| `GET VARIABLE`   | Reads an Asterisk channel variable.                          | `GET VARIABLE CALLERID(num)`                   |
| `EXEC`           | Runs an Asterisk dialplan application from AGI.              | `EXEC Playback hello-world`                    |

Notes:

- `STREAM FILE`, `SAY NUMBER`, and `SAY DIGITS` usually include an escape-digits argument. Use `""` when you do not want digits to interrupt playback.
- `RECORD FILE` uses a timeout in milliseconds. In this lab, `8000` means record for up to 8 seconds.
- Many commands return a response such as `200 result=0`. Always read the response before sending the next command.
- For debugging, enable AGI debug in the Asterisk CLI with `agi set debug on`.

## 2.2 Install Python Dependencies with uv

In this lab, avoid installing Python packages into the system Python environment. Instead, use `uv` to create an isolated project environment for the AGI voicebot.

Create a dedicated project directory for the voicebot:

```bash
sudo mkdir -p /opt/asterisk-voicebot
sudo chown "$USER":"$USER" /opt/asterisk-voicebot
cd /opt/asterisk-voicebot
uv init --bare
uv add requests python-dotenv elevenlabs
```

This creates an isolated virtual environment managed by `uv`. The AGI script will run through `uv`, so Asterisk does not depend on globally installed Python packages.

Optional check:

```bash
uv run python -c "import requests, dotenv; print('uv Python environment is ready')"
```

## 2.3 Create the First AGI Script

Create an AGI script inside the `uv` project:

```bash
cd /opt/asterisk-voicebot
nvim voicebot.py
```

Add this initial version:

```python
#!/usr/bin/env python3
import os
import sys
import json
import time
import requests
from pathlib import Path
from io import BytesIO
from elevenlabs.client import ElevenLabs

ENV_FILE = "/etc/asterisk/asterisk.env"
RECORDING_BASENAME = f"/tmp/voicebot_input_{int(time.time())}"
RECORDING_WAV = RECORDING_BASENAME + ".wav"


def load_env(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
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
    response = agi_cmd(f"RECORD FILE {RECORDING_BASENAME} wav # 20000 0 BEEP s=4")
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

        agi_cmd('STREAM FILE "auth-thankyou" ""')
        agi_cmd("HANGUP")

    except Exception as exc:
        verbose(f"Voicebot error: {exc}", 1)
        agi_cmd('STREAM FILE "sorry" ""')
        agi_cmd("HANGUP")


if __name__ == "__main__":
    main()

```

Create a small AGI wrapper in Asterisk's AGI directory. This wrapper starts the real script through `uv`:

```bash
sudo tee /usr/share/asterisk/agi-bin/voicebot.py > /dev/null <<'EOF'
#!/bin/sh
cd /opt/asterisk-voicebot || exit 1
exec /usr/local/bin/uv run python voicebot.py
EOF
```

If `uv` is installed somewhere else, find it with `which uv` and update the wrapper path. For example, if `which uv` returns `/usr/local/bin/uv`, use that path in the `exec` line.

Set permissions:

```bash
sudo chmod +x /usr/share/asterisk/agi-bin/voicebot.py
sudo chown -R asterisk:asterisk /opt/asterisk-voicebot
sudo chown asterisk:asterisk /usr/share/asterisk/agi-bin/voicebot.py
```

## 2.4 Connect AGI to the Dialplan

Replace the IVR option `9` in `/etc/asterisk/extensions.conf` with:

```ini
exten => 9,1,NoOp(IVR selected option 9: AI voicebot STT test)
 same => n,AGI(voicebot.py)
 same => n,Hangup()
```

Reload:

```bash
sudo asterisk -rx "dialplan reload"
```

## 2.5 Test STT from a Call

Open the Asterisk CLI:

```bash
sudo asterisk -rvvv
```

Call the IVR:

1. Dial `20` or `30`.
2. Press `9` (if called `20`).
3. Speak a short sentence after the beep.
4. Wait for the call to finish.

Look for a line similar to:

```text
Transcription: What time is the next lab session?
```

### Troubleshooting STT

| Symptom | Likely Cause | Fix |
|---|---|---|
| No AGI output | Script not executable | Run `chmod +x` on the AGI wrapper |
| Permission denied | Wrong file owner | Run `chown asterisk:asterisk` |
| Missing API key | Env file not readable | Check `/etc/asterisk/voicebot.env` permissions |
| Empty transcription | Recording too short or silent | Speak clearly after beep |
| API 401 | Invalid API key | Replace key |
| API 404 | Endpoint/model mismatch | Confirm ElevenLabs STT endpoint and model in current docs |

### Checkpoint 2

You are ready to continue if:

- Calling `20` and pressing `9` starts the AGI script.
- The caller audio is recorded.
- The transcription appears in the Asterisk CLI.

# Block 3 — LLM Response Generation and TTS Playback

**Duration:** 50 minutes

In this block, you will transform the transcription into an answer and play that answer back to the caller.

## 3.1 Extend the AGI Script

Open the real script inside the `uv` project:

```bash
cd /opt/asterisk-voicebot
nvim voicebot.py
```

Add this as a new function to your script:

```python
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

```

And this to `main` function:

```python
reply_text = generate_llm_response(user_text)
verbose(f"LLM reply: {reply_text}", 1)
```

Complete version:

```python
#!/usr/bin/env python3
import os
import sys
import json
import time
import requests
from pathlib import Path
from io import BytesIO
from elevenlabs.client import ElevenLabs

ENV_FILE = "/etc/asterisk/asterisk.env"
RECORDING_BASENAME = f"/tmp/voicebot_input_{int(time.time())}"
RECORDING_WAV = RECORDING_BASENAME + ".wav"


def load_env(path):
    if not os.path.exists(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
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

        agi_cmd('STREAM FILE "auth-thankyou" ""')
        agi_cmd("HANGUP")

    except Exception as exc:
        verbose(f"Voicebot error: {exc}", 1)
        agi_cmd('STREAM FILE "sorry" ""')
        agi_cmd("HANGUP")


if __name__ == "__main__":
	main()
```

Try it out and see if you get an answer from the LLM.

Now add these excerpts to add Text-to-Speech functionality.

```python
import wave
import audioop
```

Add "constants":

```python
TMP_ID = int(time.time())
TTS_MP3 = f"/tmp/voicebot_reply_{TMP_ID}.mp3"
TTS_WAV_RAW = f"/tmp/voicebot_reply_raw_{TMP_ID}.wav"
TTS_WAV_ASTERISK = f"/tmp/voicebot_reply_{TMP_ID}.wav"
TTS_PLAYBACK_BASENAME = TTS_WAV_ASTERISK[:-4]
```

A new function to synthesize using Elevenlabs:

```python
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
```

And a function to convert the output to Asterisk-friendly format:

```python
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
```

And call it in main:

```python
mp3_path = synthesize_with_elevenlabs(reply_text)
playback_file = convert_audio_for_asterisk(mp3_path)
agi_cmd(f'STREAM FILE "{playback_file}" ""')
```

Complete code should then look like this:

```python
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
```

Make sure permissions are still correct:

```bash
sudo chmod +x /var/lib/asterisk/agi-bin/voicebot.py
sudo chown -R asterisk:asterisk /opt/asterisk-voicebot
sudo chown asterisk:asterisk /var/lib/asterisk/agi-bin/voicebot.py
```

## 3.2 Test the Full Voicebot

Open the Asterisk CLI:

```bash
sudo asterisk -rvvv
```

Call flow:

1. Dial `700`.
2. Press `9`.
3. Speak after the beep.
4. Wait while the AGI script performs:
   - recording,
   - STT,
   - LLM generation,
   - TTS synthesis,
   - audio conversion,
   - playback.
5. Listen to the generated answer.

Try these prompts:

- “What is Asterisk PBX?”
- “Explain SIP in one sentence.”
- “What did we configure in this lab?”

## 3.3 Add Better IVR Audio Prompts

The built-in `hello-world` prompt is useful for testing, but a real IVR should describe the options.

Create a custom text prompt:

```text
Welcome to the Asterisk AI lab. Press 1 for extension 1001. Press 2 for extension 1002. Press 9 to talk to the AI voice assistant.
```

Generate this audio using your preferred TTS workflow, convert it to Asterisk-compatible WAV, and store it as:

```bash
/var/lib/asterisk/sounds/en/lab-ivr-main.wav
```

Required format:

```text
WAV, mono, 8000 Hz, 16-bit PCM
```

Example conversion:

```bash
sudo ffmpeg -y -i lab-ivr-main.mp3 -ar 8000 -ac 1 -sample_fmt s16 /var/lib/asterisk/sounds/en/lab-ivr-main.wav
sudo chown asterisk:asterisk /var/lib/asterisk/sounds/en/lab-ivr-main.wav
```

Then change the IVR line:

```ini
same => n,Background(hello-world)
```

to:

```ini
same => n,Background(lab-ivr-main)
```

Reload:

```bash
sudo asterisk -rx "dialplan reload"
```

## 3.4 Final Dialplan Example

Your final `[from-internal]` context should look similar to this:

```ini
[from-internal]
exten => _1X,1,Answer()
  same => n,Dial(PJSIP/${EXTEN})
  same => n,Hangup()

exten => 20,1,Goto(ivr,s,1)

exten => 30,1,NoOp(Simple AGI test)
  ;same => n,AGI(hello_agi.py)
  same => n,AGI(voicebot.py)
  same => n,Hangup()

[ivr]
exten => s,1,Answer()
 same => n,Set(TIMEOUT(response)=8)
 same => n,Set(TIMEOUT(digit)=3)
 same => n,Background(hello-world)
 same => n,WaitExten(8)

exten => 1,1,NoOp(IVR selected option 1: call 10)
 same => n,Dial(PJSIP/10,20)
 same => n,Hangup()

exten => 2,1,NoOp(IVR selected option 2: call 11)
 same => n,Dial(PJSIP/11,20)
 same => n,Hangup()

exten => 9,1,NoOp(IVR selected option 9: voicebot placeholder)
 same => n,AGI(voicebot.py)
 same => n,Hangup()

exten => i,1,Playback(pbx-invalid)
 same => n,Goto(s,1)

exten => t,1,Playback(vm-goodbye)
 same => n,Hangup()

```

# Troubleshooting Reference

## Asterisk CLI Commands

```asterisk
core set verbose 5
core set debug 3
pjsip show endpoints
pjsip show contacts
pjsip set logger on
dialplan show lab-local
agi set debug on
```

## Common Problems

| Problem | Diagnostic Command | Likely Fix |
|---|---|---|
| Phone will not register | `pjsip show contacts` | Check username, password, server IP |
| Calls fail immediately | `dialplan show lab-local` | Check endpoint context matches dialplan context |
| IVR does not accept digits | `core set verbose 5` | Check `WaitExten()` and DTMF mode |
| AGI does not run | `agi set debug on` | Check script path and executable bit |
| Recording missing | `ls -lh /tmp/voicebot_input_*` | Check Asterisk permissions |
| STT fails | Asterisk CLI verbose output | Check API key, endpoint, model, audio format |
| LLM fails | Asterisk CLI verbose output | Check API key, base URL, model name |
| TTS plays nothing | `file /tmp/voicebot_reply_*.wav` | Convert to 8 kHz mono WAV |

# Extension Tasks

If you finish early, try one of the following:

1. Add extension `800` that directly launches the AI voicebot without the IVR.
2. Add a maximum response length rule to the system prompt.
3. Save call transcripts to `/var/log/asterisk/voicebot.log`.
4. Add a confirmation step before sending speech to the LLM.
5. Replace single-turn interaction with a two-turn conversation.
6. Add a local “lab knowledge base” prompt about Asterisk.

# Reflection Questions

1. What is the role of `pjsip.conf` compared with `extensions.conf`?
2. Why does Asterisk require careful audio format handling?
3. Where does latency appear in this architecture?
4. What security risks appear when connecting a PBX to public AI APIs?
5. How could this architecture be improved for production?

# Production Considerations

This lab is intentionally simple. A production-grade version should include:

- TLS and SRTP for SIP security.
- Strict firewall rules.
- Authentication and rate limiting.
- Proper logging and monitoring.
- Retry and timeout handling.
- Queue-based async processing.
- Prompt injection protection.
- PII redaction before external API calls.
- Explicit user consent for recording and transcription.
- Cost controls for STT, LLM, and TTS usage.

# End State

At the end of the 150-minute lab, you should have a working local PBX with:

- two local SIP extensions,
- a simple IVR,
- caller speech recording,
- speech-to-text transcription,
- LLM response generation,
- ElevenLabs text-to-speech output,
- generated audio playback to the caller.s
