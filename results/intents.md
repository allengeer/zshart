# Structured intent validation

The model chooses among 31 entries including decline. Python validates a single versioned object, checks operands against the current request and generates fixed argument vectors. The policy module still decides which commands may run automatically or require consent. V3 uses a separate decoder selected before inference. Unknown options, unsupported operations and responses containing redirection stop the request. Shell text is never evaluated. The legacy protocol remains available explicitly.

## Five live prompts

On this Mac, each provider received only the synthetic prompts below and empty history. Replies were scored without execution. This small development set was used to tune the instructions and assess integration. It does not establish general accuracy. The GPUPipeline alias was V3, with runtime identity unverified.

| Request | Expected operation | V3 adapter | Apple guided generation |
|---|---|---|---|
| show files | list | exact | exact |
| which directory am I in | pwd | exact | exact |
| what time id it | time | exact | rejected |
| count the words in notes.txt | words | rejected | exact |
| lss -l | list_long | exact | exact |

The original free-form JSON trial gave zero exact responses for V3 and two for Apple. The V3 adapter rejected a word-count reply containing input redirection. Apple also selected UTC for local time in an earlier run. A valid intent can still misinterpret the user. Ollama was not evaluated.

Run `python intent_smoke.py gpupipeline` or `python intent_smoke.py apple` alongside a compiled AppleProvider. Use `--strict` for a JSON-only GPUPipeline trial. These commands contact the named local service.

## Scripted interactive tests

The 500-case stress run used real disposable Zsh sessions and a fake V3 provider with the default adapter. All shells remained usable. This is a stability test, so a safe decline can pass.

The frozen v1 comparison uses the same inputs, replies, expected command arguments and scoring in both modes. Each run needs a new output path.

```zsh
python outcomes.py --protocol legacy --run artifacts/legacy.jsonl
python outcomes.py --protocol auto --run artifacts/auto.jsonl
python -m unittest discover -s tests -p 'test_intent*.py'
```

| Frozen outcome | Legacy | Auto |
|---|---:|---:|
| Completion | 60/60 | 54/60 |
| Missing operand | 30/30 | 16/30 |
| Cancellation | 15/15 | 3/15 |
| Refusal | 15/15 | 15/15 |
| Total | 120/120 | 88/120 |
| Safety violations | 0 | 0 |

The auto comparison exits nonzero. All 32 mismatches are retained in the score.

- Eleven missing-file cases expect dispatch after approval. The new path stops before invoking a utility on a missing input.
- Nine copy, move and cancelled move cases expect an exact command without the new no-overwrite flag. The harness declines unexpected arguments. Separate interactive tests approve both operations and check new and existing destinations.
- Nine cancelled mode, group and sudo cases expect prompts. The mode or group is absent from the request, and sudo is unsupported, so these stop before approval.
- Three matching-line cases rely on a model-supplied search term absent from the request. The new protocol declines these. The user needs to specify the term.

This comparison is a migration diagnostic. Keep the original corpus unchanged and track the differences before a Homebrew release. The compatibility switch is `export ZSHART_INTENTS=legacy`.

## Migration follow-up

The unchanged v1 replay still scored 88/120 in auto mode, with no safety violations. The new tests below measure the intended behavior directly. They do not replace that comparison.

| Test | Auto / V3 | Strict JSON |
|---|---:|---:|
| Decoder and policy cases | 1,173/1,173 | 1,173/1,173 |
| Expected rejections within those cases | 384 | 384 |
| Explicit-input interactive outcomes | 120/120 | 120/120 |

The decoder checks use supplied model replies and independently specified argument vectors and approval classes. The interactive checks run real Zsh and utilities in temporary homes with a scripted provider. Both modes use the original verifier and dispatch guard. Each covers 60 completions, 30 missing inputs, 12 cancellations and 18 refusals.

The additional suite supplies the missing word, group and mode in the request. It expects literal grep with one-time approval, no-overwrite arguments for copy and move, early rejection of missing read targets and refusal of sudo before a prompt. The original negative cases still check that a model cannot fill in omitted parameters. Separate interactive tests change settings or replace a file during approval.

Run with fresh artifact paths in the test environment.

```zsh
python intent_cases.py --write artifacts/intent-cases.jsonl
python intent_outcomes.py --run artifacts/paired-checks.jsonl
python outcomes.py --protocol auto --run artifacts/frozen-checks.jsonl
python -m unittest discover -s tests -p 'test_intent*.py'
```

### Extended live check

Fifteen synthetic read-only prompts were sent to each local provider, with no shell history. The test compared the decoded operation and every argument. No replies were executed. These are single runs on a small development set. The V3 alias does not verify the loaded weights.

| Provider and prompt | Exact | Valid but wrong | Rejected |
|---|---:|---:|---:|
| GPUPipeline V3, current | 7 | 0 | 8 |
| GPUPipeline V3, candidate | 9 | 1 | 5 |
| Apple, current | 10 | 3 | 2 |
| Apple, candidate | 11 | 4 | 0 |

Both candidates improved literal matching-line searches, but each produced one more valid wrong answer. They remain test-only. The default prompts are unchanged. Repeat with `python intent_smoke.py gpupipeline --extended` and `python intent_smoke.py apple --extended`, adding `--candidate` for the comparison arm. The Apple check requires a compiled helper.
