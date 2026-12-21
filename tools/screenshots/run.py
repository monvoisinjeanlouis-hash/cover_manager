"""Captures d'écran de la documentation : panneau et carte réels, Home Assistant simulé.

Usage, depuis la racine du dépôt :
    npm pack @mdi/js@7 && tar xzf mdi-js-*.tgz package/mdi.js -O > tools/screenshots/mdi.js
    python3 -m http.server 8765 --bind 127.0.0.1 &
    python tools/screenshots/run.py [scénario…]

Chaque scénario de scenarios.js est rendu par Chrome headless, puis recadré sur
la zone visée et enregistré dans docs/screenshots/. Requiert Pillow.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

from PIL import Image

HERE = Path(__file__).parent
OUT = HERE.parent.parent / "docs" / "screenshots"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
BASE = "http://127.0.0.1:8765/tools/screenshots/harness.html?s="
SCALE = 2
OUT.mkdir(parents=True, exist_ok=True)

names = sys.argv[1:] or re.findall(r'^  "([a-z-]+)": \{', (HERE / "scenarios.js").read_text(), re.M)
card = set(re.findall(r'^  "([a-z-]+)": \{\n    kind: "card"', (HERE / "scenarios.js").read_text(), re.M))
common = [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--no-first-run",
          "--virtual-time-budget=4000", f"--force-device-scale-factor={SCALE}", "--lang=fr-FR"]
env = {"TZ": "Europe/Paris", "PATH": "/usr/bin:/bin"}

for name in names:
    width = 560 if name in card else 1040
    size = f"--window-size={width},3200"
    dom = subprocess.run([*common, size, "--dump-dom", BASE + name], capture_output=True, text=True, env=env, timeout=90).stdout
    m = re.search(r'<pre id="rect">(.*?)</pre>', dom, re.S)
    if not m or not m.group(1).strip():
        print(f"{name}: pas de zone", file=sys.stderr)
        continue
    rect = json.loads(m.group(1))
    raw = OUT / f"{name}.raw.png"
    subprocess.run([*common, size, f"--screenshot={raw}", BASE + name], capture_output=True, env=env, timeout=90)
    img = Image.open(raw)
    maxh = 0
    mh = re.search(rf'"{name}": \{{[^\n]*\n(?:(?!\n  "|\n}}).)*?maxH: (\d+)', (HERE / "scenarios.js").read_text(), re.S)
    if mh:
        maxh = int(mh.group(1))
    h = min(rect["h"], maxh) if maxh else rect["h"]
    box = tuple(round(v * SCALE) for v in (rect["x"], rect["y"], rect["x"] + rect["w"], rect["y"] + h))
    img.crop(box).save(OUT / f"{name}.png", optimize=True)
    raw.unlink()
    print(f"{name}: {box[2] - box[0]}x{box[3] - box[1]}")
