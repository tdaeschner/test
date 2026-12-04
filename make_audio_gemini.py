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

def align(paras, pauses, total):
    """Legt die Satzzeichen des Textes auf die hörbaren Pausen der Aufnahme (Sequenz-Alignment) und
    liefert die Startzeit jedes Absatzes. Wo am Absatzwechsel keine Pause zu hören ist, wird zwischen den Ankern interpolieren."""
    import bisect
    text = "\n\n".join(paras); N = len(text)
    ev = [m.end() for m in re.finditer(r"[,.;:!?]", text)]
    ends = []; c = 0
    for p in paras: c += len(p); ends.append(c); c += 2
    mids = [(a + b) / 2 for a, b in pauses]
    def interp(anchors, x):
        xs = [a for a, _ in anchors]; k = bisect.bisect_right(xs, x)
        if k == 0: return anchors[0][1]
        if k == len(anchors): return anchors[-1][1]
        (x0, y0), (x1, y1) = anchors[k-1], anchors[k]
        return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    anchors = [(0, 0.0), (N, total)]; match = {}
    SE, SP, MAXD = 1.2, 0.3, 2.0       # Strafen für nicht zugeordnetes Satzzeichen / nicht zugeordnete Pause, max. Abweichung in Sekunden
    for _ in range(4):
        n, m = len(ev), len(mids); INF = 1e9
        dp = [[INF] * (m + 1) for _ in range(n + 1)]; dp[0][0] = 0
        for j in range(1, m + 1): dp[0][j] = j * SP
        for i in range(1, n + 1): dp[i][0] = i * SE
        for i in range(1, n + 1):
            pred = interp(anchors, ev[i-1])
            for j in range(1, m + 1):
                d = abs(pred - mids[j-1]); best = min(dp[i-1][j] + SE, dp[i][j-1] + SP)
                if d <= MAXD: best = min(best, dp[i-1][j-1] + d)
                dp[i][j] = best
        match = {}; i, j = n, m
        while i > 0 and j > 0:
            pred = interp(anchors, ev[i-1]); d = abs(pred - mids[j-1])
            if d <= MAXD and abs(dp[i][j] - (dp[i-1][j-1] + d)) < 1e-9: match[ev[i-1]] = j - 1; i -= 1; j -= 1
            elif abs(dp[i][j] - (dp[i-1][j] + SE)) < 1e-9: i -= 1
            else: j -= 1
        anchors = [(0, 0.0)] + sorted((c, mids[k]) for c, k in match.items()) + [(N, total)]
    starts = [0.0]
    for e in ends[:-1]:
        last = max((c for c in ev if c <= e), default=None)   # letztes Satzzeichen des Absatzes (auch vor einem schließenden Anführungszeichen)
        if last is not None and e - last <= 2 and last in match: e = last
        if e in match: starts.append(round(pauses[match[e]][1] - 0.05, 2))   # Absatzende war ein Satzzeichen mit hörbarer Pause: nächster Absatz beginnt, wenn die Stimme wieder einsetzt
        else: starts.append(round(interp(anchors, e + 1), 2))
    print(f"  {len(match)} von {len(ev)} Satzzeichen den Pausen zugeordnet")
    return starts

def finish(pcm_file, paras, nr):
    """Schreibt audio/<nr>.mp3 (eine durchgehende Aufnahme) und audio/<nr>.json (Startzeit je Absatz fürs Mitmarkieren)."""
    wav = pcm_file.with_suffix(".wav")
    sh("ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", "24000", "-ac", "1", "-i", str(pcm_file), str(wav))
    total = float(sh("ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)).stdout)
    log = subprocess.run(["ffmpeg", "-i", str(wav), "-af", "silencedetect=noise=-35dB:d=0.15", "-f", "null", "-"], capture_output=True, text=True).stderr
    pauses = [(float(a), float(b)) for a, b in zip(re.findall(r"silence_start: ([0-9.]+)", log), re.findall(r"silence_end: ([0-9.]+)", log))]
    starts = align(paras, pauses, total)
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
