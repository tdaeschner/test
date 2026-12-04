#!/usr/bin/env python3
"""Vertont die Geschichten aus stories.js mit einer lokalen deutschen Stimme (Piper "Thorsten" via sherpa-onnx).

Voraussetzungen:  pip install "sherpa-onnx==1.12.40" numpy  (2.x funktioniert nicht mit diesem Modell) ; ffmpeg
Modell:  https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/vits-piper-de_DE-thorsten-medium.tar.bz2
Aufruf:  python3 make_audio.py PFAD/ZUM/ENTPACKTEN/MODELLORDNER [fenster-nr ...]
Ergebnis: audio/<nr>/<absatz>.mp3 (ein Absatz pro Datei, damit die Seite mitmarkieren kann)
"""
import json, subprocess, sys, wave
from pathlib import Path
import numpy as np
import sherpa_onnx

if len(sys.argv) < 2:
    sys.exit(__doc__)
model = Path(sys.argv[1])
js = Path("stories.js").read_text(encoding="utf-8")
stories = json.loads(subprocess.check_output(
    ["node", "-e", "global.window={};eval(require('fs').readFileSync('stories.js','utf8'));console.log(JSON.stringify(window.STORIES))"]))
nrs = sys.argv[2:] or sorted(stories, key=int)

tts = sherpa_onnx.OfflineTts(sherpa_onnx.OfflineTtsConfig(
    model=sherpa_onnx.OfflineTtsModelConfig(vits=sherpa_onnx.OfflineTtsVitsModelConfig(
        model=str(next(model.glob("*.onnx"))), tokens=str(model / "tokens.txt"), data_dir=str(model / "espeak-ng-data"),
        length_scale=1.12,   # >1 = etwas langsamer, ruhiger Vorlesestil
        noise_scale=0.6, noise_scale_w=0.7),
        num_threads=4), max_num_sentences=1))

for nr in nrs:
    out = Path("audio") / str(nr); out.mkdir(parents=True, exist_ok=True)
    for i, text in enumerate(stories[nr]["text"]):
        a = tts.generate(text.replace("„", "").replace("“", ""), sid=0, speed=1.0)
        pcm = np.concatenate([np.array(a.samples), np.zeros(int(a.sample_rate * 0.5))])  # 0,5 s Pause am Ende
        wav = out / f"{i+1:02d}.wav"
        with wave.open(str(wav), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(a.sample_rate)
            w.writeframes((np.clip(pcm, -1, 1) * 32767).astype(np.int16).tobytes())
        subprocess.check_call(["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-codec:a", "libmp3lame", "-b:a", "64k", "-ac", "1", str(out / f"{i+1:02d}.mp3")])
        wav.unlink()
        print(f"Fenster {nr}, Absatz {i+1}: ok")
