"""Host-driven state transitions for the optional overnight worker.

This module does not start a worker, run commands, or write files. Events must
come from the supervisor after it verifies the corresponding outcome.
"""
import os
from dataclasses import dataclass, replace
from enum import Enum


class Stage(str, Enum):
    CLARIFY = "clarify"
    PLAN = "plan"
    PART_BUILD = "part_build"
    PART_TEST = "part_test"
    PART_FIX = "part_fix"
    JOIN = "join"
    JOIN_TEST = "join_test"
    WHOLE_TEST = "whole_test"
    COMMIT = "commit"
    REVIEW = "review"
    ROLLBACK = "rollback"
    REPORT = "report"
    DONE = "done"


@dataclass(frozen=True)
class RunState:
    stage: Stage
    repairs: int = 0
    part_count: int = 0
    built: int = 0
    joined: int = 0
    repair_from: Stage | None = None
    pending_check: Stage | None = None

    @property
    def join_width(self):
        """Size of the proposed prefix during a join or a join checkpoint."""
        if self.repair_from == Stage.WHOLE_TEST:
            return self.joined
        return max(2, self.joined + 1)


_NEXT = {
    (Stage.CLARIFY, "scope_confirmed"): Stage.PLAN,
    (Stage.PART_BUILD, "part_candidate_ready"): Stage.PART_TEST,
    (Stage.JOIN, "join_candidate_ready"): Stage.JOIN_TEST,
    (Stage.ROLLBACK, "baseline_verified"): Stage.REPORT,
    (Stage.ROLLBACK, "recovery_blocked"): Stage.REPORT,
    (Stage.REPORT, "report_saved"): Stage.DONE,
}
_GREEN = {
    Stage.PART_TEST: "part_verified_green",
    Stage.JOIN_TEST: "join_verified_green",
    Stage.WHOLE_TEST: "whole_verified_green",
}


def _require_enabled():
    if os.environ.get("JARVIS_OVERNIGHT") != "1":
        raise RuntimeError("Overnight worker is disabled.")


def start():
    _require_enabled()
    return RunState(Stage.CLARIFY)


def _checkpointed(state):
    if state.pending_check == Stage.PART_TEST:
        built = state.built + 1
        joined = 1 if state.part_count == 1 else state.joined
    elif state.pending_check == Stage.JOIN_TEST:
        built, joined = state.built, state.join_width
    else:
        raise ValueError("No verified candidate for this checkpoint.")
    return replace(state, stage=Stage.REVIEW, built=built, joined=joined, pending_check=None)


def _reviewed(state):
    if state.built < state.part_count:
        return replace(state, stage=Stage.PART_BUILD, repairs=0, repair_from=None)
    if state.joined < state.part_count:
        return replace(state, stage=Stage.JOIN, repairs=0, repair_from=None)
    if state.repair_from == Stage.WHOLE_TEST:
        return replace(state, stage=Stage.WHOLE_TEST)
    return replace(state, stage=Stage.WHOLE_TEST, repairs=0, repair_from=None)


def advance(state, event, *, max_repairs=3, part_count=None):
    _require_enabled()
    if type(max_repairs) is not int or max_repairs < 1:
        raise ValueError("max_repairs must be a positive integer.")
    phase = state.stage
    if phase == Stage.PLAN and event == "plan_approved":
        if type(part_count) is not int or part_count < 1:
            raise ValueError("The approved plan must have at least one part.")
        return replace(state, stage=Stage.PART_BUILD, part_count=part_count)
    if part_count is not None:
        raise ValueError("The part count is set only when the plan is approved.")
    if event == "stop_requested" and phase not in (Stage.REPORT, Stage.DONE):
        return replace(state, stage=Stage.REPORT)
    if phase in _GREEN and event == "tests_failed":
        if state.repairs >= max_repairs:
            return replace(state, stage=Stage.ROLLBACK)
        return replace(state, stage=Stage.PART_FIX, repair_from=state.repair_from or phase)
    if phase == Stage.PART_FIX and event == "part_repair_ready":
        return replace(state, stage=Stage.PART_TEST, repairs=state.repairs + 1)
    if phase in _GREEN and event == _GREEN[phase]:
        if phase == Stage.WHOLE_TEST:
            return replace(state, stage=Stage.REPORT)
        if phase == Stage.PART_TEST and state.repair_from in (Stage.JOIN_TEST, Stage.WHOLE_TEST):
            return replace(state, stage=Stage.JOIN)
        return replace(state, stage=Stage.COMMIT, pending_check=phase)
    if phase == Stage.COMMIT and event == "checkpoint_verified":
        return _checkpointed(state)
    if phase == Stage.REVIEW and event == "review_complete":
        return _reviewed(state)
    try:
        return replace(state, stage=_NEXT[phase, event])
    except KeyError:
        raise ValueError(f"Unexpected event {event!r} in {phase.value}.") from None
