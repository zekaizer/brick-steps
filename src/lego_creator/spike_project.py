"""SPIKE App 3 word-blocks project files (.llsp3) from missions (ADR 0006).

The layout is the one the app saves (manifest `version` 38): a zip of manifest.json, icon.svg and scratch.sb3,
a Scratch 3 project whose one sprite holds the blocks. The app refuses a file without icon.svg.
"""

from __future__ import annotations

import hashlib
import io
import itertools
import json
import string
import zipfile

from .missions import BLOCKS, BlockUse, Mission

VERSION = 38
EMPTY_SVG = "deadc057000000000000000000000000"  # the app's own blank costume, an empty file
_ALNUM = string.ascii_letters + string.digits


def _ident(key: str, length: int) -> str:
    digest = int.from_bytes(hashlib.sha256(key.encode()).digest(), "big")
    out = []
    for _ in range(length):
        digest, k = divmod(digest, len(_ALNUM))
        out.append(_ALNUM[k])
    return "".join(out)


def _number(value: object) -> str:
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value)


def _blocks(mission: Mission) -> dict[str, dict]:
    blocks: dict[str, dict] = {}
    ids = (f"b{n:03d}" for n in itertools.count(1))

    def add(use: BlockUse, parent: str | None) -> str:
        spec = BLOCKS[use.block]
        bid = next(ids)
        block = {"opcode": spec.opcode, "next": None, "parent": parent, "inputs": {}, "fields": {},
                 "shadow": False, "topLevel": parent is None}
        if parent is None:
            block.update(x=0, y=0)
        blocks[bid] = block
        args = ["".join(use.args)] if spec.joined else list(use.args)
        for slot, value in zip(spec.slots, args):
            if isinstance(value, str):
                value = dict(slot.values).get(value, value)
            if slot.menu:
                sid = next(ids)
                blocks[sid] = {"opcode": slot.menu, "next": None, "parent": bid, "inputs": {},
                               "fields": {f"field_{slot.menu}": [value, None]}, "shadow": True, "topLevel": False}
                block["inputs"][slot.name] = [1, sid]
            elif slot.number:
                block["inputs"][slot.name] = [1, [slot.number, _number(value)]]
            else:
                block["fields"][slot.name] = [value, None]
        if spec.c_shape and use.body:
            block["inputs"]["SUBSTACK"] = [2, stack(use.body, bid)]
        return bid

    def stack(uses: tuple[BlockUse, ...], parent: str | None) -> str:
        first = prev = None
        for use in uses:
            bid = add(use, prev or parent)
            if prev:
                blocks[prev]["next"] = bid
            first = first or bid
            prev = bid
        return first

    stack(mission.blocks, None)
    return blocks


def _zip(entries: dict[str, bytes]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in entries.items():
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            z.writestr(info, data)
    return buf.getvalue()


def project_file(mission: Mission, name: str, *, key: str, saved: str, icon: bytes) -> bytes:
    """The mission as one stack in a word-blocks project called `name`.

    `key` names the mission uniquely (e.g. "tank-1/1"): ids derive from it and the blocks, so the same inputs
    give the same bytes. `saved` is the ISO time stamped as created and last saved. `icon` is the SVG the app lists it with.
    """
    blocks = _blocks(mission)
    extensions = list(dict.fromkeys(b["opcode"].split("_")[0] for b in blocks.values() if b["opcode"].startswith("flipper")))
    costume = {"assetId": EMPTY_SVG, "bitmapResolution": 1, "md5ext": f"{EMPTY_SVG}.svg", "dataFormat": "svg"}
    common = {"variables": {}, "lists": {}, "broadcasts": {}, "comments": {}, "currentCostume": 0, "sounds": []}
    stage = {"isStage": True, "name": "Stage", **common, "blocks": {}, "volume": 0, "tempo": 60,
             "costumes": [{**costume, "name": "backdrop1", "rotationCenterX": 47, "rotationCenterY": 55}],
             "videoTransparency": 50, "videoState": "on", "textToSpeechLanguage": None}
    sprite = {"isStage": False, "name": _ident(f"{key}/sprite", 20), **common, "blocks": blocks, "volume": 100,
              "costumes": [{**costume, "name": "costume1", "rotationCenterX": 240, "rotationCenterY": 180}],
              "visible": True, "x": 0, "y": 0, "size": 100, "direction": 90, "draggable": False,
              "rotationStyle": "all around"}
    project = {"targets": [stage, sprite], "monitors": [], "extensions": extensions,
               "meta": {"semver": "3.0.0", "vm": "0.2.0", "agent": "Brick Steps"}}
    body = json.dumps(project, ensure_ascii=False)
    # The id follows the blocks too: an app that keys projects on it opens changed blocks as a new project.
    manifest = {"type": "word-blocks", "autoDelete": False, "created": saved, "id": _ident(f"{key}\n{body}", 12), "lastsaved": saved,
                "size": 0, "name": name, "slotIndex": 0, "workspaceX": 120, "workspaceY": 120, "zoomLevel": 0.675,
                "showAllBlocks": False, "version": VERSION, "hardware": {_ident(f"{key}/hub", 20): {"type": "flipper"}},
                "extensions": extensions,
                "state": {"playMode": "download", "canvasDrawerTab": "monitorTab", "canvasDrawerOpen": False},
                "extraFiles": []}
    sb3 = _zip({"project.json": body.encode(), f"{EMPTY_SVG}.svg": b""})
    return _zip({"manifest.json": json.dumps(manifest, ensure_ascii=False).encode(), "icon.svg": icon, "scratch.sb3": sb3})
