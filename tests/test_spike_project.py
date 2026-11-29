import io
import json
import zipfile
from itertools import pairwise

from lego_creator.missions import BLOCKS, BlockUse, Mission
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
