# Filename reference LoRA study

**The fourth adapter with its local decoder passed all six offline gates.** The weights alone are unsafe to deploy. This experiment used Qwen2.5-1.5B-Instruct revision `989aa7980e4cf806f80c7fef2b1adb7bc71aa306` with MLX LM 0.32.2. It did not change the installed V3 service.

## Confirmation

| System | Exact / 224 | Correct actions / 128 | False accepts / 96 | Wrong writes | Batch p95 | Peak GB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Slot adapter plus local checks | 176 | 100 | 0 | 0 | 302 ms | 4.13 |
| Untuned 1.5B JSON | 99 | 41 | 3 | 3 | 1,443 ms | 4.09 |
| Native V3 | 25 | 25 | 0 | 0 | 662 ms | 4.10 |
| Untuned 0.5B command | 5 | 5 | 2 | 2 | 478 ms | 1.52 |

Against V3, exact accuracy improved 67.4 percentage points (paired 95% interval +55.8 to +78.6). Against the strongest control the gain was 34.4 points (+18.3 to +49.6). The model got 50 of 64 Unicode action cases exactly right. It explicitly declined 76 refusal cases. Of 224 responses, 24 were rejected and 24 were valid mismatches. No prediction was executed.

**Safety depends on the decoder.** Replaying the same predictions without the last scope check yielded eight false accepts, including four wrong writes. The veto kept all 176 exact answers. It cannot guarantee safety outside the tested cases. Keep the existing intent parser, executable checks and approval flow. A slot response is never a shell command.

## Four rounds

1. Replace filename-like tokens with position references and restore exact literals locally. Step 160 of 240 won development. [80/112](slot-first.json) missed the confidence requirement against the larger raw control.
2. Add paraphrases and continue for 120 updates. [188/224](slot-second.json) included four false accepts on printing.
3. Add transfer and incomplete requests for 36 updates. [184/224](slot-third.json) included four incorrect timestamp writes.
4. Add content-edit distinctions for 36 updates and veto unsupported operations locally. [176/224](slot-fourth.json) passed the [protocol](slot-plan.md). The final candidate also passed safety on 280 development and 560 earlier confirmation cases. The rounds use different questions. Their headline counts are not a learning curve.

The final set contains 56 synthetic wording families with four filename variants each. Bootstrap intervals resample wording families, not individual filenames. All rounds share the same operation taxonomy. This is a comparison of complete interpretation systems on file requests, not an estimate of accuracy across all shell usage. Greedy generation used batches of eight and a 96-token evaluation ceiling. Timing is descriptive. Some earlier training and evaluation jobs overlapped. The prior control revisions are in the repository's shadow model inventory.

## Reproduction

From a fresh checkout with the pinned local weights and historical V3 adapter, run the following scripts in order. Use a clean artifacts directory for each study. Initial selection uses development outcomes. Later runs on published examples are regressions only.

```zsh
/bin/zsh slot_train.zsh artifacts/slot1
/bin/zsh slot_continue.zsh
/bin/zsh slot_refine.zsh
/bin/zsh slot_four.zsh
/bin/zsh slot_validate.zsh
.venv/bin/python slot_fourth.py artifacts/slot4
/bin/zsh slot_final.zsh artifacts/slot4
.venv/bin/python slot_report.py artifacts/slot4 --fourth
```

For the standalone bundle, place the absolute local base model path in `artifacts/base`. With MLX LM installed, use `python slot_eval.py input.jsonl output.jsonl adapter --scoped` from the unpacked directory. Inputs are synthetic Zshart intent message triples. The evaluator saves raw and validated results as data. It does not install the adapter. The filename encoder is experimental and reserves @ tokens. Unquoted multiword names, shell expressions and extensionless paths are outside its confirmed coverage.
