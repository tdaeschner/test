#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit Google Gemini TTS (Stimme pro Fenster: Feld "stimme").

Eine Geschichte = EINE Anfrage (der Gratis-Tarif erlaubt nur ca. 10 Anfragen pro Tag und Modell).
Ergebnis: audio/<nr>.mp3 (durchgehend) und audio/<nr>.json (Startzeit je Absatz, damit die Seite mitmarkiert).
Wichtig: nur den reinen Text senden. Jede Regieanweisung im Prompt wird sonst mitgesprochen.

Aufruf:  GEMINI_API_KEY=... python3 make_audio_gemini.py [fenster-nr ...]
Benötigt: node, ffmpeg. Key aus Google AI Studio.
"""
import base64, json, os, subprocess, sys, re, urllib.request, urllib.error
from pathlib import Path

MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
RAW = Path(os.environ.get("RAW_DIR", "audio_raw"))  # Rohaufnahmen, nicht im Repo nötig
RAW.mkdir(exist_ok=True)

def sh(*a, **k): return subprocess.run(a, check=True, capture_output=True, text=True, **k)

def synth(text, voice, pcm_file):
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
        data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
    d = json.loads(urllib.request.urlopen(req, timeout=600).read())
    pcm_file.write_bytes(base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"]))

def finish(pcm_file, paras, nr):
    """Schreibt audio/<nr>.mp3 (eine durchgehende Aufnahme) und audio/<nr>.json (Startzeit je Absatz fürs Mitmarkieren)."""
    wav = pcm_file.with_suffix(".wav")
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm_file), str(wav))
    total = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)).stdout)
    log = subprocess.run(["ffmpeg", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.15", "-f", "null", "-"], capture_output=True, text=True).stderr
    mids = [(float(a) + float(b)) / 2 for a, b in zip(re.findall(r"silence_start: ([0-9.]+)", log), re.findall(r"silence_end: ([0-9.]+)", log))]
    lens = [len(p) for p in paras]; ideal = []; cum = 0
    for l in lens[:-1]:
        cum += l; ideal.append(total * cum / sum(lens))
    # Pro Absatzgrenze einen Zeitpunkt wählen: aufsteigend, nah an der nach Textlänge erwarteten Stelle (dynamische Programmierung).
    # Kandidaten sind erkannte Pausen (Strafe 0) und die erwarteten Stellen selbst (Strafe 1,5 s), falls keine Pause in der Nähe liegt.
    cands = sorted([(t, 0.0) for t in mids] + [(t, 1.5) for t in ideal])
    INF = 1e9; n, m = len(ideal), len(cands)
    cost = [[INF] * m for _ in range(n)]; back = [[0] * m for _ in range(n)]
    for j in range(m): cost[0][j] = abs(cands[j][0] - ideal[0]) + cands[j][1]
    for i in range(1, n):
        best, bj = INF, 0
        for j in range(m):
            if j > 0 and cost[i-1][j-1] < best: best, bj = cost[i-1][j-1], j - 1
            if best < INF and cands[j][0] > cands[bj][0] - 1e-9 and j > bj:
                cost[i][j] = best + abs(cands[j][0] - ideal[i]) + cands[j][1]; back[i][j] = bj
    j = min(range(m), key=lambda x: cost[n-1][x]); picks = []
    for i in range(n - 1, -1, -1): picks.append(cands[j][0]); j = back[i][j]
    starts = [0.0] + [round(t, 2) for t in reversed(picks)]
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2", "-b:a", "64k", f"audio/{nr}.mp3")
    Path(f"audio/{nr}.json").write_text(json.dumps({"starts": starts}))
    print(f"  {total:.0f} s gesamt, Absatzstarts: {starts}")

stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
for nr in (sys.argv[1:] or sorted(stories, key=int)):
    s = stories[nr]; pcm = RAW / f"{nr}.pcm"
    if not pcm.exists():
        print(f"Fenster {nr}: vertone mit {s['stimme']} ...")
        synth("\n\n".join(s["text"]), s["stimme"], pcm)
    Path("audio").mkdir(exist_ok=True)
    finish(pcm, s["text"], nr)
