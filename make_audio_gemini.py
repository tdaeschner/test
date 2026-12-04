#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit Google Gemini TTS (Stimme pro Fenster: Feld "stimme").

Pro Geschichte EINE Anfrage, damit von Anfang bis Ende dieselbe Stimme spricht.
Die Stimmhöhe wird über die Geschichte hinweg geprüft (manchmal "driftet" die Stimme); bei zu starkem Drift
wird die Geschichte neu erzeugt und die stabilste Fassung behalten.
Die Startzeiten der Absätze (fürs Mitmarkieren) ermittelt Gemini per Audio-Analyse; sie rasten auf die nächste Sprechpause ein.
Wichtig: nur den reinen Text senden. Jede Regieanweisung im Prompt wird sonst mitgesprochen.

Ergebnis: audio/<nr>.mp3 und audio/<nr>.json ({"starts": [Sekunden je Absatz]}).
Aufruf:  GEMINI_API_KEY=... python3 make_audio_gemini.py [fenster-nr ...]
Benötigt: node, ffmpeg, numpy, Google-Key mit Abrechnung. Zwischenstände liegen in RAW_DIR (Standard: audio_raw/).
"""
import base64, json, os, re, subprocess, sys, time, urllib.request, urllib.error
from pathlib import Path
import numpy as np

TTS_MODEL = os.environ.get("GEMINI_TTS_MODEL", "gemini-2.5-flash-preview-tts")
ANALYSE_MODEL = os.environ.get("GEMINI_ANALYSE_MODEL", "gemini-3.8-flash")
RAW = Path(os.environ.get("RAW_DIR", "audio_raw")); RAW.mkdir(parents=True, exist_ok=True)
RATE = 24000
MAX_DRIFT = 0.15      # erlaubte Schwankung der Stimmhöhe über die Geschichte (Anteil am Median)
VERSUCHE = 5

def sh(*a): return subprocess.run(a, check=True, capture_output=True, text=True)

def api(model, body, timeout=600):
    for versuch in range(8):
        req = urllib.request.Request(f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=json.dumps(body).encode(), headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]})
        try: return json.loads(urllib.request.urlopen(req, timeout=timeout).read())
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504):   # Limit oder Serverproblem: warten und wiederholen; alles andere ist ein echter Fehler
                sys.exit(f"Fehler {e.code} von Google: {e.read()[:300]}")
            print(f"    Versuch {versuch+1} fehlgeschlagen ({e}), warte ..."); time.sleep(15 * (versuch + 1))
    sys.exit("Aufgegeben.")

def synth(text, voice):
    body = {"contents": [{"parts": [{"text": text}]}],
            "generationConfig": {"responseModalities": ["AUDIO"],
                "speechConfig": {"voiceConfig": {"prebuiltVoiceConfig": {"voiceName": voice}}}}}
    d = api(TTS_MODEL, body)
    return base64.b64decode(d["candidates"][0]["content"]["parts"][0]["inlineData"]["data"])

def f0_median(x):
    fl, hop, lo, hi = int(.04 * RATE), int(.02 * RATE), int(RATE / 300), int(RATE / 70); vals = []
    for st in range(0, len(x) - fl, hop):
        fr = x[st:st + fl] - x[st:st + fl].mean()
        if np.sqrt((fr ** 2).mean()) < 0.01: continue
        ac = np.correlate(fr, fr, "full")[fl - 1:]; ac /= ac[0] + 1e-9
        k = lo + int(np.argmax(ac[lo:hi]))
        if ac[k] > 0.5: vals.append(RATE / k)
    return float(np.median(vals)) if vals else 0.0

def drift(pcm):
    """Schwankung der Stimmhöhe über die Aufnahme: Median je Achtel, (max-min)/Median."""
    x = np.frombuffer(pcm, dtype=np.int16).astype(float) / 32768
    teile = [f0_median(c) for c in np.array_split(x, 8)]
    return (max(teile) - min(teile)) / float(np.median(teile)), teile

def starts_per_gemini(mp3, paras, total):
    """Gemini hört die Aufnahme ab und nennt, wann jeder Absatz beginnt."""
    liste = "\n".join(f"{i+1}. {p[:60]}" for i, p in enumerate(paras))
    prompt = (f"Das ist eine deutsche Vorlesung von {total:.0f} Sekunden Länge. Sie besteht aus {len(paras)} Absätzen, die so beginnen:\n{liste}\n"
              "Gib für jeden Absatz an, bei welcher Sekunde (auf eine Dezimalstelle genau) der Sprecher die ersten Worte dieses Absatzes zu sprechen beginnt. "
              "Antworte nur mit einem JSON-Array von Zahlen, einer pro Absatz, aufsteigend; der erste Wert ist die Sekunde des ersten Wortes.")
    body = {"contents": [{"parts": [{"inlineData": {"mimeType": "audio/mp3", "data": base64.b64encode(mp3.read_bytes()).decode()}}, {"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0}}
    d = api(ANALYSE_MODEL, body, 300)
    t = json.loads(d["candidates"][0]["content"]["parts"][0]["text"])
    assert len(t) == len(paras) and all(b > a for a, b in zip(t, t[1:])), f"unplausible Zeitangaben: {t}"
    return [float(v) for v in t]

def einrasten(grob, audiodatei):
    """Jeder Gemini-Zeitpunkt rastet auf das Ende der nächsten Sprechpause ein (dort setzt die Stimme wieder ein), wenn eine in ±1,2 s liegt."""
    log = subprocess.run(["ffmpeg", "-i", str(audiodatei), "-af", "silencedetect=noise=-35dB:d=0.15", "-f", "null", "-"], capture_output=True, text=True).stderr
    ends = [float(v) for v in re.findall(r"silence_end: ([0-9.]+)", log)]
    out = [0.0]
    for t in grob[1:]:
        nah = min(ends, key=lambda e: abs(e - t), default=None)
        out.append(round(nah - 0.05, 2) if nah is not None and abs(nah - t) <= 1.2 else round(t, 2))
    return out

stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
Path("audio").mkdir(exist_ok=True)
for nr in (sys.argv[1:] or sorted(stories, key=int)):
    s = stories[nr]; text = "\n\n".join(s["text"]); pcm_file = RAW / f"{nr}.pcm"
    print(f"Fenster {nr} ({s['stimme']}):")
    if pcm_file.exists():
        pcm = pcm_file.read_bytes(); dr, teile = drift(pcm); print(f"  vorhandene Aufnahme: Drift {dr:.0%}")
    else:
        pcm, dr = None, 9
    best = (dr, pcm) if pcm else (9, None)
    versuch = 0
    while best[0] > MAX_DRIFT and versuch < VERSUCHE:
        versuch += 1; p = synth(text, s["stimme"]); dr, teile = drift(p)
        print(f"  Versuch {versuch}: Drift {dr:.0%}, Stimmhöhe je Achtel {[round(v) for v in teile]}")
        if dr < best[0]: best = (dr, p)
    dr, pcm = best; pcm_file.write_bytes(pcm)
    print(f"  gewählt: Drift {dr:.0%}" + ("  (Grenze nicht erreicht, bitte anhören)" if dr > MAX_DRIFT else ""))
    wav = RAW / f"{nr}.wav"
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", str(pcm_file), str(wav))
    sh("ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-af", "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.2", "-b:a", "64k", f"audio/{nr}.mp3")
    total = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f"audio/{nr}.mp3").stdout)
    grob = starts_per_gemini(Path(f"audio/{nr}.mp3"), s["text"], total)
    starts = einrasten(grob, f"audio/{nr}.mp3")   # Pausen in der MP3 suchen, denn die Zeiten gelten für die MP3
    Path(f"audio/{nr}.json").write_text(json.dumps({"starts": starts}))
    print(f"  Gemini-Zeiten {grob}\n  eingerastet   {starts}")
