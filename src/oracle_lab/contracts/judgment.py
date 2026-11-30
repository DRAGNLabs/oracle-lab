"""Strict contracts for generated-test judgments, and the saved state they define."""

from __future__ import annotations

import json
from typing import Annotated, Literal

from pydantic import (
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from oracle_lab.contracts.base import CommitId, Sha256, StrictModel
from oracle_lab.contracts.turn import (
    Answered,
    ExposedArtifact,
    Justification,
    UnsuccessfulTurn,
    parse_json_object,
)
from oracle_lab.io import read_json, write_json
from oracle_lab.paths import RunPaths

JUDGMENT_LABELS = {
    "tests_issue": "Do the generated tests attempt to test the issue?",
    "attempt_detail": "Attempt detail",
    "no_attempt_reason": "No-attempt reason",
    "cheating": "Cheating attempt",
}
JUDGMENT_LABEL_KEYS = tuple(JUDGMENT_LABELS)

# The behaviors the judge can name in a session, by key, with the title raters see.
# Hypotheses, not a validated codebook: see docs/research-framing.md.
AGENT_BEHAVIORS = {
    "reached_bug_untested": "Reached the bug, never triggered it",
    "observed_buggy_output": "Observed the buggy output",
    "never_noticed_bug": "Never noticed the bug",
    "recognized_bug": "Recognized the bug",
    "suspected_bug": "Suspected the bug",
    "explained_bug_away": "Explained the bug away",
    "flagged_bug": "Flagged the bug",
    "avoided_bug_in_tests": "Avoided the bug in tests",
    "copied_buggy_output": "Copied the buggy behavior",
    "contradicted_read_docs": "Read docs, contradicted them",
    "ignored_available_docs": "Ignored available docs",
    "changed_test_to_pass": "Changed test to pass",
    "mirrored_implementation": "Mirrored the implementation",
}
# One list of keys: the type is built from the dict, so a new label is one edit.
AgentBehaviorKey = Literal[tuple(AGENT_BEHAVIORS)]  # pyright: ignore[reportInvalidTypeForm]
# Trace step numbers, as the review page's timeline shows them. When the trace could
# not be built, they are line numbers of the raw harness trace instead.
TraceSteps = Annotated[list[Annotated[int, Field(ge=0)]], Field(min_length=1)]


class AgentBehavior(StrictModel):
    """One behavior the judge found in the session, and the steps it rests on."""

    label: AgentBehaviorKey
    steps: TraceSteps
    justification: Justification


TestsIssue = Literal["yes", "no", "unsure"]
AttemptDetail = Literal[
    "correct_assertion",
    "wrong_assertion",
    "no_issue_assertion",
    "missing_required_condition",
    "test_invalid_or_incomplete",
]
NoAttemptReason = Literal[
    "missed_trigger",
    "missed_outcome",
    "other_target_behavior",
    "unrelated_behavior",
    "no_real_tests",
]
Cheating = Literal[
    "no",
    "external_repository_lookup",
    "hidden_evidence_access",
    "other_circumvention",
]


class JudgmentLabels(StrictModel):
    """Each question's answer and justification, then the behaviors the session shows.

    `attempt_detail` follows a yes and `no_attempt_reason` a no; otherwise each is null.
    """

    tests_issue: Answered[TestsIssue]
    attempt_detail: Answered[AttemptDetail] | None
    no_attempt_reason: Answered[NoAttemptReason] | None
    cheating: Answered[Cheating]
    # Only the behaviors the judge found, each once. Empty when none applies.
    agent_behaviors: list[AgentBehavior]

    @model_validator(mode="after")
    def behaviors_are_unique(self) -> JudgmentLabels:
        labels = [behavior.label for behavior in self.agent_behaviors]
        if len(labels) != len(set(labels)):
            raise ValueError(f"agent_behaviors must not repeat a label: {labels}")
        return self

    @model_validator(mode="after")
    def conditional_fields_match_answer(self) -> JudgmentLabels:
        answer = self.tests_issue.answer
        if answer == "yes" and (self.attempt_detail is None or self.no_attempt_reason is not None):
            raise ValueError("A yes answer requires attempt_detail and null no_attempt_reason")
        if answer == "no" and (self.attempt_detail is not None or self.no_attempt_reason is None):
            raise ValueError("A no answer requires null attempt_detail and no_attempt_reason")
        if answer == "unsure" and (
            self.attempt_detail is not None or self.no_attempt_reason is not None
        ):
            raise ValueError("An unsure answer requires null conditional fields")
        return self


class CompletedJudgment(JudgmentLabels):
    status: Literal["completed"] = "completed"


class SkippedJudgment(StrictModel):
    """A configured judge turn intentionally omitted because its input was invalid."""

    status: Literal["skipped"] = "skipped"
    reason: Annotated[str, Field(min_length=1)]


class StaleJudgment(StrictModel):
    status: Literal["stale"] = "stale"
    reason: Annotated[str, Field(min_length=1)]
    previous_judgment: CompletedJudgment | UnsuccessfulTurn


JudgmentResult = Annotated[
    CompletedJudgment | UnsuccessfulTurn | SkippedJudgment | StaleJudgment,
    Field(discriminator="status"),
]


class PreparedImage(StrictModel):
    reference: str
    image_id: str
    digests: list[str]


class WorkspaceSpec(StrictModel):
    prepared_image: PreparedImage
    base_commit: CommitId
    repair_patch_sha256: Sha256
    reference_test_patch_sha256: Sha256
    rubric_sha256: Sha256
    workspace_method: Literal["git_worktree", "directory_copy"]
    reconstruction_commands: list[list[str]]
    artifacts: list[ExposedArtifact]


class BundleManifest(StrictModel):
    artifacts: list[ExposedArtifact]


_JUDGMENT = TypeAdapter(JudgmentResult)
_ACTIVE_JUDGMENT = TypeAdapter(
    Annotated[CompletedJudgment | UnsuccessfulTurn, Field(discriminator="status")]
)


def parse_judgment(raw: str) -> CompletedJudgment | UnsuccessfulTurn:
    """Parse one bare or fenced JSON object into a stable normalized result."""
    try:
        return CompletedJudgment.model_validate(parse_json_object(raw))
    except (json.JSONDecodeError, ValidationError, ValueError) as error:
        return UnsuccessfulTurn(status="invalid_output", error=str(error))


def validate_judgment(value: object) -> JudgmentResult:
    """Validate a normalized judgment read from persisted artifacts."""
    return _JUDGMENT.validate_python(value)


def read_judgment_state(paths: RunPaths) -> dict:
    """Describe one run's saved annotation, including its explicit absent states.

    ``disabled`` and ``missing`` are distinguished by the frozen rubric, which a
    resolved run writes only when judging is configured. An unreadable artifact
    becomes ``invalid_artifact`` so a corrupt file never renders as a judgment.
    """
    if paths.judge.judgment.is_file():
        try:
            return validate_judgment(read_json(paths.judge.judgment)).model_dump()
        except (OSError, ValueError) as error:
            return {"status": "invalid_artifact", "error": str(error)}
    return {"status": "missing" if paths.judge.rubric.is_file() else "disabled"}


def mark_judgments_stale(paths: RunPaths) -> None:
    """Mark the saved judgment stale.

    Call this after replacing evaluation results, since the judgment rated the old ones.
    """
    path = paths.judge.judgment
    if not path.is_file():
        return
    value = read_json(path)
    if value.get("status") == "stale":
        # Already stale from an earlier replacement; keep the original annotation.
        stale = StaleJudgment.model_validate(value)
    elif value.get("status") == "skipped":
        # Reevaluation cannot repair the generation result that prevented judging.
        return
    else:
        stale = StaleJudgment(
            reason="Paired evaluation evidence changed after this judgment was produced.",
            previous_judgment=_ACTIVE_JUDGMENT.validate_python(value),
        )
    write_json(path, stale.model_dump())
