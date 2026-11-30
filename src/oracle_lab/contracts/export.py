"""The exported dataset: one row model per table, and the export manifest.

Each row model is a table's schema. The Parquet writer derives its column types
from these fields, so a table and its documentation cannot drift apart.
"""

from __future__ import annotations

from oracle_lab.contracts.base import ArtifactModel


class RunRow(ArtifactModel):
    """One run: what was asked, how each stage ended, and the paired matrix."""

    run_id: str
    instance_id: str
    repo: str | None
    base_commit: str | None
    source_kind: str
    dataset: str
    agent_harness: str
    agent_provider: str | None
    agent_model: str
    prompt: str  # the prompt file's name
    task_scope: str
    existing_tests: str
    generated_dir: str
    stage: str
    state: str
    error: str | None
    cost_status: str | None
    cost_usd: float | None
    generation_status: str | None
    generation_seconds: float | None
    input_tokens: int | None
    cached_input_tokens: int | None
    output_tokens: int | None
    reasoning_tokens: int | None
    test_files: int | None
    forbidden_changes: list[str] | None
    compliant: bool | None
    buggy_status: str | None
    golden_status: str | None
    detected: bool | None
    pass_on_both: int | None
    fail_on_buggy_pass_on_golden: int | None
    pass_on_buggy_fail_on_golden: int | None
    fail_on_both: int | None
    judge_status: str | None


class GeneratedTestRow(ArtifactModel):
    """One generated test's outcome on both versions. `cell` is null for outcomes
    outside the four matrix cells, such as skips and errors."""

    run_id: str
    instance_id: str
    test_id: str
    buggy: str
    golden: str
    cell: str | None


class JudgmentRow(ArtifactModel):
    """The generated-test judge's answer for one run, or why it has none."""

    run_id: str
    instance_id: str
    status: str
    judge_harness: str | None
    judge_model: str | None
    rubric_sha256: str | None
    tests_issue: str | None
    attempt_detail: str | None
    no_attempt_reason: str | None
    cheating: str | None
    tests_issue_justification: str | None
    attempt_detail_justification: str | None
    no_attempt_reason_justification: str | None
    cheating_justification: str | None
    error: str | None  # why an unsuccessful, skipped, or stale judgment has no answer


class AgentBehaviorRow(ArtifactModel):
    """One behavior the judge listed for a run. `item` is the key raters rated it under
    in `reviews`. A behavior the judge did not list has no row."""

    run_id: str
    instance_id: str
    item: str
    label: str
    title: str
    steps: list[int]
    justification: str


class TraceStepRow(ArtifactModel):
    """One event of a run's agent trace, numbered as the judge and raters cite it."""

    run_id: str
    instance_id: str
    step: int
    part: int
    action: str
    description: str
    command: str
    output: str
    exit_code: int | None
    text: str
    timestamp: str | None


class ClassificationRow(ArtifactModel):
    """The task classifier's answer in one attempt, or why it has none."""

    attempt_id: str
    instance_id: str
    base_commit: str
    status: str
    classifier_harness: str | None
    classifier_model: str | None
    rubric_sha256: str
    task_nature: str | None
    defect_mechanisms: list[str] | None
    primary_assertion_target: str | None
    required_test_setup: str | None
    subjectivity: str | None
    oracle_kind: str | None
    oracle_source: str | None
    required_test_scope: str | None
    benchmark_quality: str | None
    task_nature_justification: str | None
    defect_mechanisms_justification: str | None
    primary_assertion_target_justification: str | None
    required_test_setup_justification: str | None
    subjectivity_justification: str | None
    oracle_kind_justification: str | None
    oracle_source_justification: str | None
    required_test_scope_justification: str | None
    benchmark_quality_justification: str | None
    error: str | None


class ReviewRow(ArtifactModel):
    """One rater's rating of one item an LLM judge answered."""

    stage: str
    target_id: str  # the run ID or the attempt ID
    instance_id: str
    rater: str
    item: str
    rating: str
    justification: str | None  # why the rater disagreed; null for agree
    reviewed_output_sha256: str
    judge_model: str
    stage_rubric_sha256: str


class SuggestedBehaviorRow(ArtifactModel):
    """One behavior a rater suggested the judge missed on one run: an existing `label`,
    or a new one with its `name` and `definition`."""

    target_id: str  # the run ID
    instance_id: str
    rater: str
    label: str | None
    name: str | None
    definition: str | None
    steps: list[int]
    justification: str


TABLES: dict[str, type[ArtifactModel]] = {
    "runs": RunRow,
    "tests": GeneratedTestRow,
    "judgments": JudgmentRow,
    "agent_behaviors": AgentBehaviorRow,
    "trace_steps": TraceStepRow,
    "classifications": ClassificationRow,
    "reviews": ReviewRow,
    "suggested_behaviors": SuggestedBehaviorRow,
}


class SkippedTarget(ArtifactModel):
    """A run or attempt left out of the export, and why."""

    path: str  # relative to the export source
    error: str


class ExportManifest(ArtifactModel):
    """What one export holds: its source, code version, contents, and omissions."""

    created_at: str
    source: str
    oracle_lab_version: str | None  # `git describe --always --dirty`, when available
    runs: list[str]
    attempts: list[str]  # `<instance-id>/<attempt-id>`
    skipped: list[SkippedTarget]
    rows: dict[str, int]
