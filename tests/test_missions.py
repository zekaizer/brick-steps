import yaml

from lego_creator.missions import (
    BLOCKS,
    GAMEPAD_VARIABLES,
    Block,
    Var,
    blocks_html,
    check_missions,
    mission_ports,
    parse_missions,
)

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
        assert block.category in {"events", "movement", "motors", "control", "myblocks"}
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


DRIVE = yaml.safe_load("""
- title: 게임패드로 운전하기
  blocks:
  - [when_program_starts]
  - [set_movement_motors, A, B]
  - [forever, [[gamepad, D], [start_moving_at, {var: 왼쪽위아래}, {var: 오른쪽위아래}], [start_motor_power, C, {var: 오른쪽좌우}]]]
""")


def test_extension_and_forever_block_wording_follows_the_app():
    # Read from the SPIKE App 3 in Korean (2026-11-29): 무한 반복하기 (제어), "50 50 %의 속도로 동작 시작하기"
    # (이동 추가메뉴), "A 모터 100 % 출력으로 켜기" (모터 추가메뉴).
    assert BLOCKS["forever"].template == "무한 반복하기" and BLOCKS["forever"].c_shape
    assert BLOCKS["start_moving_at"].template == "{0} {1} %의 속도로 동작 시작하기"
    assert BLOCKS["start_motor_power"].template == "{0} 모터 {1} % 출력으로 켜기"
    assert BLOCKS["gamepad"].template == "게임패드 {0}" and BLOCKS["gamepad"].category == "myblocks"
    assert all(BLOCKS[b].checked for b in ("forever", "start_moving_at", "start_motor_power", "gamepad"))


def test_parse_reads_a_variable_argument():
    missions, issues = parse_missions(DRIVE)
    assert issues == []
    forever = missions[0].blocks[2]
    assert forever.body[1].args == (Var("왼쪽위아래"), Var("오른쪽위아래"))
    assert forever.body[2].args == ("C", Var("오른쪽좌우"))


def test_the_gamepad_variables_are_korean_sticks_and_buttons():
    assert GAMEPAD_VARIABLES == ("왼쪽위아래", "왼쪽좌우", "오른쪽위아래", "오른쪽좌우",
                                 "엑스", "동그라미", "네모", "세모", "L1", "R1", "L2", "R2")


def test_check_accepts_a_gamepad_mission_on_a_board_port():
    missions, _ = parse_missions(DRIVE)
    assert mission_ports(missions[0]) == {"A", "B", "C", "D"}
    assert check_missions(missions, {"A", "B", "C", "D"}, boards={"D"}) == []


def test_check_flags_a_gamepad_on_a_port_without_the_board():
    missions, _ = parse_missions(DRIVE)
    issues = check_missions(missions, {"A", "B", "C", "D"}, boards=set())
    assert codes(issues) == [("error", "gamepad-not-board")] and "D" in issues[0].message
    # Without the ports' devices (the site build), the board is not checked.
    assert check_missions(missions, {"A", "B", "C", "D"}) == []


def test_check_flags_unknown_variables_and_variables_without_the_gamepad_block():
    missions, _ = parse_missions([{"title": "t", "blocks": [
        ["start_moving_at", {"var": "속도"}, 50],
        ["wait", {"var": "왼쪽위아래"}],
        ["start_moving_at", {"bad": 1}, 50],
    ]}])
    assert codes(check_missions(missions, {"A"})) == [
        ("error", "block-args"), ("error", "variable-unknown"), ("error", "gamepad-missing")]


def test_blocks_html_draws_variables_as_reporters_and_the_my_block_in_its_color():
    missions, _ = parse_missions(DRIVE)
    html = blocks_html(missions[0].blocks)
    assert 'class="block myblocks"' in html
    assert '게임패드 <span class="slot">D</span>' in html
    assert '<span class="slot var">왼쪽위아래</span> <span class="slot var">오른쪽위아래</span> %의 속도로' in html
    assert '<span class="slot menu">C ▾</span> 모터 <span class="slot var">오른쪽좌우</span>' in html
    assert 'class="block control c"' in html
