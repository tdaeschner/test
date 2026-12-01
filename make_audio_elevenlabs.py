#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit ElevenLabs (Stimme "Bill").

Aufruf:  ELEVENLABS_API_KEY=... python3 make_audio_elevenlabs.py [fenster-nr ...]
Ergebnis: audio/<nr>/<absatz>.mp3 (ein Absatz pro Datei, damit die Seite mitmarkieren kann)
Benötigt: node, ffmpeg nicht nötig. API-Key braucht die Rechte "Text to Speech" (und "Voices: Read").
"""
import json, os, subprocess, sys, urllib.request
from pathlib import Path

VOICE = "pqHfZKP75CvOlQylNhV4"  # Bill
SETTINGS = {"stability": 0.35, "similarity_boost": 0.75, "style": 0.55, "use_speaker_boost": True, "speed": 0.93}
key = os.environ.get("ELEVENLABS_API_KEY", "proxy-injected")

stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
for nr in (sys.argv[1:] or sorted(stories, key=int)):
    texts = stories[nr]["text"]
    out = Path("audio") / nr; out.mkdir(parents=True, exist_ok=True)
    for i, t in enumerate(texts):
        body = {"text": t, "model_id": "eleven_multilingual_v2", "language_code": "de", "voice_settings": SETTINGS}
        if i > 0: body["previous_text"] = texts[i - 1]      # sorgt für gleichbleibenden Tonfall über Absätze hinweg
        if i < len(texts) - 1: body["next_text"] = texts[i + 1]
        req = urllib.request.Request(f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_64",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "xi-api-key": key})
        (out / f"{i+1:02d}.mp3").write_bytes(urllib.request.urlopen(req, timeout=120).read())
        print(f"Fenster {nr}, Absatz {i+1}/{len(texts)}: ok")
