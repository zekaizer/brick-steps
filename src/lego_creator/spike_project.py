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

from .missions import BLOCKS, GAMEPAD_VARIABLES, BlockUse, Mission, Var

VERSION = 38
EMPTY_SVG = "deadc057000000000000000000000000"  # the app's own blank costume, an empty file
_ALNUM = string.ascii_letters + string.digits

# The gamepad My Block (ADR 0007). The BluePad32 LPF2 firmware poses as a colour sensor: raw red is
# d-pad * 256 + buttons, green and blue are stick y * 256 + stick x for the left and right stick, each axis a
# byte that is 128 at rest and grows downwards.
GAMEPAD_PROCCODE = "게임패드 %s"
GAMEPAD_ARG = "포트"
GAMEPAD_RAW = "게임패드값"  # holds one raw colour while the My Block unpacks it
GAMEPAD_STICKS = ((1, "왼쪽위아래", "왼쪽좌우"), (2, "오른쪽위아래", "오른쪽좌우"))  # colour, then y and x variables
GAMEPAD_BUTTONS = (("엑스", 1), ("동그라미", 2), ("네모", 4), ("세모", 8), ("L1", 16), ("R1", 32),
                   ("L2", 64), ("R2", 128))  # Bluepad32 bits
DEAD_ZONE = 5  # a stick at rest reads a few steps off 128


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


def _var_id(name: str) -> str:
    return _ident(f"variable/{name}", 20)


GAMEPAD_ARG_ID = _ident(f"gamepad/{GAMEPAD_ARG}", 20)
_CALL_MUTATION = {"tagName": "mutation", "children": [], "proccode": GAMEPAD_PROCCODE,
                  "argumentids": json.dumps([GAMEPAD_ARG_ID]), "warp": "false"}


class _Sprite:
    """The blocks of the project's one sprite, with ids in the order they are added."""

    def __init__(self) -> None:
        self.blocks: dict[str, dict] = {}
        self._ids = (f"b{n:03d}" for n in itertools.count(1))

    def new(self, opcode: str, parent: str | None, *, shadow: bool = False, top: bool = False,
            inputs: dict | None = None, fields: dict | None = None, **extra) -> str:
        bid = next(self._ids)
        self.blocks[bid] = {"opcode": opcode, "next": None, "parent": parent, "inputs": inputs or {},
                            "fields": fields or {}, "shadow": shadow, "topLevel": top, **extra}
        return bid

    def stack(self, ids: list[str], parent: str | None) -> str:
        """Joins blocks into a stack under `parent`; returns its first block."""
        for prev, bid in zip([parent, *ids], ids):
            self.blocks[bid]["parent"] = prev
            if prev is not None and prev != parent:
                self.blocks[prev]["next"] = bid
        return ids[0]

    # Reporters of the My Block's expressions: a number, ("var", name), ("arg",) for its port,
    # ("colour", k) for raw red, green or blue, ("floor" | "abs" | "round", e) or (operator opcode, e1, e2).
    def input(self, e, parent: str, shadow: int = 4) -> list:
        if isinstance(e, (int, float)):
            return [1, [shadow, _number(e)]]
        if e[0] == "var":
            return _variable_input(e[1], shadow)
        return [3, self.reporter(e, parent), [shadow, "0" if shadow == 10 else ""]]

    def reporter(self, e, parent: str) -> str:
        op = e[0]
        if op == "arg":
            return self.new("argument_reporter_string_number", parent, fields={"VALUE": [GAMEPAD_ARG, None]})
        if op == "colour":
            menu = "flippermoresensors_color-sensor-selector"
            bid = self.new("flippermoresensors_rawColor", parent, fields={"COLOR": [str(e[1]), None]})
            sel = self.new(menu, bid, shadow=True, fields={f"field_{menu}": ["A", None]})
            self.blocks[bid]["inputs"]["PORT"] = [3, self.reporter(("arg",), bid), sel]
            return bid
        if op in ("floor", "abs"):
            bid = self.new("operator_mathop", parent, fields={"OPERATOR": [op, None]})
            self.blocks[bid]["inputs"]["NUM"] = self.input(e[1], bid)
            return bid
        if op == "round":
            bid = self.new("operator_round", parent)
            self.blocks[bid]["inputs"]["NUM"] = self.input(e[1], bid)
            return bid
        bid = self.new(op, parent)
        names = ("OPERAND1", "OPERAND2") if op == "operator_lt" else ("NUM1", "NUM2")
        shadow = 10 if op == "operator_lt" else 4
        for name, arg in zip(names, e[1:]):
            self.blocks[bid]["inputs"][name] = self.input(arg, bid, shadow)
        return bid

    def set(self, name: str, e) -> str:
        bid = self.new("data_setvariableto", None, fields={"VARIABLE": [name, _var_id(name)]})
        self.blocks[bid]["inputs"]["VALUE"] = self.input(e, bid, 10)
        return bid

    def if_then(self, cond, body: list[str]) -> str:
        bid = self.new("control_if", None)
        self.blocks[bid]["inputs"] = {"CONDITION": [2, self.reporter(cond, bid)], "SUBSTACK": [2, self.stack(body, bid)]}
        return bid

    def dead_zone(self, name: str) -> str:
        """if abs(name) < DEAD_ZONE then name = 0"""
        return self.if_then(("operator_lt", ("abs", ("var", name)), DEAD_ZONE), [self.set(name, 0)])

    def gamepad_definition(self) -> None:
        """The My Block that unpacks the board's colours into GAMEPAD_VARIABLES, below the mission's stack."""
        raw = ("var", GAMEPAD_RAW)

        def scaled(byte):  # 0 to 255 around 128 as -100 to 100
            return ("round", ("operator_divide", ("operator_multiply", byte, 100), 128))

        body = [self.set(GAMEPAD_RAW, ("colour", 0))]
        body += [self.set(name, ("operator_mod", ("floor", ("operator_divide", raw, bit)), 2)) for name, bit in GAMEPAD_BUTTONS]
        for colour, y, x in GAMEPAD_STICKS:
            body.append(self.set(GAMEPAD_RAW, ("colour", colour)))
            # floor, not round: rounding reads the high byte one too high once the low byte is 128 or more.
            body += [self.set(y, scaled(("operator_subtract", 128, ("floor", ("operator_divide", raw, 256))))),
                     self.dead_zone(y),
                     self.set(x, scaled(("operator_subtract", ("operator_mod", raw, 256), 128))),
                     self.dead_zone(x)]
        # The firmware sends 0 on every colour without a gamepad, which would read as both sticks pushed fully.
        no_pad = ("operator_lt", ("operator_add", ("colour", 1), ("colour", 2)), 1)
        body.append(self.if_then(no_pad, [self.set(n, 0) for _, y, x in GAMEPAD_STICKS for n in (y, x)]))
        head = self.new("procedures_definition", None, top=True, x=0, y=900)
        proto = self.new("procedures_prototype", head, shadow=True, mutation={
            **_CALL_MUTATION, "argumentnames": json.dumps([GAMEPAD_ARG], ensure_ascii=False),
            "argumentdefaults": json.dumps([""])})
        arg = self.new("argument_reporter_string_number", proto, shadow=True, fields={"VALUE": [GAMEPAD_ARG, None]})
        self.blocks[proto]["inputs"][GAMEPAD_ARG_ID] = [1, arg]
        self.blocks[head]["inputs"]["custom_block"] = [1, proto]
        self.blocks[head]["next"] = self.stack(body, head)


def _variable_input(name: str, shadow: int) -> list:
    return [3, [12, name, _var_id(name)], [shadow, "0"]]


def _blocks(mission: Mission) -> tuple[dict[str, dict], dict[str, list]]:
    """The sprite's blocks and its variables."""
    sprite = _Sprite()
    blocks = sprite.blocks

    def add(use: BlockUse, parent: str | None) -> str:
        spec = BLOCKS[use.block]
        bid = sprite.new(spec.opcode, parent, top=parent is None)
        block = blocks[bid]
        if parent is None:
            block.update(x=0, y=0)
        if use.block == "gamepad":
            block.update(inputs={GAMEPAD_ARG_ID: [1, [10, use.args[0]]]}, mutation=_CALL_MUTATION)
            return bid
        args = ["".join(use.args)] if spec.joined else list(use.args)
        for slot, value in zip(spec.slots, args):
            if isinstance(value, str):
                value = dict(slot.values).get(value, value)
            if isinstance(value, Var):
                block["inputs"][slot.name] = _variable_input(value.name, slot.number)
            elif slot.menu:
                sid = sprite.new(slot.menu, bid, shadow=True, fields={f"field_{slot.menu}": [value, None]})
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
    if any(b["opcode"] == "procedures_call" for b in blocks.values()):
        sprite.gamepad_definition()
        return blocks, {_var_id(n): [n, 0] for n in (*GAMEPAD_VARIABLES, GAMEPAD_RAW)}
    return blocks, {}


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
    blocks, variables = _blocks(mission)
    extensions = list(dict.fromkeys(b["opcode"].split("_")[0] for b in blocks.values() if b["opcode"].startswith("flipper")))
    costume = {"assetId": EMPTY_SVG, "bitmapResolution": 1, "md5ext": f"{EMPTY_SVG}.svg", "dataFormat": "svg"}
    common = {"lists": {}, "broadcasts": {}, "comments": {}, "currentCostume": 0, "sounds": []}
    stage = {"isStage": True, "name": "Stage", "variables": {}, **common, "blocks": {}, "volume": 0, "tempo": 60,
             "costumes": [{**costume, "name": "backdrop1", "rotationCenterX": 47, "rotationCenterY": 55}],
             "videoTransparency": 50, "videoState": "on", "textToSpeechLanguage": None}
    sprite = {"isStage": False, "name": _ident(f"{key}/sprite", 20), "variables": variables, **common, "blocks": blocks,
              "volume": 100, "costumes": [{**costume, "name": "costume1", "rotationCenterX": 240, "rotationCenterY": 180}],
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
