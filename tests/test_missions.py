import yaml

from lego_creator.missions import BLOCKS, Block, blocks_html, check_missions, mission_ports, parse_missions

SQUARE = yaml.safe_load("""
- title: 앞뒤로 달리기
  goal: 앞으로 갔다가 돌아와요.
  blocks:
  - [when_program_starts]
  - [set_movement_motors, A, B]
  - [repeat, 2, [[move_for, forward, 2, rotations], [move_for, backward, 2, rotations]]]
  try: 2를 3으로 바꾸면 어떻게 될까요?
""")


def codes(issues):
    return [(i.level, i.code) for i in issues]


def errors(issues):
    return [i for i in issues if i.level == "error"]


def test_every_block_has_a_category_and_korean_wording():
    for block in BLOCKS.values():
        assert block.category in {"events", "movement", "motors", "control"}
        assert any("가" <= ch <= "힣" for ch in block.template)


def test_parse_reads_missions_with_nested_blocks():
    missions, issues = parse_missions(SQUARE)
    assert issues == []
    (m,) = missions
    assert m.title == "앞뒤로 달리기" and m.try_.startswith("2를 3으로")
    assert [b.block for b in m.blocks] == ["when_program_starts", "set_movement_motors", "repeat"]
    assert m.blocks[2].args == (2,) and [b.block for b in m.blocks[2].body] == ["move_for", "move_for"]


def test_parse_reports_a_mission_without_title_or_blocks():
    _, issues = parse_missions([{"goal": "x"}])
    assert codes(issues) == [("error", "mission-malformed")]
    _, issues = parse_missions({"title": "not a list"})
    assert codes(issues) == [("error", "mission-malformed")]


def test_check_accepts_a_valid_mission():
    missions, _ = parse_missions(SQUARE)
    assert errors(check_missions(missions, {"A", "B"})) == []


def test_check_flags_unknown_blocks_and_bad_arguments():
    missions, _ = parse_missions([{"title": "t", "goal": "g", "blocks": [
        ["fly_away"],
        ["move_for", "forward", 2],
        ["move_for", "sideways", 2, "rotations"],
        ["move_for", "forward", "two", "rotations"],
        ["repeat", 2, [["stop_moving"]]],
    ]}])
    assert codes(errors(check_missions(missions, {"A", "B"}))) == [
        ("error", "block-unknown"), ("error", "block-args"), ("error", "block-args"), ("error", "block-args"),
    ]


def test_check_flags_ports_the_model_does_not_declare():
    missions, _ = parse_missions(SQUARE)
    assert mission_ports(missions[0]) == {"A", "B"}
    issues = errors(check_missions(missions, {"A"}))
    assert codes(issues) == [("error", "mission-port-undeclared")] and "B" in issues[0].message


def test_blocks_html_draws_each_block_in_its_category_with_its_wording():
    missions, _ = parse_missions(SQUARE)
    html = blocks_html(missions[0].blocks)
    assert html.count('class="block ') == 5
    assert 'class="block events"' in html and 'class="block control c"' in html
    assert BLOCKS["when_program_starts"].template in html
    assert ">A+B▾<" in html.replace(" ", "")
    assert html.index("repeat-body") < html.rindex("move")


def test_check_warns_about_blocks_whose_wording_is_not_checked_against_the_app(monkeypatch):
    # Every block in the table is checked now; a block added later starts unchecked.
    monkeypatch.setitem(BLOCKS, "new_block", Block("control", "새 블록 {0}", ("number",), opcode="control_new"))
    unchecked = "new_block"
    checked = next(k for k, b in BLOCKS.items() if b.checked and not b.kinds)
    missions, _ = parse_missions([{"title": "t", "goal": "g", "blocks": [[checked]]}])
    assert check_missions(missions, set()) == []
    missions, _ = parse_missions([{"title": "t", "goal": "g", "blocks": [[unchecked, 1]]}])
    issues = check_missions(missions, {"A"})
    assert [(i.level, i.code) for i in issues] == [("warning", "block-wording-unchecked")]
    assert unchecked in issues[0].message


def test_blocks_html_draws_numbers_as_inputs_and_choices_as_menus():
    missions, _ = parse_missions(SQUARE)
    html = blocks_html(missions[0].blocks)
    assert '<span class="slot">2</span>' in html
    assert '<span class="slot menu">A+B ▾</span>' in html
    assert '<span class="slot menu">↑ ▾</span>' in html and '<span class="slot menu">회전 ▾</span>' in html


def test_motor_block_wording_and_units_follow_the_app():
    # Read from the SPIKE App 3 in Korean (2026-11-29): "A 모터 ↻ 방향으로 1 회전 만큼 작동하기"; units 회전, 도, 초.
    spec = BLOCKS["run_motor_for"]
    assert spec.template == "{0} 모터 {1} 방향으로 {2} {3} 만큼 작동하기" and spec.checked
    assert BLOCKS["wait"].checked and BLOCKS["repeat"].checked
    missions, _ = parse_missions([{"title": "t", "blocks": [["run_motor_for", "A", "clockwise", 10, "cm"]]}])
    assert codes(errors(check_missions(missions, {"A"}))) == [("error", "block-args")]
