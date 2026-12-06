"""Findings of `lc check` and the ones a model's `findings.yaml` accepts (ADR 0008).

A finding is identified by its key, `<check>/<kind> <part> <part>`, with the `#<n>` of every part label left out
so the key survives edits elsewhere in the model. `findings.yaml` lists keys with how many findings of each a
written reason covers.
"""

from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Literal

import yaml

Severity = Literal["error", "finding", "note"]  # error: a validate error; note: never fails a run
Status = Literal["error", "not accepted", "accepted", "note"]


class FindingsFileError(ValueError):
    pass


@dataclass(frozen=True)
class Finding:
    check: str
    kind: str
    severity: Severity
    parts: tuple[str, ...]  # labels as the reports print them, e.g. "track.ldr#3/57518#12"
    text: str  # the report line it came from

    @property
    def key(self) -> str:
        return " ".join([f"{self.check}/{self.kind}", *map(unnumbered, self.parts)])


def unnumbered(label: str) -> str:
    """`label` without the `#<n>` of each level: "track.ldr#3/57518#12" -> "track.ldr/57518"."""
    return re.sub(r"#\d+", "", label)


def yaml_key(key: str) -> str:
    """`key` as findings.yaml takes it: plain, or quoted where YAML needs it."""
    return yaml.safe_dump(key, allow_unicode=True, width=math.inf).removesuffix("\n...\n").removesuffix("\n")


class _Map(list):
    """A YAML mapping as its (key, value) pairs, so a key written twice is seen."""


class _Loader(yaml.SafeLoader):
    pass


_Loader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
                        lambda loader, node: _Map((loader.construct_object(k, deep=True),
                                                   loader.construct_object(v, deep=True)) for k, v in node.value))


def parse_accepted(text: str) -> dict[str, int]:
    """The accepted keys of a findings.yaml and how many findings each covers. Raises FindingsFileError naming
    the entry for anything but a list of entries, each a non-empty `reason` and `findings` mapping keys to a
    count of at least 1, with every key in one entry only."""
    data = yaml.load(text, Loader=_Loader)
    if data is None:
        return {}
    if not isinstance(data, list) or isinstance(data, _Map):
        raise FindingsFileError("not a list of entries, each with a reason and findings")
    accepted: dict[str, int] = {}
    where: dict[str, int] = {}
    for n, entry in enumerate(data, 1):
        try:
            for key, count in _entry(entry):
                if key in where:
                    raise FindingsFileError(f"{key} is also in entry {where[key]}" if where[key] != n
                                            else f"{key} is listed twice")
                accepted[key], where[key] = count, n
        except FindingsFileError as e:
            raise FindingsFileError(f"entry {n}: {e}") from None
    return accepted


def _entry(entry: object) -> list[tuple[str, int]]:
    if not isinstance(entry, _Map):
        raise FindingsFileError("is not a mapping with reason and findings")
    fields = dict(entry)
    if len(fields) < len(entry) or set(fields) - {"reason", "findings"}:
        raise FindingsFileError(f"has fields {', '.join(str(k) for k, _ in entry)}; "
                                "it takes reason and findings, once each")
    reason, counts = fields.get("reason"), fields.get("findings")
    if not isinstance(reason, str) or not reason.strip():
        raise FindingsFileError("has no reason")
    if not isinstance(counts, _Map) or not counts:
        raise FindingsFileError("has no findings: a mapping of key to count")
    for key, count in counts:
        if not isinstance(key, str):
            raise FindingsFileError(f"key {key!r} is not text")
        if isinstance(count, bool) or not isinstance(count, int) or count < 1:
            raise FindingsFileError(f"{key} has count {count!r}; a count is a whole number of at least 1")
    return counts


@dataclass(frozen=True)
class Verdict:
    statuses: list[tuple[Status, Finding]]  # in the order the checks reported them
    stale: list[tuple[str, int, int]]  # key, accepted, found

    @property
    def failed(self) -> bool:
        return any(status in ("error", "not accepted") for status, _ in self.statuses)

    def count(self, status: Status) -> int:
        return sum(s == status for s, _ in self.statuses)


_UNACCEPTED: dict[Severity, Status] = {"error": "error", "finding": "not accepted", "note": "note"}


def judge(findings: Iterable[Finding], accepted: Mapping[str, int], checks: Iterable[str]) -> Verdict:
    """Each finding's status against `accepted`, and the accepted keys of `checks` (the checks that ran) found
    fewer times than accepted. The first `accepted[key]` findings of a key are accepted; errors never are."""
    left = dict(accepted)
    statuses: list[tuple[Status, Finding]] = []
    for f in findings:
        if f.severity == "finding" and left.get(f.key, 0) > 0:
            left[f.key] -= 1
            statuses.append(("accepted", f))
        else:
            statuses.append((_UNACCEPTED[f.severity], f))
    ran = set(checks)
    found = Counter(f.key for s, f in statuses if s == "accepted")
    stale = [(key, n, found[key]) for key, n in accepted.items()
             if key.partition("/")[0] in ran and found[key] < n]
    return Verdict(statuses, stale)


def describe(status: Status, f: Finding) -> str:
    return f"{status:<12}  {yaml_key(f.key)}\n{'':<14}{f.text}"
