"""The identity of a finding and the accepted list in `findings.yaml` (ADR 0008)."""

import pytest

from lego_creator.findings import Finding, FindingsFileError, parse_accepted, yaml_key


def finding(*parts: str, check="overlap", kind="candidate") -> Finding:
    return Finding(check, kind, "finding", parts, "the report line")


def test_a_key_is_check_kind_and_parts_without_their_numbers():
    assert finding("3738#4", "cockpit.ldr#12/41750#3").key == "overlap/candidate 3738 cockpit.ldr/41750"
    assert finding("track.ldr#3/57518#12", check="tracks", kind="in-band").key == "tracks/in-band track.ldr/57518"
    assert finding(check="balance", kind="outside").key == "balance/outside"


def test_a_key_as_lc_check_prints_it_reads_back_from_findings_yaml():
    for f in (finding("54675c01#3:output", check="joints", kind="hinge"), finding("3738#4", "a: b #c"),
              finding("탱크 미션", check="validate", kind="block-wording-unchecked")):
        text = f"- reason: Checked.\n  findings:\n    {yaml_key(f.key)}: 2\n"
        assert parse_accepted(text) == {f.key: 2}
    assert yaml_key("overlap/candidate 3738 41750") == "overlap/candidate 3738 41750"


def test_accepted_findings_from_several_entries_are_one_list():
    text = ("# comment\n- reason: One.\n  findings:\n    overlap/candidate 1 2: 1\n"
            "- reason: Two.\n  findings:\n    axles/gear-free 3 4: 2\n    steps/big-step main.ldr: 1\n")
    assert parse_accepted(text) == {"overlap/candidate 1 2": 1, "axles/gear-free 3 4": 2, "steps/big-step main.ldr": 1}
    assert parse_accepted("") == {} and parse_accepted("[]\n") == {}


@pytest.mark.parametrize("text, named", [
    ("reason: x\nfindings: {a/b: 1}\n", "a list"),
    ("- reason: x\n  findings: {a/b: 1}\n- findings: {c/d: 1}\n", "entry 2"),
    ("- reason: ''\n  findings: {a/b: 1}\n", "entry 1"),
    ("- reason: x\n  findings: {a/b: 0}\n", "entry 1"),
    ("- reason: x\n  findings: {a/b: two}\n", "entry 1"),
    ("- reason: x\n  findings: {}\n", "entry 1"),
    ("- reason: x\n  findings: [a/b]\n", "entry 1"),
    ("- reason: x\n  findings: {a/b: 1}\n  note: y\n", "entry 1"),
    ("- reason: x\n  findings: {a/b: 1}\n- reason: y\n  findings: {a/b: 1}\n", "entry 2"),
    ("- reason: x\n  findings:\n    a/b: 1\n    a/b: 2\n", "entry 1"),
])
def test_a_malformed_findings_file_is_refused_naming_the_entry(text, named):
    with pytest.raises(FindingsFileError, match=named):
        parse_accepted(text)
