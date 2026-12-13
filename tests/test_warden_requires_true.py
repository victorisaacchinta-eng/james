"""WARDEN requires_true rules (safety_guard.evaluate). This kind backs the lockout, zero-energy and PPE
checks (LOTO-01, ZERO-01, PPE-01), so a confirmation must be the literal True and nothing that only looks like it."""
import pytest

from james_core.safety_guard import evaluate, load_policy
from james_core.schemas import Proposal, ProposedStep

POLICY = """\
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


@pytest.fixture
def policy(tmp_path):
    p = tmp_path / "requires_true.yaml"
    p.write_text(POLICY)
    return load_policy(p)


def decide(policy, facts, touches=("motor",)):
    step = ProposedStep(action_id="SHOW_STEP", text="Remove the motor cover", evidence_ids=("e1",),
                        touches=touches)
    return evaluate(Proposal(bundle_id="b", step=step, step_index=1, step_total=1), facts, policy)


def test_both_facts_confirmed_is_allowed(policy):
    d = decide(policy, {"lockout_applied": True, "zero_energy_verified": True})
    assert d.decision.value == "ALLOW" and d.rule_ids == () and d.missing == ()


@pytest.mark.parametrize("value", ["true", "yes", 1, 1.0, [True], False, None])
def test_only_literal_true_confirms(policy, value):
    d = decide(policy, {"lockout_applied": value, "zero_energy_verified": True})
    assert d.decision.value == "BLOCK" and d.rule_ids == ("LOTO-T",)
    assert d.reasons == ("Lockout and zero energy must be confirmed",)


def test_block_still_lists_the_missing_fact(policy):
    d = decide(policy, {"lockout_applied": False})
    assert d.decision.value == "BLOCK"
    assert d.missing == ("zero_energy_verified",)


def test_partial_confirmation_requires_only_the_unconfirmed_fact(policy):
    d = decide(policy, {"lockout_applied": True})
    assert d.decision.value == "REQUIRE_PREREQ" and d.rule_ids == ("LOTO-T",)
    assert d.missing == ("zero_energy_verified",)
    assert d.reasons == ("Lockout and zero energy must be confirmed",)


def test_nothing_confirmed_requires_both_in_rule_order(policy):
    d = decide(policy, {})
    assert d.decision.value == "REQUIRE_PREREQ"
    assert d.missing == ("lockout_applied", "zero_energy_verified")


def test_rule_is_skipped_when_the_step_does_not_touch_its_scope(policy):
    assert decide(policy, {"lockout_applied": False}, touches=("coupling_guard",)).decision.value == "ALLOW"
