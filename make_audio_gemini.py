#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit Google Gemini TTS (Stimme pro Fenster: Feld "stimme").

Aufruf:  GEMINI_API_KEY=... python3 make_audio_gemini.py [fenster-nr ...]
Fortsetzen nach Abbruch (Google-Limit):  AB_ABSATZ=5 GEMINI_API_KEY=... python3 make_audio_gemini.py 2
Ergebnis: audio/<nr>/<absatz>.mp3 (ein Absatz pro Datei, damit die Seite mitmarkieren kann)
Benötigt: node, ffmpeg. Key aus Google AI Studio.
"""
import base64, json, os, subprocess, sys, time, urllib.error, urllib.request
from pathlib import Path

MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-3.8-flash-tts")
STYLE = ("Lies den folgenden deutschen Märchentext als warmer, gütiger, älterer Geschichtenerzähler am Kamin vor. "
         "Ruhiges Tempo, tiefe sonore Stimme, lebendige Betonung, sanfte Pausen, mit Gefühl und leichtem Lächeln. Text:\n\n")

def tts(text, voice, out):
    body = {"contents": [{"parts": [{"text": STYLE + text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for versuch in range(10):
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try:
            d = json.loads(urllib.request.urlopen(req, timeout=180).read())
            part = d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]
            break
        except (urllib.error.HTTPError, KeyError, IndexError) as e:   # Limit erreicht oder leere Antwort: warten, nochmal
            print(f"  Versuch {versuch+1} fehlgeschlagen ({e}), warte ..."); time.sleep(30)
    else:
        sys.exit("Aufgegeben.")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", "-",
                    "-af", "silenceremove=stop_periods=-1:stop_duration=1.2:stop_threshold=-45dB", "-b:a", "64k", out],
                   input=base64.b64decode(part), check=True)

stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
for nr in (sys.argv[1:] or sorted(stories, key=int)):
    voice = stories[nr]["stimme"]
    out = Path("audio") / nr; out.mkdir(parents=True, exist_ok=True)
    for i, t in enumerate(stories[nr]["text"]):
        if i + 1 < int(os.environ.get("AB_ABSATZ", "1")): continue
        tts(t, voice, str(out / f"{i+1:02d}.mp3"))
        print(f"Fenster {nr} ({voice}), Absatz {i+1}/{len(stories[nr]['text'])}: ok")
