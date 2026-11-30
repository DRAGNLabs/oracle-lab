"""Strict contracts for human reviews of the LLM judges, and their agreement report."""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from typing import Annotated, Literal, get_args

from pydantic import Field, model_validator

from oracle_lab.contracts.base import Sha256, StrictModel
from oracle_lab.contracts.judgment import AGENT_BEHAVIORS, AgentBehaviorKey

# The two LLM judges a review can rate: the generated-test judge and the classifier.
Stage = Literal["judge", "classification"]

RATER_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,63}$")
Rating = Literal["agree", "disagree"]
RATINGS = get_args(Rating)
# What each rating means, shown to raters beside its button.
RATING_DEFINITIONS: dict[Rating, str] = {
    "agree": "You would give the same answer, given the evidence and the stage rubric.",
    "disagree": "You would give a different answer, given the evidence and the stage rubric.",
}

Share = Annotated[float, Field(ge=0, le=1)]


def require_rater(rater: str) -> str:
    """Return the rater ID, refusing one that could name another directory."""
    if not RATER_ID.fullmatch(rater):
        raise ValueError(f"Rater IDs are letters, digits, '-' and '_', not {rater!r}")
    return rater


Reason = Annotated[str, Field(min_length=1, max_length=2000)]


class SuggestedBehavior(StrictModel):
    """A behavior a rater thinks the judge missed: one of the judge's labels that it
    did not list, or a new one the rater names and defines. A reason is required and
    trace steps are optional."""

    label: AgentBehaviorKey | None = None
    name: Annotated[str, Field(min_length=1, max_length=80)] | None = None
    definition: Annotated[str, Field(min_length=1, max_length=300)] | None = None
    steps: list[Annotated[int, Field(ge=0)]] = Field(default_factory=list)
    justification: Reason

    @model_validator(mode="after")
    def existing_or_new(self) -> SuggestedBehavior:
        if self.label is not None and (self.name is not None or self.definition is not None):
            raise ValueError("A suggested existing label takes no name or definition")
        if self.label is None and (self.name is None or self.definition is None):
            raise ValueError("A suggested new label needs both a name and a definition")
        texts = [self.name, self.definition, self.justification]
        if any(text is not None and not text.strip() for text in texts):
            raise ValueError("A suggestion's name, definition, and reason must not be blank")
        return self

    @property
    def title(self) -> str:
        """What reports call it: an existing label's title, or the rater's name."""
        return AGENT_BEHAVIORS[self.label] if self.label else f"New: {self.name}"


class Review(StrictModel):
    """One rating for each item the LLM judge answered, and why the rater disagreed.

    Items are the target's `rating_keys()`: submission or classification questions,
    and for a judgment `agent_behaviors.<label>` for each behavior it listed.
    Every disagree rating carries a justification, and nothing else does. A review of
    a judgment may also suggest behaviors the judge missed.
    """

    ratings: dict[str, Rating]
    justifications: dict[str, Reason] = Field(default_factory=dict)
    suggested_behaviors: list[SuggestedBehavior] = Field(default_factory=list)

    @model_validator(mode="after")
    def disagreements_are_justified(self) -> Review:
        disagreed = {key for key, rating in self.ratings.items() if rating == "disagree"}
        if set(self.justifications) != disagreed:
            raise ValueError(
                f"justifications must cover exactly the disagree ratings {sorted(disagreed)}, "
                f"not {sorted(self.justifications)}"
            )
        if any(not text.strip() for text in self.justifications.values()):
            raise ValueError("justifications must not be blank")
        return self


class ReviewProvenance(StrictModel):
    """What a review was based on: the output it rated and what the rater was shown."""

    stage: Stage
    rater: Annotated[str, Field(pattern=RATER_ID.pattern)]
    # Relative to the run or classification attempt directory.
    reviewed_output: Annotated[str, Field(min_length=1)]
    reviewed_output_sha256: Sha256
    judge_harness: Annotated[str, Field(min_length=1)]
    judge_model: Annotated[str, Field(min_length=1)]
    stage_rubric_sha256: Sha256
    workspace_spec_sha256: Sha256


def parse_review(raw: str, items: Collection[str], stage: Stage) -> Review:
    """Validate submitted ratings against the items the LLM judge answered.

    Suggested behaviors belong only to a judgment. An existing label may be suggested
    once, and only when the judge did not list it.
    """
    try:
        value = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError(f"Invalid review JSON: {error}") from error

    review = Review.model_validate(value)
    if set(review.ratings) != set(items):
        raise ValueError(
            f"ratings must cover exactly the items the judge answered {sorted(items)}, "
            f"not {sorted(review.ratings)}"
        )
    suggested = review.suggested_behaviors
    if suggested and stage != "judge":
        raise ValueError("Only a review of a generation judgment can suggest behaviors")
    listed = {item.partition(".")[2] for item in items if item.startswith("agent_behaviors.")}
    labels = [behavior.label for behavior in suggested if behavior.label]
    if repeated := sorted({label for label in labels if labels.count(label) > 1}):
        raise ValueError(f"A suggested label appears more than once: {repeated}")
    if already := sorted(listed.intersection(labels)):
        raise ValueError(f"The judge already listed {already}; rate it instead")
    return review


class MajorityVote(StrictModel):
    """How often the judge was right, deciding each item by its raters' majority.

    An item is correct when more of the raters who rated it agreed with the judge
    than disagreed, wrong in the reverse case, and disputed on an even split.
    """

    correct: int
    wrong: int
    disputed: int
    accuracy: Share | None  # correct / (correct + wrong); None when no item was decided
    # The exact (Clopper-Pearson) 95% interval for accuracy; None with accuracy.
    interval_low: Share | None
    interval_high: Share | None


class QuestionAgreement(StrictModel):
    """How raters rated one question of one stage, across every target."""

    label: str
    targets: int  # targets with at least one rating of this question
    ratings: dict[Rating, int]
    agree_share: Share  # how often raters agreed with the judge, pooling every rating
    majority: MajorityVote  # one verdict per rated item
    rater_pairs: int  # pairs of raters who rated the same target
    pairwise_agreement: Share | None  # None without a pair
    # Krippendorff's alpha for ordinal data; None without pairs or without variation.
    alpha: Annotated[float, Field(le=1)] | None


class HarnessAccuracy(StrictModel):
    """Majority-vote accuracy over the runs of one agent harness."""

    items: MajorityVote
    questions: dict[str, MajorityVote]


class StageAgreement(StrictModel):
    targets: int
    reviews: int
    questions: dict[str, QuestionAgreement]
    # Whole targets: correct when every question's majority agreed with the judge,
    # wrong when any question's majority disagreed, and otherwise disputed.
    items: MajorityVote
    # Generation judgments by the harness of the run they judged; empty for
    # classifications, which have no harness.
    by_harness: dict[str, HarnessAccuracy]


class RaterSuggestion(StrictModel):
    """One behavior a rater suggested for one run."""

    target: str
    rater: str
    suggestion: SuggestedBehavior


class AgreementReport(StrictModel):
    """Inter-rater agreement and judge quality over a set of reviewed targets."""

    created_at: str
    inputs: list[str]
    raters: list[str]
    stages: dict[Stage, StageAgreement]
    # Every behavior a rater suggested, by target and rater.
    suggestions: list[RaterSuggestion]
    # Each target some raters did not review, and those raters.
    missing: dict[str, list[str]]
    # Each target that could not be reviewed, and why.
    unreviewable: dict[str, str]
