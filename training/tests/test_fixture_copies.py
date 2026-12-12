"""Fixtures shared with the backend must stay identical to its copies."""

from tests.support import BACKEND_RULE_CASES, RULE_CASES, folder_bytes


def test_rule_cases_match_the_backend_copy() -> None:
    assert RULE_CASES.is_dir(), "training copy of the rule cases is missing"
    assert folder_bytes(RULE_CASES) == folder_bytes(BACKEND_RULE_CASES)
