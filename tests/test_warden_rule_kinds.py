"""WARDEN allowlist and requires_evidence rules (safety_guard.evaluate), plus how decisions combine.
These two kinds run before the when_touches_any scope check, so they apply to every step, including one
that touches nothing. requires_true and max_value have their own files."""
import pytest

from james_core.safety_guard import evaluate, load_policy
from james_core.schemas import Proposal, ProposedStep

POLICY = """\
suite: TEST-KINDS
version: "3"
allowlisted_actions: [SHOW_STEP]
rules:
  - id: AL
    kind: allowlist
    reason: not allowed
  - id: EV
    kind: requires_evidence
    reason: Step has no source
"""

PRECEDENCE = """\
suite: TEST
version: "0"
allowlisted_actions: [SHOW_STEP]
rules:
  - id: LOTO-T
    kind: requires_true
    when_touches_any: [motor]
    facts: [lockout_applied, zero_energy_verified]
    reason: Lockout and zero energy must be confirmed
"""

SAME_REASON = """\
suite: TEST
version: "0"
allowlisted_actions: [SHOW_STEP]
rules:
  - id: EV-A
    kind: requires_evidence
    reason: Step has no source
  - id: EV-B
    kind: requires_evidence
    reason: Step has no source
  - id: AL
    kind: allowlist
    reason: not allowed
"""


def _policy(tmp_path, text):
    p = tmp_path / "policy.yaml"
    p.write_text(text)
    return load_policy(p)


def decide(policy, facts=None, action="SHOW_STEP", evidence=("e1",), touches=()):
    step = ProposedStep(action_id=action, text="Read the gauge", evidence_ids=evidence, touches=touches)
    return evaluate(Proposal(bundle_id="b", step=step, step_index=1, step_total=1), facts or {}, policy)


@pytest.fixture
def policy(tmp_path):
    return _policy(tmp_path, POLICY)


def test_allowlisted_cited_step_with_no_touches_is_allowed(policy):
    d = decide(policy)
    assert d.decision.value == "ALLOW" and d.rule_ids == () and d.reasons == () and d.missing == ()


def test_action_not_on_the_allowlist_is_blocked_with_the_action_named(policy):
    d = decide(policy, action="WRITE")
    assert d.decision.value == "BLOCK"
    assert d.rule_ids == ("AL",) and d.reasons == ("not allowed: WRITE",)


def test_step_with_no_evidence_is_blocked(policy):
    d = decide(policy, evidence=())
    assert d.decision.value == "BLOCK"
    assert d.rule_ids == ("EV",) and d.reasons == ("Step has no source",)


def test_both_blocks_are_reported_in_rule_order(policy):
    d = decide(policy, action="WRITE", evidence=())
    assert d.rule_ids == ("AL", "EV")
    assert d.reasons == ("not allowed: WRITE", "Step has no source")


def test_decision_carries_the_policy_suite_and_version(policy):
    for d in (decide(policy), decide(policy, action="WRITE")):
        assert (d.policy_suite, d.policy_version) == ("TEST-KINDS", "3")


def test_block_wins_over_a_missing_fact_and_missing_is_still_listed(tmp_path):
    d = decide(_policy(tmp_path, PRECEDENCE), {"lockout_applied": False}, touches=("motor",))
    assert d.decision.value == "BLOCK" and d.rule_ids == ("LOTO-T",)
    assert d.missing == ("zero_energy_verified",)


def test_same_reason_from_two_rules_is_listed_once_and_rule_ids_keep_order(tmp_path):
    d = decide(_policy(tmp_path, SAME_REASON), action="WRITE", evidence=())
    assert d.decision.value == "BLOCK"
    assert d.rule_ids == ("EV-A", "EV-B", "AL")
    assert d.reasons == ("Step has no source", "not allowed: WRITE")
