#!/bin/sh
cd /opt/asterisk-voicebot || exit 1
exec /usr/local/bin/uv run python voicebot.py
