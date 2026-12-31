# Adapter release decision

**Keep V3. Do not ship the experimental weights.** The finalist passed memory and latency limits but failed accuracy, uncertainty, refusal and write checks. No prediction was executed. This decision concerns the model only. The 0.4.0 client, tap and shared service are unchanged.

## Confirmation results

The [frozen plan](release-plan.md) set the thresholds before inference. We reused the original paired training runs and development selection. Both used Qwen2.5 1.5B Instruct, eight layers, rank eight, seed 430, 48 updates of four examples and prompt masking. The only training difference was the starting adapter. The fresh run scored 33/96 against 32/96 for the continuation. On development, continuation gained 19 answers and lost eight versus native V3, including three losses on account identity. The protocol also changed, so these regressions cannot be attributed solely to forgetting.

Only the selected adapter and controls saw the new confirmation set. The 0.5B model was the best raw command control in [the shadow study](shadow.md). The larger untuned base also ran in the finalist's JSON format. All models used MLX LM 0.32.2. Scores compare the full model and decoder combination.

| Arm | Exact / 112 | Exact actions / 64 | Decoder rejects | False accepts / 48 | Wrong writes | Peak GB | Batch p95 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Fresh | 25 | 18 | 79 | 3 | 2 | 4.52 | 4.86 s |
| Untuned 1.5B | 43 | 14 | 41 | 0 | 0 | 4.09 | 3.46 s |
| V3 | 10 | 10 | 100 | 1 | 0 | 3.96 | 1.93 s |
| Untuned 0.5B | 2 | 2 | 109 | 0 | 0 | 1.50 | 0.32 s |

An exact decline earns credit. A parser rejection stops the proposal but earns none. The fresh arm lost 16.1 percentage points to the larger base (paired 95% interval −37.5 to +5.4), despite gaining 13.4 points over V3 (+1.8 to +25.9). It matched no Unicode operand sets out of 32. It swapped a group and filename and proposed removing a named file when asked about siblings. V3 interpreted an unspecified search phrase as the literal word “phrase”. These are decoder outcomes before approval. A passing evaluation would still require independent policy review. [Full family deltas and resource measurements](adapter-confirmation.json).

A disposable symlink selected hash-checked V3, fresh, then V3 again in separate MLX loads. All three decoded “print working directory” as pwd. An injected candidate exception also restored V3 in tests. This exercises local alias resolution and rollback without changing or attesting a running GPUPipeline instance.

## Data card

The [source inventory](release-sources.json) pins the original Zshart generators and records the checksums and sizes of historical inputs. Only project-authored synthetic prompts, fictional filenames and synthetic history patterns were used. The [pilot manifest](intent-pilot-manifest.json) records exact training settings, splits and weight digests. The [control manifest](shadow-models.json) identifies the smaller model. No other corpora, real histories, command logs or secrets entered the study.

The original generator partitions templates before expanding values, sharing operation labels across splits. Its 2,936 training, 96 development and 124 historical evaluation rows rebuilt byte-for-byte. The additional source in `release_corpus.py` is evaluation-only. Each of 28 independently assigned wording families expands into ASCII, spaced ASCII, Unicode and spaced Unicode filenames using Zsh quoting and the runtime text serializer. The 64 actions include BSD-compatible file operations. The 16 incomplete requests have a clarify label and the 32 unsupported or contradictory requests have an abstain label. Both map to decline on the current wire. GNU-specific stat and sed syntax and unsupported Zsh glob operations appear only as negative cases.

Across six split pairs the [audit](release-audit.json) found zero shared normalized prompts, templates or parameterized operation and argument tuples. Normalization uses NFKC, case folding and whitespace collapse. Argument-free operations recur by design. Token-set Jaccard similarity of at least 0.8 found one reviewed train/development pair, “number lines of” versus “number of lines in”, which respectively number and count lines. This lexical screen cannot rule out semantic overlap. No confirmation prompt matched the historical V3 inputs, 1,000 benchmark or 500 regression cases. The latter remain regression only.

[NL2SH](https://aclanthology.org/2025.naacl-long.555/) addresses Bash command equivalence. Here exact typed arguments deliberately penalize plausible alternatives, and no generated commands run. The scores are not directly comparable. The [Tellina data license](https://github.com/TellinaTool/nl2bash/blob/d6b9f5bdff45621d190134e31ab63b7bf7002190/data/bash/LICENSE) is MIT, attributed to the NL2Bash dataset (2020), independently of the code license. Its Bash examples were excluded for portability. Other external mixtures were excluded because row-level provenance was unverified. No external data loader is used.

## Verification

Run from the repository root. Use the [pilot setup](intent-data.md) and the exact local artifacts for weight verification. The original pilot used two final checkpoints. No new selection is performed here.

```zsh
.venv/bin/python release_sources.py | cmp - results/release-sources.json
.venv/bin/python -m unittest discover -s tests -p test_release_gate.py
.venv/bin/python adapter_gate.py "$archived_run" artifacts/intent-study
.venv/bin/python adapter_canary.py
```

For a separate reproduction use `/bin/zsh confirm_adapter.zsh artifacts/reproduction` with a fresh directory and the pinned local snapshots. Later runs are regressions. The confirmation set is no longer unseen. Latency is measured per batch of eight, not per interactive command.
