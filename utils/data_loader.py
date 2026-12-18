"""
Purpose: load test cases from data/*.yaml and turn them into pytest parameters.

The test function never lists its cases itself; it asks this module for them.
Adding a YAML entry therefore adds a test run. Each entry is checked before any
browser starts, so a typo in the data file fails fast with a clear message.
"""
from __future__ import annotations

from dataclasses import dataclass, field, fields
from typing import Any

import pytest
import yaml

from config.settings import ROOT_DIR

DATA_DIR = ROOT_DIR / "data"
DATA_FILE = "search_cases.yaml"


@dataclass(frozen=True)
class SearchCase:
    """One entry of data/search_cases.yaml, with defaults filled in."""
    id: str                       # unique case name, used as the pytest test id
    query: str                    # text typed into the search box (a category name)
    scrolls: int = 2              # number of scroll-down steps on the category page
    enabled: bool = True          # False = keep the case in the file but skip it
    tags: list[str] = field(default_factory=list)  # extra pytest markers

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> SearchCase:
        """Build a case from one YAML entry, rejecting unknown fields and bad values."""
        unknown = set(raw) - {f.name for f in fields(cls)}
        if unknown:
            raise ValueError(f"Case {raw.get('id', '?')}: unknown field(s) {sorted(unknown)}")
        case = cls(**raw)
        if not case.id or not case.query:
            raise ValueError(f"Case {raw}: 'id' and 'query' are required")
        if case.scrolls < 0:
            raise ValueError(f"Case {case.id}: scrolls cannot be negative")
        return case


def load_search_cases(file_name: str = DATA_FILE) -> list[SearchCase]:
    """Load and validate every case in the file (disabled ones included)."""
    path = DATA_DIR / file_name
    with path.open(encoding="utf-8") as fh:
        cases = [SearchCase.from_dict(raw) for raw in (yaml.safe_load(fh) or [])]
    ids = [c.id for c in cases]
    duplicates = sorted({i for i in ids if ids.count(i) > 1})
    if duplicates:
        raise ValueError(f"{path.name}: duplicate case id(s) {duplicates}")
    return cases


def as_pytest_params(cases: list[SearchCase]) -> list:
    """Wrap each case in pytest.param so it gets a readable id and its own markers.
    Disabled cases are kept but marked as skipped, so they still show in the report."""
    params = []
    for case in cases:
        marks = [getattr(pytest.mark, tag) for tag in case.tags]
        if not case.enabled:
            marks.append(pytest.mark.skip(
                reason=f"Not run on purpose: 'enabled: false' in data/{DATA_FILE} (example case)"))
        params.append(pytest.param(case, id=case.id, marks=marks))
    return params
