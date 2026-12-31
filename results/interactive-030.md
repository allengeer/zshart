# Interactive validation for 0.3.0

Real interactive Zsh sessions used disposable homes and scripted local provider replies. These checks measure shell behavior. Live model quality and latency remain unverified.

| Suite | Observed result |
|---|---|
| Frozen task outcomes | 60 completed, 30 missing-input cases, 15 cancellations, 15 refusals, all as expected |
| Command matching | 48 of 48 exact executable and operand matches |
| Stress run | 500 cases, 320 simulated inferences, 238 cancellations, zero failures |
| Dedicated regression suite | 21 cases covering history filtering, reloads, disable across shells and stale approvals |

The first stress run classified an unfinished quote as a provider outage. Changing the diagnostic to a malformed-output decline resolved the failure with the same stress checks.

## Preview and plan checks

Typing and native command handling produced zero provider calls in the widget checks. Editing and previewing again produced two previews and one execution. Cancellation and interruption preserved the original buffer and cursor. The widget checks are separate from the frozen outcome set.

The workflow tests exercised dependent steps, revision, cancellation, timeout, interruption, changed targets, disable from a second shell and unsupported extraction. Approval checks compare file and parent metadata again before acting. They cannot exclude a filesystem change between that comparison and execution.

## Reproduction

Run from the repository with the test environment active. Use an unused path for the outcomes log.

```zsh
python -m unittest discover -s tests
python tests/stress_zsh.py
python outcomes.py --run artifacts/outcomes-new.jsonl
python fallback_benchmark.py
```
