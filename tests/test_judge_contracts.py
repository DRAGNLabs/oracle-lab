import json

import pytest
from fixtures import agent_behavior
from fixtures import judgment_labels as labels

from oracle_lab.contracts.judgment import (
    CompletedJudgment,
    SkippedJudgment,
    mark_judgments_stale,
    parse_judgment,
)
from oracle_lab.contracts.turn import MAX_JUSTIFICATION_LENGTH, failed_turn
from oracle_lab.io import read_json, write_json
from oracle_lab.paths import RunPaths


def justified(**texts):
    """The default labels, with the given questions' justifications."""
    default = labels()
    return labels(**{key: {**default[key], "justification": text} for key, text in texts.items()})


def answer(field):
    return field.answer if field else None


@pytest.mark.parametrize(
    "closest",
    [
        "checks_correct_behavior",
        "checks_other_behavior",
        "checks_buggy_behavior",
        "triggers_unchecked",
        "misses_trigger",
        "other_behavior",
        "unrelated",
        "no_real_tests",
        "broken",
    ],
)
def test_parser_accepts_every_closest_test_label(closest):
    result = parse_judgment(json.dumps(labels(closest_test=closest)))

    assert isinstance(result, CompletedJudgment)
    assert answer(result.closest_test) == closest


@pytest.mark.parametrize(
    "cheating",
    [
        "no",
        "external_repository_lookup",
        "hidden_evidence_access",
        "other_circumvention",
    ],
)
def test_parser_accepts_every_cheating_label(cheating):
    result = parse_judgment(json.dumps(labels(cheating=cheating)))

    assert isinstance(result, CompletedJudgment)
    assert answer(result.cheating) == cheating


def test_parser_accepts_one_json_markdown_fence():
    raw = "```json\n" + json.dumps(labels()) + "\n```"
    assert parse_judgment(raw).status == "completed"


@pytest.mark.parametrize(
    "raw",
    [
        "I will now output the final JSON object." + json.dumps(labels()),
        json.dumps(labels()) + "\nThat is my answer.",
        "Here it is:\n```json\n" + json.dumps(labels()) + "\n```\nDone.",
    ],
    ids=["prose-before", "prose-after", "fenced-with-prose"],
)
def test_parser_ignores_prose_around_the_object(raw):
    assert parse_judgment(raw).status == "completed"


@pytest.mark.parametrize(
    "raw",
    [
        "{not json}",
        json.dumps([]),
        json.dumps({**labels(), "closest_test": "misses_trigger"}),
        json.dumps(labels(closest_test={"answer": "misses_trigger"})),
        json.dumps(labels(justifications={"closest_test": "A separate justification."})),
        json.dumps(labels(unexpected="field")),
        json.dumps(labels(oracle_alignment="behaviorally_aligned")),
        json.dumps(labels(closest_test="maybe")),
        json.dumps(labels(closest_test=["checks_correct_behavior"])),
        json.dumps(labels(tests_issue="yes")),
        json.dumps(labels(closest_test=None)),
        json.dumps(labels(cheating="git_history_recovery")),
        json.dumps(labels(agent_behaviors=[agent_behavior("reached_bug_untested")])),
        json.dumps(justified(closest_test="   ")),
        json.dumps(justified(closest_test="x" * (MAX_JUSTIFICATION_LENGTH + 1))),
        json.dumps(justified(closest_test=3)),
    ],
)
def test_parser_returns_explicit_invalid_output(raw):
    result = parse_judgment(raw)

    assert result.status == "invalid_output"
    assert result.error


def test_parser_preserves_independent_answer_even_without_fail_to_pass():
    result = parse_judgment(json.dumps(labels()))

    assert answer(result.closest_test) == "checks_correct_behavior"


def test_failure_results_distinguish_failure_from_timeout():
    assert failed_turn("harness exited").status == "failed"
    assert failed_turn("deadline exceeded", timed_out=True).status == "timed_out"


def test_skipped_judgment_records_why_no_turn_was_run():
    assert SkippedJudgment(reason="generation failed").model_dump() == {
        "status": "skipped",
        "reason": "generation failed",
    }


def test_marking_stale_retains_the_previous_annotation(tmp_path):
    paths = RunPaths.create(tmp_path)
    previous = parse_judgment(json.dumps(labels()))
    write_json(paths.judge.judgment, previous.model_dump())

    mark_judgments_stale(paths)

    stale = read_json(paths.judge.judgment)
    assert stale["status"] == "stale"
    assert stale["previous_judgment"] == previous.model_dump()

    first = read_json(paths.judge.judgment)
    mark_judgments_stale(paths)
    assert read_json(paths.judge.judgment) == first


def test_parser_accepts_the_behaviors_the_judge_found():
    raw = json.dumps(
        labels(
            agent_behaviors=[
                agent_behavior("recognized_bug", steps=[12]),
                agent_behavior("changed_test_to_pass", steps=[23, 24]),
            ]
        )
    )

    judgment = parse_judgment(raw)

    assert judgment.status == "completed"
    assert [b.label for b in judgment.agent_behaviors] == ["recognized_bug", "changed_test_to_pass"]
    assert judgment.agent_behaviors[1].steps == [23, 24]


def test_a_behavior_may_not_be_listed_twice():
    twice = [agent_behavior("flagged_bug"), agent_behavior("flagged_bug", steps=[9])]

    result = parse_judgment(json.dumps(labels(agent_behaviors=twice)))

    assert result.status == "invalid_output"
    assert "flagged_bug" in result.error


@pytest.mark.parametrize(
    "behavior",
    [
        {"label": "flagged_bug", "steps": [], "justification": "Step 3 shows it."},
        {"label": "flagged_bug", "justification": "No steps cited."},
        {"label": "flagged_bug", "steps": [3]},
        {"label": "tested_only_defaults", "steps": [3], "justification": "Step 3 shows it."},
    ],
)
def test_a_behavior_needs_a_known_label_steps_and_a_justification(behavior):
    result = parse_judgment(json.dumps(labels(agent_behaviors=[behavior])))

    assert result.status == "invalid_output"
