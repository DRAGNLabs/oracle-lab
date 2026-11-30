# Repeatability experiment

How much do results change between runs of the same problem, harness, and
prompt? Every other comparison here uses one run per condition, so part of any
difference is run-to-run variation. This reruns 12 of the study's problems three
times at the study's default prompt.

## Baseline

The study batch `20261109T181437Z-c6fd1a2e` (`configs/study/`), with the prompt
[`localized-tests.md`](../../prompts/agent/localized-tests.md). With the three
repetitions, each problem and harness has four runs at the default prompt.

## Problems

The effort experiment's 12 problems, drawn in
[`experiments/effort/selection.json`](../effort/selection.json): three from each
baseline group (A: a wrong assertion, B: another flawed attempt, C: no attempt
for another reason, D: every run missed the trigger). Each runs with all three
harnesses: 36 runs per repetition, 108 in all.

## Configuration

Each config in [`configs/repeat/`](../../configs/repeat/) is the problem's
`configs/study/` config with only the judge's limit changed (600 to 900
seconds, as in the priming batches; it only bounds the judge).

## Running

A batch lists each config once, so each repetition is its own batch:

```sh
uv run oracle-lab batch configs/repeat/batch.yaml   # repetition 1
uv run oracle-lab batch configs/repeat/batch.yaml   # repetition 2
uv run oracle-lab batch configs/repeat/batch.yaml   # repetition 3
```

## Caveats

- **Selected on failure.** No problem had a correct assertion in the study run,
  so the study run is the low end of each problem's results. Compare the three
  repetitions with each other as well as with it.
- **Same conditions, not same randomness.** Provider routing, model sampling,
  and the agent CLIs' own choices can all differ between runs; that is the
  variation being measured.
