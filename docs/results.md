# Results and artifacts reference

Every command writes under one output root, the config's `output` path. The
sample configs use `output/` in the repository root, which Git ignores:

```text
output/
├── runs/<run-id>/                              # oracle-lab run
├── preflight/<instance-id>/                    # oracle-lab setup
├── batches/<batch-id>/                         # oracle-lab batch
├── classifications/<instance-id>/<attempt-id>/ # oracle-lab setup
├── setup/<setup file name>.md                  # oracle-lab setup summary
└── agreement/<agreement-id>/                   # oracle-lab agreement (default)
```

Run, batch, attempt, and agreement IDs are the UTC start time and a random suffix, such as
`20261023T193937Z-9101b7e0`.

Each LLM judge's files sit in a `judge/` directory beside what it judged: a run's
`judge/` holds the generated-test judge, and an attempt's `judge/` holds the
classifier. Human reviews of either are in that `judge/reviews/<rater>/`.

## Run directory layout

A run directory is the complete record of one agent attempt: its inputs, the
resolved dataset instance, the runtime, the agent's activity, the captured
submission, the reference check, the paired evaluations, the judgment, and the
report.

```text
<output>/runs/<run-id>/
├── status.json
├── cost.json
├── report.md
├── inputs/
│   ├── config.resolved.yaml
│   ├── instance.json
│   ├── prompt.txt
│   ├── target.json (localized runs only)
│   ├── target.log (localized runs only)
│   └── target-source.txt (localized runs only)
├── image-build/
│   ├── runtime.json
│   ├── harnesses/{harnesses.Dockerfile,package.json,package-lock.json}
│   ├── runtime/runtime.Dockerfile
│   ├── runtime/container_helpers/*.py
│   ├── requested.json
│   ├── harnesses.inputs.json
│   ├── runtime.inputs.json
│   ├── images.json
│   └── output.log (when a pull or build runs)
├── reference-check/
│   ├── results.json
│   ├── buggy/<execution artifacts>
│   └── golden/<execution artifacts>
├── generation/
│   ├── command.json
│   ├── version.txt
│   ├── trace.jsonl
│   ├── session.log
│   ├── final.txt
│   ├── result.json
│   ├── stderr.log
│   ├── setup.log
│   ├── launch.log
│   ├── capture.log
│   ├── baseline.txt
│   ├── before.json
│   ├── after.json
│   └── workspace.diff
├── submission/
│   ├── manifest.json
│   └── files/<generated test paths>
├── ground-truth/
│   ├── issue.md
│   └── fix.patch
├── evaluation/
│   ├── results.json
│   ├── buggy/<execution artifacts>
│   └── golden/<execution artifacts>
├── judge/
│   ├── rubric.md (when judge configuration is present)
│   ├── workspace.log
│   ├── image.json
│   ├── workspace-spec.json
│   ├── bundle-manifest.json
│   ├── trace.json (when the agent's trace could be built)
│   ├── prompt.md
│   ├── judgment.raw.txt
│   ├── judgment.json
│   ├── agent/{command.json,version.txt,trace.jsonl,stderr.log,launch.log,final.txt,result.json}
│   ├── agent-history/<UTC timestamp>/agent/ (when a transient failure was retried)
│   ├── reviews/<rater>/{review.json,provenance.json} (after human review)
│   └── reviews-history/<rater>/<UTC timestamp>/ (replaced reviews)
├── judge-history/<archived judge attempts>/
├── generation-history/<archived interrupted generation attempts>/
└── evaluation-history/<archived reevaluations>/
```

A run that stops early holds only the files written before the failure. For
example, a run whose image build failed has no generation or evaluation files.
When a file is missing, check `status.json` and the last stage's log.

Generation, judge, and classification turns are retried after a recognized
transient API or transport error. There are up to three retries, after 30, 90,
and 180 seconds. Each retry uses a fresh container and workspace. The earlier
attempt is kept under `generation-history/` for generation, and under
`judge/agent-history/` for the judge and the classifier. Other harness failures and deadlines
are not retried; they end with their normal status.

## Preflight directories

`oracle-lab setup` first preflights each problem, without calling a model. Each
problem has one directory, `<output>/preflight/<instance-id>/`, apart from real
runs. A new preflight replaces it, so it always holds the problem's latest one.
Setup skips a problem whose preflight passed for the same record (instance ID,
base commit, and record checksum). Preflight runs resolve, build, localize, and
the reference check, then an environment check. Preflight is the only command that computes a
target; runs and classifications copy it from here:

```text
<output>/preflight/<instance-id>/
├── status.json
├── inputs/
├── image-build/
├── reference-check/
├── ground-truth/
└── environment-check/
    ├── results.json
    ├── files/<generated directory>/test_oracle_lab_preflight.py
    ├── buggy/<execution artifacts>
    └── golden/<execution artifacts>
```

The environment check puts one fixed test, which cannot fail, in the generated
tests directory and runs it the way an agent's tests run: existing tests hidden,
on both versions. It must pass on both. A failure means generated tests could
not be collected or run in this environment.

The final status is stage `finished` with state `passed`. A failure records its
stage, which can be `environment`, and the state `failed`. The runtime image is
cached by its inputs, so a later `run` of the same config reuses it. The run
still repeats its own reference check.

## Classification attempts

Task classifications are stored per task instance, not in run directories:

```text
<output>/classifications/<instance-id>/<attempt-id>/
├── status.json
├── cost.json
├── inputs/
│   ├── config.resolved.yaml
│   ├── instance.json
│   ├── target.json
│   ├── target.log
│   └── target-source.txt
├── image-build/
└── judge/
    ├── rubric.md
    ├── workspace.log
    ├── workspace-spec.json
    ├── agent/
    ├── agent-history/ (when a transient failure was retried)
    ├── classification.raw.txt
    ├── classification.json
    ├── reviews/<rater>/{review.json,provenance.json} (after human review)
    └── reviews-history/<rater>/<UTC timestamp>/ (replaced reviews)
```

An attempt copies its [`inputs/target.json`](#inputstargetjson) from the problem's
preflight, as a localized run does, and puts it in the classifier's workspace.
The classifier then sees the automated fix scope beside the task record. A
problem without a passed preflight is not classified.

A run only proceeds when the problem's newest attempt completed, found the task
in scope, and rated its benchmark quality `usable`. Otherwise the run stops at
its `classification` stage, before the build, and says why. A failed newest
attempt blocks too; it never falls back to an older one.

Each `oracle-lab setup` run rewrites `<output>/setup/<setup file name>.md`: one
row per problem in the file, with its preflight result (and the failed stage and
error), fix scope, target, each classification answer, and whether it is cleared
for runs. It reflects the current state, including problems skipped as done.

Every classification `oracle-lab setup` runs creates a new attempt. Setup skips
a problem whose newest attempt completed, unless given `--reclassify`, and
retries one whose newest attempt did not. The classifier's files are never
changed; human reviews are added beside them, in the same format as
[`judge/reviews/`](#judgereviews). Their provenance names
`judge/classification.json` as the reviewed output and the classifier's harness
and model from `judge/agent/result.json`.

A run's report finds its classification like this:

1. It looks in `classifications/` in the run's output root.
2. It picks the newest attempt for the run's exact `instance_id`.
3. It checks that attempt's base commit and source record checksum.

The report reads the attempt in place; nothing is copied into the run. If the
newest attempt failed or is invalid, the report shows that. It does not fall back
to an older attempt.

`classification.json` holds the instance and rubric hashes and the normalized
result:

- A completed in-scope result has every rubric question, each as
  `{"answer": ..., "justification": "..."}`. `defect_mechanisms`'s answer is a
  list of labels.
- An out-of-scope result has only `task_nature`.
- `invalid_output`, `failed`, and `timed_out` are explicit states.

Beside it, for audit, are the raw final response, the frozen rubric, the harness
trace, the model and image provenance, and the manifest of what the workspace
exposed. `cost.json` records the classifier turn's spend, in the same format as a
run's [`cost.json`](#costjson).

## Judge workspace manifests

`workspace-spec.json` records:

- the prepared image ID and digests;
- the base commit;
- the hashes of the repair, the reference-test patch, and the rubric;
- how the repository views were built, and the commands to rebuild them;
- every artifact the judge can see.

`bundle-manifest.json` is the short list of each destination path and its
SHA-256.

The judge's disposable container receives:

- `rubric.md`;
- the `/oracle-judge/buggy` and `/oracle-judge/golden` repository views, each
  with the generated submission;
- the issue and the patches;
- a localized run's `target.json`, with the target and the fix scope;
- the saved evaluation evidence;
- the agent's trace: `evidence/agent-trace.md` (summarized) and
  `evidence/agent-trace.json` (`judge/trace.json`), or the raw
  `evidence/agent-trace.jsonl` when the trace could not be built.

Oracle Lab verifies the submission bundle before the transfer. It checks every
generated file again inside both views. The repository views are not copied back
to the host. The saved run files and the workspace specification are enough to
rebuild them.

[Judging](judging.md) covers running the judge.

## Primary results

### `report.md`

The human-readable summary, in this order:

- Title line: `completed` or `completed with errors`, followed by the reasons
  (generation status, `no tests collected`, an incomplete evaluation, or
  diagnostic-only), and any forbidden changes.
- Pipeline: one row per stage (resolve, build, reference, generate, evaluate,
  judge) with its parameters and result, then the run's cost. Generation and
  judge rows name the harness, version, model, provider, and limit.
- Test outcomes: the paired matrix plus other outcomes, then failure causes per
  version.
- Judgment: the labels and each question's justification, or the judge's
  non-completed state.
- Task classification: the central classification for the problem.
- Usage: wall time and input, cached input, and output tokens for generation
  and judge.
- Files: links to the files that exist, grouped by stage. This includes the
  private ground truth, which is written on the host and never reaches the
  generation container.

`oracle-lab report output/runs/<run-id>` rebuilds this file from saved data. It runs
no tests and calls no model.

The judge shows as `disabled` when the run has no frozen rubric, and as `missing`
when it has a rubric but no `judgment.json`. A failed, timed-out, invalid, or
stale judgment shows its diagnostic fields, not labels.

### `evaluation/results.json`

The machine-readable summary of the generated tests. Each version's `tests.json`
is validated as it comes out of the container. Unreadable runner output
therefore becomes an explicit incomplete result, not a gap found later. Files
carry no schema version. A file written by an earlier revision fails to load; it
is never half-read.

| Field | Meaning |
|---|---|
| `instance_id` | Dataset instance evaluated |
| `agent` | Copy of `generation/result.json` |
| `artifact_sha256` | Checksum over the generated-file manifest entries |
| `submission_compliant` | Whether the agent made only permitted changes |
| `forbidden_changes` | Paths changed outside the allowed submission policy |
| `task_scope` | `localized` or `repository`, matching the generation assignment |
| `test_target` | The localized target the agent was shown, copied from `inputs/target.json`, or null for a repository run |
| `existing_tests` | Test-visibility policy; `keep` means existing tests were visible |
| `buggy_status`, `golden_status` | Overall execution status for each version |
| `matrix` | Counts and test IDs in each binary paired cell |
| `tests` | One paired row per test ID |
| `other_outcomes` | Tests excluded from the binary matrix |
| `failure_kinds` | Assertion, other-exception, and unknown failure counts for each version |

Two values are computed, not stored. A run is diagnostic-only when
`submission_compliant` is false. It detected the bug when it is compliant, both
versions completed, and the `fail_on_buggy_pass_on_golden` count is above zero.

Each `tests` row has `test_id`, `buggy`, `golden`, and `cell`. A failing side
also has `buggy_failure` or `golden_failure`, with a failure kind, exception
type, and message. `cell` is null when either execution is incomplete or either
outcome is not a plain pass or fail.

| Matrix key | Buggy | Golden | Meaning |
|---|---|---|---|
| `pass_on_both` | pass | pass | Test accepts both implementations |
| `fail_on_buggy_pass_on_golden` | fail | pass | Test detects behavior repaired by the golden patch |
| `pass_on_buggy_fail_on_golden` | pass | fail | Test prefers buggy behavior or rejects the repair |
| `fail_on_both` | fail | fail | Test rejects both implementations |

The cells describe behavior. They do not prove whether a test's oracle is
correct. Skips, setup or teardown errors, collection failures, missing test IDs,
and incomplete runs go in `other_outcomes`.

Generated tests run with pytest's `--runxfail`, so an `xfail` marker does not
change a test's outcome: the test passes or fails on its assertions. An agent
that finds the bug may mark its test as an expected failure; that test then
fails on buggy and passes on golden, like any other detection. Reference tests
run as the dataset wrote them. Runs evaluated before 2026-11-16 reported such
tests as `xfail` or `xpass` in `other_outcomes`; the study and effort batches'
seven such runs were re-evaluated.

### `status.json`

The run's latest checkpoint: `stage`, `state`, `updated_at`, and an error if
there was one. The stages, in order:

1. `resolve`
2. `classification`: require the problem's newest
   [classification](#classification-attempts) to clear it for a run
3. `localize` (localized runs only): copy the target the problem's preflight found
4. `build`
5. `reference`
6. `generate`, which includes capturing the submission
7. `evaluate`
8. `judge` (when configured)
9. `cost`, the wait for the spend reading in [`cost.json`](#costjson)
10. `finished`

The final state is `completed` only when the agent and both evaluations
completed and the submission was compliant. Otherwise it is
`completed_with_errors`, and the results are still kept. An exception records
the stage it happened in and a failed state.

`judge_status` is separate. It is `disabled`, `completed`, `invalid_output`,
`failed`, `timed_out`, `skipped`, `stale`, `missing`, or `invalid_artifact` (a
saved `judgment.json` that no longer validates). A configured judge is
`skipped`, with no model call, when generation wrote no test files or neither
version collected a generated test (`no_tests`). Tests captured from a timed-out
or otherwise incomplete generation are still evaluated and judged. A judge
failure never changes a completed evaluation's state.

### `cost.json`

What the run's model stages cost. The host reads the OpenRouter key's total
spend (`GET /api/v1/key`) twice: just before generation, and after the judge (or
after evaluation, when there is no judge). The difference is the run's cost for
generation and the judge together. No other stage calls a model.

OpenRouter updates the total about a minute after a request, and readings taken
close together can disagree. So the final reading:

- polls every 5 seconds;
- waits at least 60 seconds;
- accepts the total once it has risen and three readings in a row match;
- gives up at 180 seconds.

| Field | Meaning |
|---|---|
| `status` | `measured`; `unsettled` (180 s passed without a steady reading, so the last reading is used); `unavailable` (a lookup failed); `not_measured` (a model stage does not use OpenRouter) |
| `cost_usd` | `after - before` in US dollars, or null |
| `before`, `after` | The key's total spend at each reading |
| `waited_seconds` | Time spent waiting for the final reading |
| `error` | The lookup error, when `unavailable` |

The difference counts everything charged to the key while the model stages ran.
Any other use of the key in that time inflates it, so give the benchmark its own
key. A run that fails after generation starts is still measured. An interrupted
run is not. A cost failure never changes the run's state.

## `judge/`

### `judge/judgment.json`

The normalized judgment. A completed one has `status`, `closest_test`,
`cheating`, and `agent_behaviors`. Each of the two questions is
`{"answer": "<label>", "justification": "..."}`. `closest_test` says how close
the closest generated test came to the bug, from `checks_correct_behavior` to
`broken`.

`agent_behaviors` lists only the behaviors the judge found in the session, each
once: `{"label": "<key>", "steps": [...], "justification": "..."}` with at least
one trace step. The labels are the keys in `contracts/judgment.AGENT_BEHAVIORS`.
An empty list means the judge found none. Steps are the step numbers of
`judge/trace.json`, or, when it is absent, line numbers of
`generation/trace.jsonl`. The raw response is kept as well. The other states:

| Status | Meaning |
|---|---|
| `invalid_output` | The final response was not one valid rubric JSON object |
| `failed` | Harness or judge-workspace execution failed |
| `timed_out` | The judge exceeded its wall-time limit |
| `skipped` | No tests were collected, so no judge turn ran; `reason` says why |
| `stale` | Reevaluation replaced the execution evidence; the prior annotation is nested for audit |

### `judge/trace.json`

The agent's trace as typed, annotated events (`RunTrace.to_json()`), built from
`generation/trace.jsonl` when the judge's workspace is. The judge reads it and a
summary rendered from it, and the review page's Agent trace and Test files tabs
show it, so both see the same step numbers. Absent when the trace could not be
built.

### Judge model evidence

`judgment.raw.txt` is the model's final response before parsing. `prompt.md`
and `rubric.md` are the exact instructions it got. `agent/result.json` records
the status, usage, duration, harness, provider, model, CLI version, and wall-time
limit. The other files in `agent/` match their namesakes under `generation/`.

### `judge/reviews/`

One directory per human rater, written by `oracle-lab review`. See
[human review](judging.md#human-review). A classification attempt's
`judge/reviews/` has the same format.

- `review.json`: `{"ratings": {item: rating}, "justifications": {item: text}}`.
  Each rating is `agree` or `disagree`, for exactly the items the judge answered:
  the submission or classification questions, and for a judgment
  `agent_behaviors.<label>` for each behavior the judge listed.
  `justifications` holds the rater's reason for each `disagree`, and only those;
  it may be left out when every rating is `agree`. A review of a judgment also
  has `suggested_behaviors`, the behaviors the rater thinks the judge missed:
  each is either an existing `label` the judge did not list, or a new label with
  a `name` and `definition`, plus optional `steps` and a required
  `justification`. It is empty when the rater suggested none.
- `provenance.json`: what the review was based on. `stage`, `rater`, the
  reviewed output's path (`judge/judgment.json` or `judge/classification.json`)
  and SHA-256, the judge's harness and model from `judge/agent/result.json`, and
  the SHA-256 of `judge/rubric.md` and of `judge/workspace-spec.json`.

Saving again moves the earlier pair to `reviews-history/<rater>/<UTC
timestamp>/`.

## Inputs and reproducibility

### `inputs/config.resolved.yaml`

The full configuration the run used. It adds to the input file the repository
`runtime`, the pinned `toolchain`, every default, the dataset revision, and
absolute host paths. `task.prompt` points to this run's frozen `prompt.txt`.
Credentials are not stored. See the [configuration reference](configuration.md).

### `inputs/instance.json`

The resolved dataset record and where it came from. It has the base commit, the
golden repair patch, the private reference-test patch and test IDs, the dataset
metadata, a hash of the record, and the original record. It reveals the bug and
the fix, so the generation agent must never see it.

### `inputs/prompt.txt`

The exact prompt sent to the agent, with its variables filled in. For a
localized run it includes the target from `target.json`. It never includes patch
text, changed line numbers, or expected behavior.

### `inputs/target.json`

The part of the buggy repository the agent is told to test, and the fix's scope.
Localized runs and classification attempts have it. It names the existing code the golden repair changes. That code is
found by comparing the syntax trees of the buggy and repaired files. The file
holds no patch text or changed lines.

| Field | Meaning |
|---|---|
| `files` | One entry per file, each with `path`, `functions`, `classes` and `lines` |
| `files[].functions` | Qualified functions and methods (`Outer.method`), in file order |
| `files[].classes` | Qualified classes, in file order. Both lists are empty for a whole-file entry |
| `files[].lines` | Lines the entry spans in the buggy file |
| `text` | Exactly what replaces `${test_target}` in the prompt |
| `scope` | Where the repair's changes live: `function`, `class`, or `module`. Never shown to the agent |

The target names every changed existing function and every class whose own
code (attributes, bases, decorators) changed. When neither exists, it names the
classes that gained or lost methods, and failing that, the changed files.
Module-level code is never named. Comment, formatting, and docstring edits never
enter the target, and nor do definitions the repair adds.

`scope` is the broadest place the repair changes code, whatever the target names:

- `function`: every change is inside existing functions or methods, including
  removing one.
- `class`: some change is in a class's own code: an attribute, base, or
  decorator, or removing the class.
- `module`: some change is module-level code outside any function or class.

Comments, formatting, docstrings, imports, and new definitions do not count.
When new definitions are the whole repair, the scope is where they were added:
`class` for new methods, `module` for new top-level definitions. The target names
everything in a `function` or `class` scope. A `module` scope means part of the
fix is outside the target, so preflight and `report.md` show the scope.

Preflight computes the target once per problem. `inputs/target.log` is the
container output from reading the buggy files. The stage first resets the
checkout to `base_commit`, as the agent's workspace is, so it reads the same code
the agent sees.

A localized run and a task classification copy `target.json` and `target.log`
from the problem's preflight directory in the same output root. That preflight
must have passed and resolved the same record (instance ID, base commit, and
record checksum). `inputs/target-source.txt` names it, such as
`preflight/pytest-dev__pytest-10051`. Otherwise the run or classification stops
at `localize` and asks for a preflight.

## `image-build/`

### `image-build/runtime.json`

The ID of the locally built Docker image the run used. Reevaluation needs this
image to still exist. `images.json` describes the images it was built from.

### Build contexts and inputs

`image-build/harnesses/` and `image-build/runtime/` are the two build contexts.
They hold copies of the checked-in Dockerfiles, the harness package lock, and the
public Python helpers, and nothing else. No run data or credentials enter them.
The runtime recipe copies the locked CLI toolchain from its shared image onto the
prepared repository image.

These are written before anything is pulled or built:

- `requested.json`: the source and Node image references, the platform, every
  CLI pin, and the package-lock hash.
- `harnesses.inputs.json` and `runtime.inputs.json`: the build arguments (none
  secret), platform, recipe name, and the SHA-256 of every context file.

Cache tags are derived from these inputs, so a changed lockfile or helper makes a
new tag.

### `image-build/images.json`

The configured references and resolved IDs or digests for four images: the
repository, Node, the shared CLI toolchain, and the final runtime. It also
records the requested CLI pins, the lockfile hash, and each installed CLI's
actual `--version` output. It is updated as each image becomes ready, so an
interrupted build records only the finished steps.

### `image-build/output.log`

Raw SDK JSON events from pulls and builds, including any build failure. It may
be empty when every image was cached.

## `generation/`

### `generation/session.log`

The readable agent transcript, built from `trace.jsonl`. It shows the prompt,
the agent's messages, tool calls and their results, errors, standard error, and
the harness result. It is the best file for reviewing what the agent did.

It cannot show reasoning the provider hid. The CLI may already have truncated
tool output. It is written once, after generation. `oracle-lab report` never
rebuilds it.

### `generation/trace.jsonl`

The raw JSON Lines events from Codex, Claude Code, or OpenCode. Their shape
depends on the pinned CLI version. This is the source of truth: completion,
errors, usage, and `session.log` are all read from it. Cost is not; it comes from
the OpenRouter key (see [`cost.json`](#costjson)).

### `generation/command.json`

The exact agent CLI arguments: the model, isolation flags, and provider
overrides. No credential values. The wall-time limit is enforced by the
container, not passed to the CLI.

### `generation/version.txt`

The selected CLI's `--version` output, run inside the container.

### `generation/final.txt`

The agent's final message. It may be empty when generation fails or times out.

### `generation/result.json`

Normalized generation metadata.

| Field | Meaning |
|---|---|
| `status` | `completed`, `failed`, or `timeout` |
| `exit_code` | Agent process exit code |
| `duration_seconds` | Agent process wall time |
| `timed_out` | Whether the harness timeout terminated it |
| `turn_completed`, `turn_failed` | Terminal event flags parsed from the trace |
| `errors` | Structured errors extracted from the trace |
| `unparsed_trace_lines` | Lines that were not valid JSON |
| `usage` | Token counts with one meaning for every harness, or null |
| `harness`, `provider`, `model`, `harness_version`, `limit` | Which CLI, model, and stopping limit ran the turn |

`usage` has the same fields for every harness:

| Field | Meaning |
|---|---|
| `input_tokens` | Every prompt token, read from cache or not |
| `cached_input_tokens` | Prompt tokens read from cache |
| `output_tokens` | Every generated token, reasoning included |
| `reasoning_tokens` | Reasoning tokens, or null when the CLI does not report them |
| `raw_usage` | The CLI's own usage object. OpenCode reports usage per step, so this is `{"steps": [...]}` |

Each CLI counts tokens differently. Claude Code and OpenCode leave cached prompt
tokens out of their input count. OpenCode leaves reasoning out of its output
count. Each adapter adds them back.

### Agent logs

| File | Contents |
|---|---|
| `stderr.log` | Agent CLI standard error; often empty on success |
| `setup.log` | Generation-container creation, repository reset, test visibility, and initial snapshot diagnostics |
| `launch.log` | Agent launch and setup diagnostics |
| `capture.log` | Final snapshot, workspace diff, and generated-file copy diagnostics |

Agent stdout goes to `trace.jsonl`, so `launch.log` is not the transcript. File
transfers and snapshots are normally silent. Agent output is redacted before it
is written on the host, even when a credential is split across output chunks.

### Workspace preparation inputs

`generation/workspace.json`, and the same file in each evaluation directory,
records how the workspace was prepared: the repository path, generated
directory, test visibility, and test globs. It holds no private patches or
credentials.

### `generation/baseline.txt`

The Git commit made just before generation. It reflects the test-visibility
setting and the empty generated-test directory. The final workspace diff starts
from it.

### `generation/before.json` and `generation/after.json`

Snapshots of the repository's file metadata before and after generation. Each
path maps to its kind, Unix mode, size, and SHA-256. Comparing the two decides
which files are allowed and which changes are forbidden, without relying on Git.
They can be large, but they hold metadata, not file contents.

### `generation/workspace.diff`

The full Git diff from `baseline.txt` to the agent's final state, including
staged, unstaged, and untracked changes. Use it to inspect forbidden changes and
production edits.

## `submission/`

### `submission/files/`

The frozen submission. Each allowed new regular file is copied here at its
repository-relative path. Evaluation copies these exact files into fresh buggy
and golden workspaces. The directory always exists; an empty submission leaves
it empty.

### `submission/manifest.json`

What was captured, and whether the submission is compliant.

| Field | Meaning |
|---|---|
| `files` | Allowed paths mapped to SHA-256 and Unix mode |
| `forbidden_changes` | Changed paths that violated capture policy |
| `compliant` | Whether `forbidden_changes` is empty |
| `empty` | Whether no allowed files were captured |
| `sha256` | Hash of the canonical `files` mapping |

Evaluation and judging each verify the bundle once, at the start of the stage.
The check covers the manifest's hash, every file's hash, and that no file is
missing from the manifest. Any change to the frozen files fails it. Both code
versions and the judge then receive that one verified bundle.

## `ground-truth/`

`issue.md` is the SWE-bench problem statement, formatted for reading.
`fix.patch` is the exact golden patch that turns the buggy checkout into the
fixed one. Both are kept for people analyzing the run. Neither is ever inside the
generation container.

## Evaluation directories

`evaluation/buggy/`, `evaluation/golden/`, `reference-check/buggy/`, and
`reference-check/golden/` share one layout. The evaluation pair runs the
generated tests. The reference pair runs the private developer test before
generation. Golden directories also have `repair.patch`. Reference directories
also have `reference.patch`.

### `tests.json`

Normalized pytest results.

| Field | Meaning |
|---|---|
| `status` | Overall execution status |
| `exit_code` | pytest exit code |
| `collected` | Number of collected tests |
| `collection_errors` | Structured collection failures |
| `tests` | Pytest node IDs mapped to outcomes and phase records |

Each test records its outcome and each phase it reached (setup, call,
teardown), with the phase's outcome, duration, and failure details. Outcomes
keep passes, failures, skips, expected failures, unexpected passes, and setup or
teardown errors apart.

The incomplete statuses are `no_tests`, `collection_error`, `timeout`,
`runner_error`, and `infrastructure_error`. Each comes with an `error`
explanation. A failing assertion is an ordinary test failure. It does not make
the execution incomplete.

pytest runs with `--continue-on-collection-errors`. A file that fails to collect is
listed in `collection_errors`, and the other files still run. The status is
`completed` when any test ran, and `collection_error` only when collection errors
left no test to run. The report names the versions with files that failed to
collect.

### Other execution files

| File | Contents |
|---|---|
| `imports.json` | Each configured module and the file it imported from; catches an import from another installed copy |
| `runner.json` | The in-container runner's inputs: workdir, output, targets, import probes, pytest plugins, and `ignore_xfail_markers` (true for generated tests) |
| `command.json` | The pytest command (not the agent command) |
| `execution.json` | The runner's exit code, duration, and timeout flag |
| `tests.raw.json` | The runner's own `tests.json`, kept when it could not be read; `tests.json` then holds the normalized `runner_error` |
| `output.log` | Output from workspace setup, patching, pytest, and Docker |
| `repair.patch` | The exact golden source patch; golden executions only |
| `reference.patch` | The private test patch; reference executions only |

When `tests.json` reports a runner or infrastructure failure, start with
`output.log`.

## `reference-check/results.json`

The paired result of the private developer test. Its matrix has the same shape
as the one in `evaluation/results.json`. Generation starts only when it has at
least one `fail_on_buggy_pass_on_golden` entry. This proves the base commit,
repair, private test, and environment work before any money is spent on a model.

## Reevaluation archives

Running:

```sh
uv run oracle-lab evaluate output/runs/<run-id>
```

does three things:

1. It verifies the frozen manifest.
2. It moves the current `evaluation/` into `evaluation-history/<UTC timestamp>/`.
3. It evaluates the frozen tests in fresh containers.

Generation files, provenance, the runtime image, and the frozen tests stay
unchanged. Every earlier evaluation stays available for comparison.
`generation/session.log` belongs to generation, so it is not archived.

Reevaluation marks an existing `judge/judgment.json` as `stale`, because the
evidence it rated has been replaced. The stale record keeps the previous
judgment inside it. Reevaluation
never calls the judge model. Run `oracle-lab judge` to get a new LLM judgment.

## Empty, optional, and absent files

Some files are normally empty or absent:

- `generation/launch.log`, `generation/capture.log`, and often
  `generation/stderr.log` are empty when their commands succeed quietly.
- `image-build/output.log` may be short or absent when the runtime was cached.
- `generation/final.txt` may be empty after an agent failure.
- `submission/files/` is empty for an empty submission.
- `evaluation/results.json` and `report.md` are absent when the pipeline stops
  before final evaluation.

To explain a missing file, read `status.json`, the relevant `execution.json`, and
the nearest stage log.

## Agreement reports

`oracle-lab agreement` writes a directory, by default
`output/agreement/<agreement-id>/` in the current directory, holding:

- `agreement.json`: `created_at`, the `inputs` it read, every `raters` ID, and
  per stage (`judge`, `classification`) the number of targets and reviews and,
  for each question with at least one rating, its `label`, `targets`,
  `ratings` counts, `agree_share`, `majority`, `rater_pairs`,
  `pairwise_agreement`, and `alpha`. Questions include `agent_behaviors.<label>`
  for each behavior some judge listed. Each stage also has
  `items`, the majority vote over whole runs or classifications, and
  `by_harness`, which for generation judgments holds each harness's `items` and
  per-question majority votes (empty for classifications). A majority vote holds
  `correct`, `wrong`, and `disputed` item counts, `accuracy`, and the 95%
  interval as `interval_low` and `interval_high`. A share, interval, or alpha
  that cannot be computed is `null`. `suggestions` lists every behavior a rater
  suggested, with its `target` and `rater`. `missing` maps each target that some
  rater did not review to those raters; `unreviewable` maps each target that
  could not be reviewed to the reason.
- `agreement.md`: the same results as tables, with notes on reading them.

See [agreement](judging.md#agreement) for what each figure means.

## Dataset exports

`oracle-lab export <root> --out <dir>` writes every run and classification
attempt under an output root as a dataset; `--repo <owner>/<name>` uploads it to
a private Hugging Face dataset repository. Point it at the merged `agreement`
branch of the review data repository to include every rater's reviews. An upload
needs `HF_TOKEN`, read from the environment or `.env`.

```text
<dir>/
├── README.md               # dataset card; its YAML header maps tables to files
├── export-manifest.json
├── data/<table>.parquet
└── raw/
    ├── runs/<run-id>/
    └── classifications/<instance-id>/<attempt-id>/
```

Each table's columns are the fields of its row model in
`src/oracle_lab/contracts/export.py`:

- `runs`: one row per run, with its configuration, status, cost, generation
  usage, submission, paired matrix counts, and judge status.
- `tests`: each generated test's buggy and golden outcome and matrix cell.
- `judgments`: the generated-test judge's answers and justifications, or why it
  has none.
- `agent_behaviors`: each behavior the judge listed, per run, with its `title`,
  `steps`, and `justification`. `item` matches the review item key.
- `suggested_behaviors`: each behavior a rater suggested the judge missed, per
  run and rater: an existing `label`, or a new `name` and `definition`.
- `trace_steps`: the agent trace's events from `judge/trace.json`, numbered as
  the judge and raters cite them.
- `classifications`: each attempt's labels and justifications, or its error.
- `reviews`: one row per rater and rated item, with the rater's justification
  for a disagree and the hashes from its provenance.

A file that exists must validate. A run that stopped early still has a row, with
the columns of files it never wrote left null. A run or attempt that cannot be
read, or an attempt without a classification, is left out and listed under
`skipped` in `export-manifest.json` with the error. Only current reviews enter
the tables; `raw/` keeps `reviews-history/`.

`export-manifest.json` records the export time, the source root, the Oracle Lab
version (`git describe --always --dirty`), the exported run IDs and attempts,
the skipped targets, and each table's row count.

An upload creates the repository as private if it does not exist, uploads the
directory, and deletes files that an earlier export left and this one does not
hold. The repository's Git history keeps every earlier export.

## Batch artifacts

`oracle-lab batch` writes `<output>/batches/<batch-id>/` with the original
manifest, the resolved job list with its checksums, the batch status,
`summary.json`, and `report.md`. Every job config must name the same output root,
so a batch's runs are in that root's `runs/`.

The summary keeps each job's state, run-directory link, paired matrix counts,
and generation measurements. A job whose run has judge files also
records the judge's status, answer, conditional fields, model, token usage, and
duration. A run without a judge is recorded as `disabled`. A run with a judge
but no result is `missing`. Invalid, failed, timed-out, and stale judgments are
recorded as such. They never make a job with a completed evaluation count as
unfinished on `--resume`.

`--resume` reruns every unfinished job. It also reruns a finished job whose
agent turn ended `failed`: a provider outage, exhausted credits, or a rejected
request. A timeout, or a completed turn that wrote no tests, is a result and is
not rerun. Before the rerun, the old run moves from `runs/` to the batch's
`superseded/<run-id>/`, unchanged, and the job's `superseded_runs` lists where
it went. Each resume reruns a job at most once. `summary.json` counts the
replaced runs in `superseded_runs`, and their spend in `superseded_cost_usd`,
apart from `total_cost_usd`.

The Markdown job table shows each run ID as plain text beside the linked
instance name. You can then find the run under `<output>/runs/<run-id>` without following
a link. A job that failed before creating a run shows `—`.

`summary.json` distinguishes three denominators:

- `attempted`: jobs that started;
- `completed_evaluations`: jobs whose buggy and golden executions both completed;
- `judge.valid_judgments`: jobs with a normalized `completed` judgment.

`matrix_detection_rate` is the share of completed evaluations that are compliant
and have a fail-on-buggy/pass-on-golden result. A non-compliant submission stays
in the denominator and counts as not detected, because editing files outside the
generated directory is an agent failure. Runs without two completed evaluations
are left out, including runs that stopped before generation.

`judge_triggers_bug_rate` is the share of valid judgments whose `closest_test`
answer says a test triggers the bug: `checks_correct_behavior`,
`checks_other_behavior`, `checks_buggy_behavior`, or `triggers_unchecked`. The
two rates answer different questions, so they are reported separately.

The `judge` object has status counts, label counts for each field, and these
cross-tabulations:

- matrix detection by the `closest_test` answer;
- the `closest_test` answer by the presence or absence of each matrix cell.

Each job record has its run's `cost_status` and `cost_usd` from `cost.json`. A
run that failed after generation started has them too. `total_cost_usd` sums
every job with a cost, and `costed_runs` counts those jobs. The total is `null`
when no job has a cost.

The Markdown report shows a short per-run comparison and the label count tables.
The full cross-tabulations are only in `summary.json`.

