import io
import json
import zipfile
from itertools import pairwise

import math

import pytest

from lego_creator.missions import BLOCKS, GAMEPAD_VARIABLES, BlockUse, Mission, Var
from lego_creator.spike_project import project_file

# Every block of the table, a nested repeat, a turn and a backward move.
MISSION = Mission("앞뒤로 달리기", "", (
    BlockUse("when_program_starts"),
    BlockUse("set_movement_motors", ("A", "B")),
    BlockUse("set_movement_speed", (50,)),
    BlockUse("repeat", (2,), (
        BlockUse("move_for", ("forward", 2, "rotations")),
        BlockUse("move_for", ("backward", 1.5, "cm")),
    )),
    BlockUse("wait", (1,)),
    BlockUse("run_motor_for", ("C", "counterclockwise", 90, "degrees")),
    BlockUse("start_moving", ("clockwise",)),
    BlockUse("stop_moving"),
))
SAVED = "2026-11-29T00:00:00.000Z"
ICON = b'<svg xmlns="http://www.w3.org/2000/svg"/>'


def unpack(data):
    outer = zipfile.ZipFile(io.BytesIO(data))
    inner = zipfile.ZipFile(io.BytesIO(outer.read("scratch.sb3")))
    return outer, json.loads(outer.read("manifest.json")), inner, json.loads(inner.read("project.json"))


def chain(blocks, first):
    out = []
    while first:
        out.append(blocks[first])
        first = blocks[first]["next"]
    return out


def shadow(blocks, block, name):
    ref = block["inputs"][name]
    assert ref[0] == 1 and isinstance(ref[1], str)
    s = blocks[ref[1]]
    assert s["shadow"] and s["parent"] is not None
    return s["opcode"], s["fields"][f"field_{s['opcode']}"][0]


def test_every_block_in_the_table_knows_its_opcode():
    for block_id, block in BLOCKS.items():
        assert block.opcode, block_id
        assert len(block.slots) == (1 if block.joined else len(block.kinds)), block_id


def test_project_file_is_a_word_blocks_zip_like_the_app_saves():
    outer, manifest, inner, project = unpack(project_file(MISSION, "탱크 1호 앞뒤로 달리기", key="tank-1/1", saved=SAVED, icon=ICON))
    # The app refuses a file without icon.svg (ADR 0006).
    assert sorted(outer.namelist()) == ["icon.svg", "manifest.json", "scratch.sb3"]
    assert outer.read("icon.svg").startswith(b"<svg")
    assert manifest["type"] == "word-blocks" and manifest["version"] == 38
    assert manifest["name"] == "탱크 1호 앞뒤로 달리기"
    assert manifest["created"] == manifest["lastsaved"] == SAVED
    assert len(manifest["id"]) == 12 and manifest["id"].isalnum()
    assert [h["type"] for h in manifest["hardware"].values()] == ["flipper"]
    assert manifest["extensions"] == project["extensions"] == ["flipperevents", "flippermove", "flippermotor"]
    assert sorted(inner.namelist()) == ["deadc057000000000000000000000000.svg", "project.json"]
    stage, sprite = project["targets"]
    assert stage["isStage"] and not sprite["isStage"] and stage["blocks"] == {}
    assert project["meta"]["semver"] == "3.0.0"


def test_blocks_follow_the_mission_in_order_with_the_repeat_holding_its_body():
    *_, project = unpack(project_file(MISSION, "x", key="k", saved=SAVED, icon=ICON))
    blocks = project["targets"][1]["blocks"]
    tops = [i for i, b in blocks.items() if b["topLevel"]]
    assert len(tops) == 1 and blocks[tops[0]]["parent"] is None
    main = chain(blocks, tops[0])
    assert [b["opcode"] for b in main] == [
        "flipperevents_whenProgramStarts", "flippermove_setMovementPair", "flippermove_movementSpeed", "control_repeat",
        "control_wait", "flippermotor_motorTurnForDirection", "flippermove_startMove", "flippermove_stopMove"]
    repeat = main[3]
    assert repeat["inputs"]["SUBSTACK"][0] == 2
    body = chain(blocks, repeat["inputs"]["SUBSTACK"][1])
    assert [b["opcode"] for b in body] == ["flippermove_move", "flippermove_move"]
    ids = {id(b): i for i, b in blocks.items()}
    for stack in (main, body):
        for prev, b in pairwise(stack):
            assert b["parent"] == ids[id(prev)]
    assert body[0]["parent"] == ids[id(repeat)]
    assert all(not b["topLevel"] for b in main[1:] + body)


def test_arguments_become_the_apps_dropdowns_numbers_and_fields():
    *_, project = unpack(project_file(MISSION, "x", key="k", saved=SAVED, icon=ICON))
    blocks = project["targets"][1]["blocks"]
    by_op = {}
    for b in blocks.values():
        by_op.setdefault(b["opcode"], []).append(b)
    assert shadow(blocks, by_op["flippermove_setMovementPair"][0], "PAIR") == ("flippermove_movement-port-selector", "AB")
    assert by_op["flippermove_movementSpeed"][0]["inputs"]["SPEED"] == [1, [4, "50"]]
    repeat = by_op["control_repeat"][0]
    assert repeat["inputs"]["TIMES"] == [1, [6, "2"]]
    forward, backward = chain(blocks, repeat["inputs"]["SUBSTACK"][1])
    assert shadow(blocks, forward, "DIRECTION") == ("flippermove_custom-icon-direction", "forward")
    assert forward["inputs"]["VALUE"] == [1, [4, "2"]] and forward["fields"]["UNIT"] == ["rotations", None]
    assert shadow(blocks, backward, "DIRECTION") == ("flippermove_custom-icon-direction", "back")
    assert backward["inputs"]["VALUE"] == [1, [4, "1.5"]] and backward["fields"]["UNIT"] == ["cm", None]
    assert by_op["control_wait"][0]["inputs"]["DURATION"] == [1, [5, "1"]]
    motor = by_op["flippermotor_motorTurnForDirection"][0]
    assert shadow(blocks, motor, "PORT") == ("flippermotor_multiple-port-selector", "C")
    assert shadow(blocks, motor, "DIRECTION") == ("flippermotor_custom-icon-direction", "counterclockwise")
    assert motor["inputs"]["VALUE"] == [1, [4, "90"]] and motor["fields"]["UNIT"] == ["degrees", None]
    assert shadow(blocks, by_op["flippermove_startMove"][0], "DIRECTION") == ("flippermove_custom-icon-direction", "clockwise")
    assert by_op["flippermove_stopMove"][0]["inputs"] == {}


def test_the_same_mission_gives_the_same_bytes_and_another_key_another_id():
    a = project_file(MISSION, "x", key="tank-1/1", saved=SAVED, icon=ICON)
    assert a == project_file(MISSION, "x", key="tank-1/1", saved=SAVED, icon=ICON)
    other = project_file(MISSION, "x", key="tank-1/2", saved=SAVED, icon=ICON)
    assert unpack(a)[1]["id"] != unpack(other)[1]["id"]


def test_changed_blocks_give_a_new_id_so_an_app_that_keys_on_it_opens_the_new_project():
    other = Mission(MISSION.title, "", MISSION.blocks[:-1])
    same = unpack(project_file(MISSION, "x", key="tank-1/1", saved=SAVED, icon=ICON))[1]["id"]
    changed = unpack(project_file(other, "x", key="tank-1/1", saved=SAVED, icon=ICON))[1]["id"]
    assert same != changed


def test_blocks_can_be_hashed():
    assert len({BLOCKS["move_for"], BLOCKS["start_moving"]}) == 2


def test_edge_stacks_empty_and_nested_repeats_and_whole_floats():
    nested = Mission("t", "", (
        BlockUse("when_program_starts"),
        BlockUse("repeat", (2,), ()),
        BlockUse("repeat", (3.0,), (BlockUse("repeat", (2,), (BlockUse("wait", (0.5,)),)), BlockUse("stop_moving"))),
    ))
    *_, project = unpack(project_file(nested, "x", key="k", saved=SAVED, icon=ICON))
    blocks = project["targets"][1]["blocks"]
    ids = {id(b): i for i, b in blocks.items()}
    top = next(b for b in blocks.values() if b["topLevel"])
    empty, outer = chain(blocks, top["next"])
    assert "SUBSTACK" not in empty["inputs"] and empty["inputs"]["TIMES"] == [1, [6, "2"]]
    assert outer["inputs"]["TIMES"] == [1, [6, "3"]]
    inner, stop = chain(blocks, outer["inputs"]["SUBSTACK"][1])
    assert inner["parent"] == ids[id(outer)] and stop["parent"] == ids[id(inner)]
    (wait,) = chain(blocks, inner["inputs"]["SUBSTACK"][1])
    assert wait["parent"] == ids[id(inner)] and wait["inputs"]["DURATION"] == [1, [5, "0.5"]]
    assert project["extensions"] == ["flipperevents", "flippermove"]


def test_only_event_and_control_blocks_need_only_the_events_extension():
    m = Mission("t", "", (BlockUse("when_program_starts"), BlockUse("wait", (1,))))
    _, manifest, _, project = unpack(project_file(m, "x", key="k", saved=SAVED, icon=ICON))
    assert manifest["extensions"] == project["extensions"] == ["flipperevents"]


# A child's gamepad drive (ADR 0007): the My Block call inside a forever loop, variables as speeds.
DRIVE = Mission("게임패드로 운전하기", "", (
    BlockUse("when_program_starts"),
    BlockUse("set_movement_motors", ("A", "B")),
    BlockUse("forever", (), (
        BlockUse("gamepad", ("D",)),
        BlockUse("start_moving_at", (Var("왼쪽위아래"), Var("오른쪽위아래"))),
        BlockUse("start_motor_power", ("C", Var("오른쪽좌우"))),
    )),
))


def sprite_of(mission):
    _, manifest, _, project = unpack(project_file(mission, "x", key="tank-3/4", saved=SAVED, icon=ICON))
    return manifest, project, project["targets"][1]


def test_a_mission_without_the_gamepad_has_no_my_block_or_variables():
    *_, sprite = sprite_of(MISSION)
    assert sprite["variables"] == {}
    assert not any(b["opcode"].startswith("procedures_") for b in sprite["blocks"].values())


def test_gamepad_mission_carries_its_my_block_definition_and_korean_variables():
    manifest, project, sprite = sprite_of(DRIVE)
    blocks = sprite["blocks"]
    assert {v[0] for v in sprite["variables"].values()} == set(GAMEPAD_VARIABLES) | {"게임패드값"}
    for ext in ("flippermoremove", "flippermoremotor", "flippermoresensors"):
        assert ext in manifest["extensions"] and ext in project["extensions"]
    tops = [b for b in blocks.values() if b["topLevel"]]
    assert sorted(b["opcode"] for b in tops) == ["flipperevents_whenProgramStarts", "procedures_definition"]
    definition = next(b for b in tops if b["opcode"] == "procedures_definition")
    assert definition["x"] != 0 or definition["y"] != 0  # beside the mission's stack, not on top of it
    proto = blocks[definition["inputs"]["custom_block"][1]]
    assert proto["opcode"] == "procedures_prototype" and proto["shadow"]
    assert proto["mutation"]["proccode"] == "게임패드 %s"
    assert json.loads(proto["mutation"]["argumentnames"]) == ["포트"]
    (arg_id,) = json.loads(proto["mutation"]["argumentids"])
    main = chain(blocks, next(i for i, b in blocks.items() if b["opcode"] == "flipperevents_whenProgramStarts"))
    assert [b["opcode"] for b in main] == ["flipperevents_whenProgramStarts", "flippermove_setMovementPair", "control_forever"]
    call, move, power = chain(blocks, main[2]["inputs"]["SUBSTACK"][1])
    assert call["opcode"] == "procedures_call"
    assert call["mutation"]["proccode"] == "게임패드 %s" and json.loads(call["mutation"]["argumentids"]) == [arg_id]
    assert call["inputs"][arg_id] == [1, [10, "D"]]
    assert move["opcode"] == "flippermoremove_startDualSpeed" and power["opcode"] == "flippermoremotor_motorStartPower"


def test_variables_fill_number_inputs_by_their_ids():
    *_, sprite = sprite_of(DRIVE)
    blocks, ids = sprite["blocks"], {v[0]: k for k, v in sprite["variables"].items()}
    move = next(b for b in blocks.values() if b["opcode"] == "flippermoremove_startDualSpeed")
    assert move["inputs"]["LEFT"] == [3, [12, "왼쪽위아래", ids["왼쪽위아래"]], [4, "0"]]
    assert move["inputs"]["RIGHT"] == [3, [12, "오른쪽위아래", ids["오른쪽위아래"]], [4, "0"]]
    power = next(b for b in blocks.values() if b["opcode"] == "flippermoremotor_motorStartPower")
    assert shadow(blocks, power, "PORT") == ("flippermoremotor_multiple-port-selector", "C")
    assert power["inputs"]["POWER"] == [3, [12, "오른쪽좌우", ids["오른쪽좌우"]], [4, "0"]]


class Scratch:
    """Runs the My Block definition the way the app does, for the opcodes it uses."""

    def __init__(self, sprite, colours, port):
        self.blocks, self.colours, self.port = sprite["blocks"], colours, port
        self.vars = {k: v[1] for k, v in sprite["variables"].items()}
        self.names = {k: v[0] for k, v in sprite["variables"].items()}

    def value(self, ref):
        kind, *rest = ref
        if kind == 1 and isinstance(rest[0], list) or kind == 3 and isinstance(rest[0], list):
            lit = rest[0]
            return self.vars[lit[2]] if lit[0] == 12 else float(lit[1])
        return self.reporter(self.blocks[rest[0]])

    def reporter(self, b):
        op, inp = b["opcode"], b["inputs"]
        if op == "argument_reporter_string_number":
            assert b["fields"]["VALUE"][0] == "포트"
            return self.port
        if op == "flippermoresensors_rawColor":
            assert self.value(inp["PORT"]) == "D"
            return self.colours[int(b["fields"]["COLOR"][0])]
        two = {"operator_add": lambda a, c: a + c, "operator_subtract": lambda a, c: a - c,
               "operator_multiply": lambda a, c: a * c, "operator_divide": lambda a, c: a / c,
               "operator_mod": lambda a, c: a % c}
        if op in two:
            return two[op](self.value(inp["NUM1"]), self.value(inp["NUM2"]))
        if op == "operator_round":
            return math.floor(self.value(inp["NUM"]) + 0.5)  # JavaScript Math.round
        if op == "operator_mathop":
            return {"floor": math.floor, "abs": abs}[b["fields"]["OPERATOR"][0]](self.value(inp["NUM"]))
        if op in ("operator_lt", "operator_gt"):
            a, c = self.value(inp["OPERAND1"]), self.value(inp["OPERAND2"])
            return a < c if op == "operator_lt" else a > c
        raise AssertionError(f"unexpected reporter {op}")

    def run(self, first):
        while first:
            b = self.blocks[first]
            if b["opcode"] == "data_setvariableto":
                self.vars[b["fields"]["VARIABLE"][1]] = self.value(b["inputs"]["VALUE"])
            elif b["opcode"] == "control_if":
                if self.value(b["inputs"]["CONDITION"]) and "SUBSTACK" in b["inputs"]:
                    self.run(b["inputs"]["SUBSTACK"][1])
            else:
                raise AssertionError(f"unexpected block {b['opcode']}")
            first = b["next"]
        return {self.names[k]: v for k, v in self.vars.items()}


def run_definition(red=0, green=128 * 256 + 128, blue=128 * 256 + 128):
    *_, sprite = sprite_of(DRIVE)
    definition = next(b for b in sprite["blocks"].values() if b["opcode"] == "procedures_definition")
    return Scratch(sprite, [red, green, blue], "D").run(definition["next"])


def sticks(values):
    return [values[n] for n in ("왼쪽위아래", "왼쪽좌우", "오른쪽위아래", "오른쪽좌우")]


@pytest.mark.parametrize(("green", "blue", "want"), [
    (128 * 256 + 128, 128 * 256 + 128, [0, 0, 0, 0]),  # both sticks at rest
    (0 * 256 + 128, 128 * 256 + 128, [100, 0, 0, 0]),  # left stick fully up: y byte 0
    (255 * 256 + 128, 128 * 256 + 128, [-99, 0, 0, 0]),  # left stick fully down
    (128 * 256 + 255, 128 * 256 + 0, [0, 99, 0, -100]),  # left stick right, right stick left
    (133 * 256 + 123, 128 * 256 + 138, [0, 0, 0, 8]),  # drift inside the dead zone; 10 / 1.28 rounds to 8
    (128 * 256 + 133, 128 * 256 + 128, [0, 0, 0, 0]),  # 5 / 1.28 rounds to 4: inside the dead zone of 5
    (128 * 256 + 134, 128 * 256 + 128, [0, 5, 0, 0]),  # 6 / 1.28 rounds to 5: the first value out of it
    (128 * 256 + 136, 128 * 256 + 128, [0, 6, 0, 0]),
    (138 * 256 + 140, 64 * 256 + 128, [-8, 9, 50, 0]),
])
def test_the_my_block_turns_the_firmwares_colours_into_stick_values(green, blue, want):
    assert sticks(run_definition(green=green, blue=blue)) == want


def test_the_my_block_stops_the_sticks_when_no_gamepad_is_connected():
    # The firmware sends every raw colour as 0 until a gamepad pairs and after it drops out.
    assert sticks(run_definition(red=0, green=0, blue=0)) == [0, 0, 0, 0]
    # One stick pushed fully up and left reads 0 too, but the other stick at rest shows the pad is there.
    assert sticks(run_definition(green=0)) == [100, -100, 0, 0]
    assert sticks(run_definition(blue=0)) == [0, 0, 100, -100]


def test_the_my_block_reads_the_high_byte_with_floor_not_round():
    # The vendor's round(x / 256) reads 128 as 129 when the low byte is 128 or more.
    assert sticks(run_definition(green=127 * 256 + 255)) == [0, 99, 0, 0]
    assert sticks(run_definition(green=118 * 256 + 255)) == [8, 99, 0, 0]


@pytest.mark.parametrize(("red", "pressed"), [
    (0, set()),
    (1 | 8 | 32, {"엑스", "세모", "R1"}),
    (2 | 4 | 16, {"동그라미", "네모", "L1"}),
    (64 | 128, {"L2", "R2"}),
    (4 * 256 + 128 + 1, {"엑스", "R2"}),  # the d-pad is the high byte, not a button here
])
def test_the_my_block_sets_each_button_to_0_or_1(red, pressed):
    values = run_definition(red=red)
    buttons = ("엑스", "동그라미", "네모", "세모", "L1", "R1", "L2", "R2")
    assert {n for n in buttons if values.get(n) == 1} == pressed
    assert all(values.get(n) in (0, 1) for n in buttons)
