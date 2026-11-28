"""WARDEN max_value rules (safety_guard.evaluate). Both packs use this kind for a measured limit
(TEMP-01 bearing_temp_c in lab_pump_v1.yaml, and pump_util_v0_1.yaml), so the limit checks are pinned here."""
import pytest

from james_core.safety_guard import evaluate, load_policy
from james_core.schemas import Proposal, ProposedStep

POLICY = """\
suite: TEST
version: "0"
allowlisted_actions: [SHOW_STEP]
rules:
  - id: TEMP-T
    kind: max_value
    when_touches_any: [bearing_housing]
    fact: bearing_temp_c
    max: 55
    reason: Bearing housing above the touch limit
"""


@pytest.fixture
def policy(tmp_path):
    p = tmp_path / "max_value.yaml"
    p.write_text(POLICY)
    return load_policy(p)


def decide(policy, facts, touches=("bearing_housing",)):
    step = ProposedStep(action_id="SHOW_STEP", text="Touch the bearing housing", evidence_ids=("e1",),
                        touches=touches)
    return evaluate(Proposal(bundle_id="b", step=step, step_index=1, step_total=1), facts, policy)


@pytest.mark.parametrize("value", [40, 55, 55.0, "54.9"])
def test_under_or_at_the_limit_is_allowed(policy, value):
    assert decide(policy, {"bearing_temp_c": value}).decision.value == "ALLOW"


def test_over_the_limit_is_blocked_with_the_value_in_the_reason(policy):
    d = decide(policy, {"bearing_temp_c": 61})
    assert d.decision.value == "BLOCK" and d.rule_ids == ("TEMP-T",)
    assert d.reasons == ("Bearing housing above the touch limit (61 > 55)",)


def test_unmeasured_fact_requires_prereq(policy):
    d = decide(policy, {})
    assert d.decision.value == "REQUIRE_PREREQ" and d.rule_ids == ("TEMP-T",)
    assert d.missing == ("bearing_temp_c",)
    assert d.reasons == ("bearing_temp_c not measured",)


def test_rule_is_skipped_when_the_step_does_not_touch_its_scope(policy):
    assert decide(policy, {"bearing_temp_c": 99}, touches=("coupling_guard",)).decision.value == "ALLOW"


@pytest.mark.xfail(strict=True, reason="NaN fails open: float('nan') > limit is False, so the guard ALLOWs. "
                                       "Left for Victor to decide; safety_guard.py is not changed here.")
def test_nan_reading_is_not_allowed(policy):
    assert decide(policy, {"bearing_temp_c": float("nan")}).decision.value != "ALLOW"


def test_non_numeric_reading_raises(policy):
    # Current behaviour: evaluate() raises instead of returning a decision. Pinned so a change is deliberate.
    with pytest.raises(ValueError):
        decide(policy, {"bearing_temp_c": "hot"})
