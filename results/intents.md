# Structured intent validation

The model chooses among 30 entries including decline. Python validates a single versioned object, checks operands against the current request and generates fixed argument vectors. The policy module still decides which commands may run automatically or require consent. V3 uses a separate decoder selected before inference. Unknown options, unsupported operations and responses containing redirection stop the request. Shell text is never evaluated. The legacy protocol remains available explicitly.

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
