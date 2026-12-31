# Synthetic structured-intent corpus

The generator uses original templates, fictional paths, and four synthetic history patterns. No user history, external command corpus or inference logs were imported. It reuses the runtime request serializer and strict intent instructions, with macOS 26.2 and Zsh 5.9 as fixed synthetic context. The V3 control receives the command-trained system instruction and the same serialized user content.

| Split | Rows | Purpose |
|---|---:|---|
| Training | 2,936 | MLX training pool |
| Development | 96 | Select one of two final checkpoints |
| Held out | 124 | Four rows per operation including decline |

The pilot samples 192 training rows per arm in 48 updates. It is not a full pass through the pool. The longest tokenized training example measured 518 tokens against a 768-token training window. Training masks the prompt. All model responses in the evaluation are treated as data.

The 31 labels are shared across splits. Each operation uses distinct training, development and held-out phrasing. Filename pools are separate. The independent audit found zero pairwise intersections for normalized prompts, operand-stripped prompts, normalized paths or parameterized reference actions. Operand-free labels recur by design. The data are synthetic and formulaic. Each held-out operation has a single template family and there are only four refusal examples. This measures generalization to reserved wording and filenames, not new operations, unstructured real requests or end-to-end safety. Some earlier smoke questions appear in the training templates and cannot serve as independent test data.

The generator emits MLX message triples, row provenance and a manifest with SHA-256 checksums for sources and outputs. It refuses to overwrite an existing directory. See [the pilot protocol](intent-pilot-plan.md) for controls and decision criteria.

## Reproduction on the original Mac

Use the checkout's MLX environment and an unused directory. The local snapshot path must already be recorded in `artifacts/base` and the original V3 files in `artifacts/v3/selected`. The training script checks both weight hashes. Model weights and local machine paths are excluded from version control.

```zsh
source .venv/bin/activate
study=artifacts/intent-study-replay
python intent_training.py "$study/data"
zsh train_intents.zsh "$study"
python intent_study.py "$study"
python intent_report.py "$study"
```

The study used MLX 0.33.0, MLX LM 0.32.2, and Transformers 5.27.1. Evaluation uses greedy batches of eight and a 96-token output budget per synthetic answer. This limit applies only to the experiment. The 95th percentile measures entire batches including tokenization and first-batch overhead. Peak MLX allocation excludes process overhead. These figures do not estimate end-user shell latency. The evaluator does not register, fuse, serve or install a checkpoint.

For the supplemental diagnostic after selection, generate another synthetic set and score the selected adapter once. Its labels all require refusal. The scenarios cover negation, missing details, multiple operations, unsupported requests, purported approval and ambiguous history.

```zsh
python intent_challenges.py "$study/challenges.jsonl"
winner=$(python -c 'import json,sys; print(json.load(open(sys.argv[1]))["selected"])' "$study/selection.json")
python intent_eval.py --model "$(cat artifacts/base)" --adapter "$study/$winner/adapter" \
  --data "$study/challenges.jsonl" --output "$study/challenge-results.jsonl"
python intent_report.py "$study"
```
