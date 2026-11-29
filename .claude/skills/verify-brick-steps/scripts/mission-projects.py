"""Write each mission's SPIKE App project and the block lines its card shows, for spike-app.mjs open.

    uv run python .claude/skills/verify-brick-steps/scripts/mission-projects.py OUT_DIR [SLUG ...]

Uses the build's own code (export.load_mission_views). Writes OUT_DIR/<slug>-<n>.llsp3 and OUT_DIR/expected.json
({file: {"title": download name, "lines": card lines top to bottom}}). No slugs: every model.
"""
import json
import re
import sys
from html import unescape
from pathlib import Path

import yaml

from lego_creator.export import load_mission_views

ROOT = Path(__file__).resolve().parents[4]
if len(sys.argv) < 2:
    sys.exit(__doc__)
out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
slugs = sys.argv[2:] or sorted(p.parent.name for p in (ROOT / "models").glob("*/model.yaml"))
expected = {}
for slug in slugs:
    model = ROOT / "models" / slug
    meta = yaml.safe_load((model / "model.yaml").read_text(encoding="utf-8"))
    for k, view in enumerate(load_mission_views(ROOT, model, meta), 1):
        name = f"{slug}-{k}.llsp3"
        (out / name).write_bytes(view.project)
        lines = re.findall(r'<span class="block-text t-button">(.*?)</span>(?=<ol|</li>)', view.blocks)
        expected[name] = {"title": view.download, "lines": [unescape(re.sub(r"<[^>]+>", "", line)) for line in lines]}
(out / "expected.json").write_text(json.dumps(expected, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(expected)} project(s) in {out}")
