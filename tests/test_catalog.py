import pytest

from lego_creator.catalog import (
    amend,
    built,
    check_catalog,
    check_same,
    mark_same,
    model_slug,
    new_meta,
    next_number,
    revise,
    updated,
)


def meta(series="tank", number=1, **extra):
    return {**new_meta("탱크 1호", series, number, {"45678-1": 2}, "2026-11-22"), **extra}


def codes(issues):
    return [(i.level, i.code) for i in issues]


def test_slug_is_series_and_number():
    assert model_slug("tank", 2) == "tank-2"


def test_next_number_counts_within_the_series():
    metas = {"tank-1": meta(), "tank-3": meta(number=3), "arm-1": meta("arm")}
    assert next_number(metas, "tank") == 4
    assert next_number(metas, "arm") == 2
    assert next_number(metas, "crane") == 1


def test_new_meta_starts_a_draft_at_revision_one():
    m = new_meta("탱크 2호", "tank", 2, {"45678-1": 1}, "2026-11-22", based_on="tank-1")
    assert m["name"] == "탱크 2호" and m["series"] == "tank" and m["number"] == 2
    assert m["status"] == "draft" and m["version"] == 1 and m["created"] == "2026-11-22"
    assert m["revisions"] == [{"version": 1, "date": "2026-11-22", "note": "First draft"}]
    assert m["based_on"] == "tank-1"
    assert "based_on" not in new_meta("탱크 1호", "tank", 1, {}, "2026-11-22")


def test_revise_bumps_the_version_and_keeps_history():
    first = meta()
    second = revise(first, "Brace the side frames", "2026-12-01")
    assert second["version"] == 2 and second["created"] == "2026-11-22"
    assert second["revisions"][-1] == {"version": 2, "date": "2026-12-01", "note": "Brace the side frames"}
    assert len(second["revisions"]) == 2 and first["version"] == 1
    assert updated(second) == "2026-12-01" and updated(first) == "2026-11-22"


def test_amend_replaces_the_note_and_date_of_the_latest_revision():
    second = revise(meta(), "Brace the side frames", "2026-12-01")
    a = amend(second, "Brace the side frames with L-beams", "2026-12-03")
    assert a["version"] == 2
    assert a["revisions"] == [{"version": 1, "date": "2026-11-22", "note": "First draft"},
                              {"version": 2, "date": "2026-12-03", "note": "Brace the side frames with L-beams"}]
    assert second["revisions"][-1] == {"version": 2, "date": "2026-12-01", "note": "Brace the side frames"}


def test_amend_refuses_a_model_without_a_revision():
    with pytest.raises(ValueError):
        amend(meta(revisions=[]), "Brace the side frames", "2026-12-01")


def test_amend_refuses_a_version_that_was_really_built_but_not_the_one_after_it():
    first = built(meta(), "Tracks stay on", "2026-12-01")
    with pytest.raises(ValueError):
        amend(first, "First draft, braced", "2026-12-02")
    second = amend(revise(first, "Brace", "2026-12-02"), "Brace the side frames", "2026-12-03")
    assert second["revisions"][-1]["note"] == "Brace the side frames" and len(second["builds"]) == 1


def test_catalog_accepts_a_consistent_model():
    assert check_catalog("tank-1", {"tank-1": meta()}) == []


def test_catalog_flags_slug_that_does_not_match_series_and_number():
    assert codes(check_catalog("tank", {"tank": meta()})) == [("error", "slug-mismatch")]


def test_catalog_flags_missing_and_cyclic_base():
    metas = {"tank-1": meta(based_on="tank-9")}
    assert codes(check_catalog("tank-1", metas)) == [("error", "based-on-missing")]
    metas = {"tank-1": meta(based_on="tank-2"), "tank-2": meta(number=2, based_on="tank-1")}
    assert codes(check_catalog("tank-1", metas)) == [("error", "based-on-cycle")]


def test_catalog_flags_version_that_disagrees_with_the_revision_list():
    assert codes(check_catalog("tank-1", {"tank-1": meta(version=3)})) == [("error", "revision-mismatch")]


def test_built_records_a_real_build_of_the_current_or_a_named_version():
    second = revise(meta(), "Brace the side frames", "2026-12-01")
    b = built(second, "Tracks stay on", "2026-12-06")
    assert b["builds"] == [{"version": 2, "date": "2026-12-06", "note": "Tracks stay on"}]
    assert built(b, "A half bush came off", "2026-12-07", version=1)["builds"][-1] == {
        "version": 1, "date": "2026-12-07", "note": "A half bush came off"}
    assert "builds" not in second and b["version"] == 2 and len(b["builds"]) == 1


def test_catalog_flags_a_build_of_a_version_that_has_no_revision():
    m = meta(builds=[{"version": 1, "date": "2026-12-06", "note": "ok"},
                     {"version": 2, "date": "2026-12-06", "note": "?"}])
    assert codes(check_catalog("tank-1", {"tank-1": m})) == [("error", "build-version-unknown")]


BRICK = "1 4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat"


def mpd(arm=BRICK, same="", foot=BRICK):
    """A main model with two submodels; `same` is a `0 !LC SAME` line in the arm."""
    return ("0 FILE main.ldr\n0 Tank\n1 16 0 0 0 1 0 0 0 1 0 0 0 1 arm.ldr\n0 NOFILE\n"
            f"0 FILE arm.ldr\n0 Arm\n{same}{arm}\n0 STEP\n0 NOFILE\n0 FILE foot.ldr\n0 Foot\n{foot}\n0 NOFILE\n")


def test_a_submodel_declared_the_same_as_another_models_is_compared_line_by_line():
    others = {"tank-1": mpd()}.get
    same = "0 !LC SAME tank-1\n"
    assert check_same(mpd(same=same), others) == []
    assert check_same(mpd(same=same, foot="1 4 0 -8 0 1 0 0 0 1 0 0 0 1 3001.dat"), others) == []  # not declared
    assert check_same(mpd(same=same, arm="1  4 0 0 0 1 0 0 0 1 0 0 0 1 3001.dat\n"), others) == []  # spacing
    moved = check_same(mpd(same=same, arm="1 4 0 -8 0 1 0 0 0 1 0 0 0 1 3001.dat"), others)
    assert codes(moved) == [("warning", "same-differs")] and moved[0].message.startswith("arm.ldr: ")
    assert codes(check_same(mpd(same=same, arm=BRICK + "\n0 STEP\n" + BRICK), others)) == [("warning", "same-differs")]


def test_a_copy_of_a_copy_is_compared_without_either_ones_same_line():
    others = {"tank-2": mpd(same="0 !LC SAME tank-1\n")}.get
    assert check_same(mpd(same="0 !LC SAME tank-2\n"), others) == []


def test_same_needs_a_model_that_has_a_submodel_of_that_name():
    assert codes(check_same(mpd(same="0 !LC SAME tank-9\n"), {}.get)) == [("error", "same-missing")]
    no_arm = {"tank-1": "0 FILE main.ldr\n0 Tank\n0 NOFILE\n"}.get
    assert codes(check_same(mpd(same="0 !LC SAME tank-1\n"), no_arm)) == [("error", "same-missing")]
    assert codes(check_same(mpd(same="0 !LC SAME\n"), {}.get)) == [("error", "same-malformed")]
    assert codes(check_same(mpd(same="0 !LC SAME tank-1 tank-2\n"), {}.get)) == [("error", "same-malformed")]


def test_mark_same_declares_every_submodel_but_the_main_one_after_its_title():
    marked = mark_same(mpd(same="0 !LC SAME tank-1\n"), "tank-2")
    assert marked.splitlines()[:3] == ["0 FILE main.ldr", "0 Tank", "1 16 0 0 0 1 0 0 0 1 0 0 0 1 arm.ldr"]
    assert [line for line in marked.splitlines() if "SAME" in line] == ["0 !LC SAME tank-2"] * 2
    assert "0 FILE arm.ldr\n0 Arm\n0 !LC SAME tank-2\n" in marked and "0 FILE foot.ldr\n0 Foot\n0 !LC SAME tank-2\n" in marked
    assert check_same(marked, {"tank-2": mpd(same="0 !LC SAME tank-1\n")}.get) == []
