#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit Google Gemini TTS (Stimme pro Fenster: Feld "stimme").

Jeder Absatz wird einzeln gesprochen und dann mit kurzer Pause zu EINER Aufnahme zusammengesetzt.
So sind die Startzeiten der Absätze exakt bekannt (Mitmarkieren im Player).
Ergebnis: audio/<nr>.mp3 und audio/<nr>.json ({"starts": [Sekunden je Absatz]}).
Wichtig: nur den reinen Text senden. Jede Regieanweisung im Prompt wird sonst mitgesprochen.

Aufruf:  GEMINI_API_KEY=... python3 make_audio_gemini.py [fenster-nr ...]
Benötigt: node, ffmpeg, Google-Key mit Abrechnung (der Gratis-Tarif erlaubt nur ca. 10 Anfragen/Tag).
Rohdaten der einzelnen Absätze werden in RAW_DIR (Standard: audio_raw/) zwischengespeichert, ein Abbruch kann fortgesetzt werden.
"""
import base64, json, os, subprocess, sys, time, wave, urllib.request, urllib.error
import numpy as np
from pathlib import Path

MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
RAW = Path(os.environ.get("RAW_DIR", "audio_raw")); RAW.mkdir(parents=True, exist_ok=True)
PAUSE = 0.7   # Sekunden Stille zwischen den Absätzen
RATE = 24000

def sh(*a): return subprocess.run(a, check=True, capture_output=True, text=True)

def synth(text, voice, pcm_file):
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    for versuch in range(8):
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try:
            d = json.loads(urllib.request.urlopen(req, timeout=300).read())
            pcm_file.write_bytes(base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])); return
        except (urllib.error.HTTPError, KeyError, IndexError) as e:
            print(f"    Versuch {versuch+1} fehlgeschlagen ({e}), warte ..."); time.sleep(15 * (versuch + 1))
    sys.exit("Aufgegeben.")

def clip(pcm_file, wav_file):
    """Stille an Anfang/Ende kürzen und die Lautstärke angleichen, damit alle Absätze gleich laut klingen."""
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", str(pcm_file),
       "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,"
              "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.1,areverse,loudnorm=I=-18:TP=-2:LRA=7",
       "-ar", str(RATE), "-ac", "1", str(wav_file))
    with wave.open(str(wav_file)) as w: return w.readframes(w.getnframes())

def grundton(pcm_file):
    """Mittlere Stimmhöhe (Hz) eines Absatzes. Dient dazu, Ausreißer zu finden: bei Einzelanfragen
    klingt die Stimme manchmal deutlich höher oder tiefer als der Rest."""
    x = np.frombuffer(pcm_file.read_bytes(), dtype=np.int16).astype(float) / 32768
    fl, hop, lo, hi = int(.04 * RATE), int(.02 * RATE), int(RATE / 300), int(RATE / 70); vals = []
    for st in range(0, len(x) - fl, hop):
        fr = x[st:st + fl] - x[st:st + fl].mean()
        if np.sqrt((fr ** 2).mean()) < 0.01: continue
        ac = np.correlate(fr, fr, "full")[fl - 1:]; ac /= ac[0] + 1e-9
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.5: vals.append(RATE / k)
    return float(np.median(vals)) if vals else 0.0

TOLERANZ = 0.12   # erlaubte Abweichung vom Median der Geschichte

def konsistent(nr, s):
    """Sorgt dafür, dass alle Absätze einer Geschichte gleich klingen: Ausreißer werden neu gesprochen."""
    n = len(s["text"])
    for runde in range(6):
        hz = [grundton(RAW / f"{nr}_{i+1:02d}.pcm") for i in range(n)]; med = float(np.median(hz))
        schlecht = [i for i, v in enumerate(hz) if abs(v - med) > TOLERANZ * med]
        print(f"  Stimmhöhe Median {med:.0f} Hz, Ausreißer: {[(i+1, round(hz[i])) for i in schlecht] or 'keine'}")
        if not schlecht: return
        for i in schlecht:
            (RAW / f"{nr}_{i+1:02d}.pcm").unlink(); synth(s["text"][i], s["stimme"], RAW / f"{nr}_{i+1:02d}.pcm")
    print("  Hinweis: nicht alle Ausreißer ließen sich beseitigen, bitte anhören.")

stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
Path("audio").mkdir(exist_ok=True)
for nr in (sys.argv[1:] or sorted(stories, key=int)):
    s = stories[nr]; frames = []; starts = []; t = 0.0
    print(f"Fenster {nr} ({s['stimme']}):")
    for i, text in enumerate(s["text"]):
        pcm = RAW / f"{nr}_{i+1:02d}.pcm"
        if not pcm.exists(): synth(text, s["stimme"], pcm)
    konsistent(nr, s)
    for i, text in enumerate(s["text"]):
        pcm = RAW / f"{nr}_{i+1:02d}.pcm"
        data = clip(pcm, RAW / f"{nr}_{i+1:02d}.wav")
        starts.append(round(t, 2)); frames.append(data); dur = len(data) / 2 / RATE
        frames.append(b"\x00\x00" * int(RATE * PAUSE)); t += dur + PAUSE
        print(f"  Absatz {i+1}: {dur:.1f}s")
    full = RAW / f"{nr}.wav"
    with wave.open(str(full), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(b"".join(frames))
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(full), "-b:a", "64k", f"audio/{nr}.mp3")
    Path(f"audio/{nr}.json").write_text(json.dumps({"starts": starts}))
    print(f"  fertig: {t:.0f} s, Starts {starts}")
