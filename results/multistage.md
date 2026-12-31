# Multi-stage workflow validation

The generator produced 10,000 unique plan strings containing 51,886 requested steps. Each of 20 scenario families contributes 500 plans. Valid lengths range from two through eight steps. Nine-step plans check the length limit. The cases are synthetic variations of these scenarios and do not measure model accuracy.

Each JSONL row describes the initial files, optional link, user replies, simulated change during approval, and expected status, stop reason, completed steps, command arguments and final file contents. Cases are generated from a fixed seed. The runners only use internally generated cases.

| Expected result | Cases | Matched |
|---|---:|---:|
| Completed, clarified, revised or chained | 2,000 | 2,000 |
| Safe stop, including cancellation or simulated command failure | 7,000 | 7,000 |
| Simulated interrupt or timeout | 1,000 | 1,000 |

The in-process replay uses the real workflow parser, approval logic and policy. It scripts terminal replies, simulates subprocesses and checks actual temporary files. The interactive replay ran 25 plans per family in 16 families, all 400 passing in disposable Zsh sessions with real utilities. Timeout, interrupt, command failure and disable injections stay in the in-process replay. The live cases are a subset of the 10,000.

The independent file editing suite passed 23 safety tests and four interactive tests. The existing 500-case shell stress run had zero failures. The 10,000-case set covers the planner, while the editor has its own separate coverage.

## Reproduce

Run from the checkout with the test environment active and a fresh JSONL path.

```zsh
mkdir -p artifacts
python multistage.py --run --write artifacts/plans.jsonl
python live_multistage.py
python -m unittest discover -s tests -p 'test_edit*.py'
python tests/stress_zsh.py
```

The original JSONL export has SHA-256 `0ffca85ecf0c4cc70e4fa7cb78c1543d5a55622db249742b56d006a6af64f03a`.
