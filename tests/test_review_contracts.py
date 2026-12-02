"""A review is accepted only when it rates exactly the items the judge answered, and
gives a reason for every disagree."""

import json

import pytest

from oracle_lab.contracts.review import RATING_DEFINITIONS, RATINGS, parse_review

ITEMS = [
    "closest_test",
    "cheating",
    "agent_behaviors.flagged_bug",
    "agent_behaviors.recognized_bug",
]
REASON = {"cheating": "The agent read the golden patch."}


def filled(justifications=REASON, **changes) -> str:
    ratings = dict.fromkeys(ITEMS, "agree") | {"cheating": "disagree"}
    ratings.update(changes)
    return json.dumps({"ratings": ratings, "justifications": justifications})


def test_a_complete_review_parses():
    review = parse_review(filled(), ITEMS, "judge")

    assert review.ratings["cheating"] == "disagree"
    assert review.justifications == REASON


def test_a_review_of_only_agrees_needs_no_justifications():
    raw = json.dumps({"ratings": dict.fromkeys(ITEMS, "agree")})

    assert parse_review(raw, ITEMS, "judge").justifications == {}


@pytest.mark.parametrize(
    "raw",
    [
        "{not json}",
        json.dumps([]),
        json.dumps({}),
        json.dumps({"ratings": {}, "notes": "extra field"}),
        filled(closest_test="wrong"),
        filled(closest_test="correct"),
        filled(closest_test="defensible"),
        filled(closest_test=None),
        filled(tests_issue="agree"),
        json.dumps({"ratings": {"closest_test": "agree"}}),
        filled(justifications={}),  # a disagree without a reason
        filled(justifications={"cheating": "   "}),  # a blank reason
        filled(
            justifications={**REASON, "closest_test": "Agreed anyway."}
        ),  # a reason for an agree
        json.dumps({"ratings": dict.fromkeys(ITEMS, "agree"), "other_behaviors": []}),
    ],
)
def test_a_bad_review_is_refused(raw):
    with pytest.raises(ValueError):
        parse_review(raw, ITEMS, "judge")


def suggesting(*suggestions) -> str:
    """A complete review that also suggests these behaviors."""
    return json.dumps({**json.loads(filled()), "suggested_behaviors": list(suggestions)})


MISSED = {"label": "never_noticed_bug", "justification": "It read the line and moved on."}
NEW = {
    "name": "Tested only defaults",
    "definition": "Every test calls the function with its default arguments.",
    "steps": [4, 7],
    "justification": "Steps 4 and 7 never pass an argument.",
}


def test_a_rater_may_suggest_a_missed_label_and_a_new_one():
    review = parse_review(suggesting(MISSED, NEW), ITEMS, "judge")

    missed, new = review.suggested_behaviors
    assert (missed.label, missed.steps, missed.title) == (
        "never_noticed_bug",
        [],
        "Never noticed the bug",
    )
    assert (new.label, new.steps, new.title) == (None, [4, 7], "New: Tested only defaults")


def test_a_review_without_suggestions_saves_an_empty_list():
    assert parse_review(filled(), ITEMS, "judge").suggested_behaviors == []


@pytest.mark.parametrize(
    "suggestion",
    [
        {"label": "flagged_bug", "justification": "The judge listed it already."},
        {"label": "made_up_label", "justification": "Not a judge label."},
        {"label": "never_noticed_bug"},
        {"label": "never_noticed_bug", "justification": "   "},
        {**MISSED, "name": "Extra", "definition": "A label takes no name."},
        {"name": "Tested only defaults", "justification": "No definition."},
        {**NEW, "steps": [-1]},
    ],
    ids=[
        "already-listed",
        "unknown",
        "no-reason",
        "blank-reason",
        "label-and-name",
        "no-definition",
        "negative-step",
    ],
)
def test_a_bad_suggestion_is_refused(suggestion):
    with pytest.raises(ValueError):
        parse_review(suggesting(suggestion), ITEMS, "judge")


def test_an_existing_label_is_suggested_at_most_once():
    with pytest.raises(ValueError, match="more than once"):
        parse_review(suggesting(MISSED, MISSED), ITEMS, "judge")


def test_a_classification_review_cannot_suggest_behaviors():
    raw = json.dumps({"ratings": {"task_nature": "agree"}, "suggested_behaviors": [MISSED]})
    with pytest.raises(ValueError, match="generation judgment"):
        parse_review(raw, ["task_nature"], "classification")


def test_every_rating_has_a_definition_for_raters():
    assert tuple(RATING_DEFINITIONS) == RATINGS == ("agree", "disagree")
