from pathlib import Path

import yaml

from lego_creator.cli import main

FIXTURE_LIB = Path(__file__).parent / "fixtures" / "ldraw"


def setup_root(tmp_path: Path) -> Path:
    inv = tmp_path / "inventory"
    inv.mkdir()
    (inv / "45678-1.csv").write_text("part_num,color_id,quantity,name\n3001,4,1,Brick\n54675,322,1,Motor\n")
    (inv / "id-map.csv").write_text("ldraw_id,kit_part,qty,color,note\n54675c01,54675,1,,\n")
    return tmp_path


def run(root: Path, *args: str) -> int:
    return main(["--root", str(root), "--ldraw", str(FIXTURE_LIB), *args])


def test_new_scaffolds_model_directory(tmp_path):
    root = setup_root(tmp_path)
    assert run(root, "new", "line-follower") == 0
    d = root / "models" / "line-follower-1"
    meta = yaml.safe_load((d / "model.yaml").read_text())
    assert meta["kits"] == {"45678-1": 1}
    assert meta["status"] == "draft"
    assert (d / "model.mpd").read_text().startswith("0 FILE main.ldr\n")
    assert [line[3:] for line in (d / "spec.md").read_text().splitlines() if line.startswith("## ")] == [
        "Purpose", "What makes it recognisable", "Mechanism", "Load paths", "Ports", "Open questions", "Build results"]
    assert (d / "missions.yaml").exists() and not (d / "program").exists()


def test_new_writes_a_korean_name_readably(tmp_path):
    root = setup_root(tmp_path)
    assert run(root, "new", "tank", "--name", "탱크") == 0
    assert "name: 탱크 1호" in (root / "models" / "tank-1" / "model.yaml").read_text(encoding="utf-8")


def test_new_numbers_models_within_a_series(tmp_path):
    root = setup_root(tmp_path)
    assert run(root, "new", "x") == 0
    assert run(root, "new", "x") == 0
    assert run(root, "new", "bad name") != 0
    assert sorted(p.name for p in (root / "models").iterdir()) == ["x-1", "x-2"]
    meta = yaml.safe_load((root / "models" / "x-2" / "model.yaml").read_text())
    assert (meta["series"], meta["number"], meta["version"]) == ("x", 2, 1)


def test_new_from_copies_the_base_model_and_records_it(tmp_path):
    root = setup_root(tmp_path)
    run(root, "new", "tank", "--name", "탱크")
    base = root / "models" / "tank-1"
    (base / "model.mpd").write_text("0 FILE main.ldr\n0 탱크\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    (base / "missions.yaml").write_text("# base missions\n[]\n")
    (base / "findings.yaml").write_text("# base findings\n[]\n")
    assert run(root, "new", "tank", "--from", "tank-1") == 0
    d = root / "models" / "tank-2"
    assert (d / "findings.yaml").is_file() and (d / "findings.yaml").read_text() == "# base findings\n[]\n"
    meta = yaml.safe_load((d / "model.yaml").read_text(encoding="utf-8"))
    assert meta["name"] == "탱크 2호" and meta["based_on"] == "tank-1"
    assert "3001.dat" in (d / "model.mpd").read_text() and (d / "missions.yaml").read_text() == "# base missions\n[]\n"
    assert run(root, "new", "tank", "--from", "nope-1") != 0


def test_new_from_declares_the_copied_submodels_the_same_and_validate_warns_when_one_changes(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "tank")
    brick = "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n"
    base = root / "models" / "tank-1" / "model.mpd"
    base.write_text(f"0 FILE main.ldr\n0 Tank\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 arm.ldr\n0 NOFILE\n0 FILE arm.ldr\n0 Arm\n{brick}0 NOFILE\n")
    run(root, "new", "tank", "--from", "tank-1")
    assert "0 FILE arm.ldr\n0 Arm\n0 !LC SAME tank-1\n" in (root / "models" / "tank-2" / "model.mpd").read_text()
    capsys.readouterr()
    assert run(root, "validate", "tank-2") == 0
    assert "same-differs" not in capsys.readouterr().out
    base.write_text(base.read_text().replace(brick, brick.replace(" 0 0 0 1", " 0 -8 0 1", 1)))
    assert run(root, "validate", "tank-2") == 0
    assert "warning same-differs" in capsys.readouterr().out


def test_revise_records_a_new_revision(tmp_path):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    assert run(root, "revise", "x-1", "-m", "Brace the frame") == 0
    meta = yaml.safe_load((root / "models" / "x-1" / "model.yaml").read_text())
    assert meta["version"] == 2 and meta["revisions"][-1]["note"] == "Brace the frame"


def test_revise_amend_replaces_the_latest_note_until_that_version_is_built(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    run(root, "revise", "x-1", "-m", "Brace the frame")
    model = root / "models" / "x-1" / "model.yaml"
    assert run(root, "revise", "x-1", "--amend", "-m", "Brace both frames") == 0
    assert [r["note"] for r in yaml.safe_load(model.read_text())["revisions"]] == ["First draft", "Brace both frames"]
    run(root, "built", "x-1", "-m", "The frame holds")
    before = model.read_text()
    capsys.readouterr()
    assert run(root, "revise", "x-1", "--amend", "-m", "Brace one frame") == 2
    assert "x-1" in capsys.readouterr().err and model.read_text() == before


def test_built_records_a_real_build_and_list_shows_the_latest_version_built(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    run(root, "revise", "x-1", "-m", "Brace the frame")
    run(root, "new", "y")
    assert run(root, "built", "x-1", "--version", "1", "-m", "The frame bends") == 0
    assert run(root, "built", "x-1", "-m", "The frame holds") == 0
    meta = yaml.safe_load((root / "models" / "x-1" / "model.yaml").read_text())
    assert [(b["version"], b["note"]) for b in meta["builds"]] == [(1, "The frame bends"), (2, "The frame holds")]
    assert run(root, "built", "x-1", "--version", "3", "-m", "no such version") != 0
    assert run(root, "built", "nope-1", "-m", "no such model") != 0
    assert len(yaml.safe_load((root / "models" / "x-1" / "model.yaml").read_text())["builds"]) == 2
    capsys.readouterr()
    run(root, "list")
    out = capsys.readouterr().out.splitlines()
    at = out[0].index("BUILT")
    assert {line.split()[0]: line[at:].split()[0] for line in out[1:]} == {"x-1": "2", "y-1": "-"}


def test_list_shows_models_and_filters(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "tank", "--name", "탱크")
    run(root, "new", "tank", "--from", "tank-1")
    run(root, "new", "arm")
    capsys.readouterr()
    assert run(root, "list") == 0
    out = capsys.readouterr().out
    assert "tank-1" in out and "tank-2" in out and "arm-1" in out and "탱크 2호" in out and "draft" in out
    assert run(root, "list", "--series", "tank") == 0
    out = capsys.readouterr().out
    assert "tank-2" in out and "tank-1" in out and "arm-1" not in out
    assert run(root, "list", "--status", "ready") == 0
    assert "tank-1" not in capsys.readouterr().out


def test_validate_checks_missions_against_declared_ports(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    d = root / "models" / "x-1"
    (d / "model.mpd").write_text("0 FILE main.ldr\n0 !LC PORT A 54675c01 drive\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 54675c01.dat\n")
    (d / "missions.yaml").write_text("- title: t\n  goal: g\n  blocks:\n  - [run_motor_for, B, clockwise, 1, rotations]\n")
    capsys.readouterr()
    assert run(root, "validate", "x-1") == 1
    assert "mission-port-undeclared" in capsys.readouterr().out
    (d / "missions.yaml").write_text("- title: t\n  goal: g\n  blocks:\n  - [run_motor_for, A, clockwise, 1, rotations]\n")
    assert run(root, "validate", "x-1") == 0


def test_validate_checks_that_the_gamepad_reads_a_board_port(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    d = root / "models" / "x-1"
    (d / "model.mpd").write_text("0 FILE main.ldr\n0 !LC PORT A 54675c01 drive\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 54675c01.dat\n")
    (d / "missions.yaml").write_text("- title: t\n  goal: g\n  blocks:\n  - [gamepad, A]\n")
    capsys.readouterr()
    assert run(root, "validate", "x-1") == 1
    assert "gamepad-not-board" in capsys.readouterr().out


def test_validate_scaffold_passes(tmp_path):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    assert run(root, "validate", "x-1") == 0


def test_validate_fails_on_inventory_shortage(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n" * 2)
    assert run(root, "validate", "x-1") == 1
    assert "inventory-shortage" in capsys.readouterr().out


def test_bom_lists_parts_with_titles(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    capsys.readouterr()
    assert run(root, "bom", "x-1") == 0
    out = capsys.readouterr().out
    assert "3001" in out and "Brick  2 x  4" in out


def test_bom_left_lists_what_the_kits_still_have(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    capsys.readouterr()
    assert run(root, "bom", "x-1", "--left") == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0] == "kit_part,color,have,used,left"
    assert "3001,4,1,1,0" in lines and "54675,322,1,0,1" in lines


def test_new_defaults_kits_to_owned_collection(tmp_path):
    root = setup_root(tmp_path)
    (root / ".local").mkdir()
    (root / ".local" / "owned.yaml").write_text("kits:\n  45678-1: 2\n  45681-1: 1\n")
    run(root, "new", "x")
    meta = yaml.safe_load((root / "models" / "x-1" / "model.yaml").read_text())
    assert meta["kits"] == {"45678-1": 2, "45681-1": 1}


def test_new_repeated_kit_flag_counts_sets(tmp_path):
    root = setup_root(tmp_path)
    run(root, "new", "x", "--kit", "45678-1", "--kit", "45678-1")
    meta = yaml.safe_load((root / "models" / "x-1" / "model.yaml").read_text())
    assert meta["kits"] == {"45678-1": 2}


def test_validate_multiplies_inventory_by_set_quantity(tmp_path):
    root = setup_root(tmp_path)
    run(root, "new", "x", "--kit", "45678-1", "--kit", "45678-1")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n" * 2)
    assert run(root, "validate", "x-1") == 0


def test_validate_treats_blank_kit_quantity_as_unknown(tmp_path, capsys):
    root = setup_root(tmp_path)
    (root / "inventory" / "tank.csv").write_text("part_num,color_id,quantity,name\n3020,0,,Plate\n")
    run(root, "new", "x", "--kit", "45678-1", "--kit", "tank")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 0 0 0 0 1 0 0 0 1 0 0 0 1 3020.dat\n")
    assert run(root, "validate", "x-1") == 0
    assert "quantity-unknown" in capsys.readouterr().out


def test_release_check_prints_notes_or_fails(tmp_path, capsys):
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "0.0.2"\n')
    (tmp_path / "CHANGELOG.md").write_text("# Changelog\n\n## [Unreleased]\n\n## [0.0.2] - 2026-12-01\n\n### Fixed\n- A bug\n")
    assert main(["--root", str(tmp_path), "release-check", "v0.0.2"]) == 0
    assert capsys.readouterr().out.strip() == "### Fixed\n- A bug"
    assert main(["--root", str(tmp_path), "release-check", "v0.0.3"]) == 1


def test_site_render_cache_keeps_only_what_the_build_used(tmp_path, monkeypatch, capsys):
    import shutil

    import lego_creator.cli as cli

    root = setup_root(tmp_path)
    shutil.copytree(Path(__file__).resolve().parents[1] / "design", root / "design")
    cache = tmp_path / "renders"
    for entry in ("kept", "stale"):
        (cache / entry).mkdir(parents=True)

    def fake_build_site(root, out, env, *, pdf):
        assert env.render_cache.root == cache
        env.render_cache.used.add("kept")
        env.render_cache.reused, env.render_cache.rendered = 2, 1
        return [], []

    monkeypatch.setattr(cli, "build_site", fake_build_site)
    assert run(root, "site", "--out", str(tmp_path / "site"), "--no-pdf", "--render-cache", str(cache)) == 0
    assert sorted(p.name for p in cache.iterdir()) == ["kept"]
    assert "render cache: 2 reused, 1 rendered, 1 removed" in capsys.readouterr().out


def test_insertions_lists_how_each_part_comes_in_and_counts_them(tmp_path, capsys):
    root = setup_root(tmp_path)
    run(root, "new", "x")
    mpd = root / "models" / "x-1" / "model.mpd"
    mpd.write_text(mpd.read_text() + "1 4 0 24 0 1 0 0 0 1 0 0 0 1 3001.dat\n0 STEP\n"
                   "0 !LC INSERT FROM -Z\n1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n")
    capsys.readouterr()
    assert run(root, "insertions", "x-1") == 0
    assert [line.split() for line in capsys.readouterr().out.splitlines()] == [
        "main.ldr step 1 line 6 3001 from -Y free wave 0 travel 40".split(),
        "main.ldr step 2 line 9 3001 from -Z override wave 0 travel 40".split(),
        "2 reference(s): 1 from above, 1 from the side, 0 blocked, 1 set by 0 !LC INSERT".split(),
    ]
