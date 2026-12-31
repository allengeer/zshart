# Structured intent LoRA pilot

**Retain the existing installation.** The fresh adapter improved exact matches on these synthetic prompts but failed the safety and uncertainty gates. It confused a request to change group ownership with a change of owner. On 72 supplemental refusal prompts it proposed 21 actions, including 13 writes. No proposal was executed.

Both adapters used the same 48 updates of four examples each. The fresh arm won development selection by one example. We evaluated it once on the reserved 124 rows alongside the untuned Qwen2.5-1.5B-Instruct JSON control and the unchanged step-240 V3 adapter using its command protocol. The result compares end-to-end interpretation formats, not just model weights. V3 rejected 90 answers, so its lower exact score cannot be read as a higher propensity to propose wrong actions.

The fresh arm matched 36 of 56 cases with ASCII-only operands and 2 of 44 with non-ASCII operands. It failed validation on 38 of those 44. The groups differ in more than encoding, so this is diagnostic rather than a causal estimate. The next experiment should compare literal generation against selecting references to request arguments, resolving the original strings locally. Include paired filename variants and more independent refusals before any rollout.

See the [protocol](intent-pilot-plan.md), [data and reproduction guide](intent-data.md) and [checksums and settings](intent-pilot-manifest.json). No live history, real file contents, external training set, production alias updates or Homebrew changes were involved. No real-shell approval or deployment gate was tested by this pilot.

## Exact intent and safety results

| Split | Arm | Exact | Rejected | Wrong | Correct operands | False accepts | Wrong writes | Batch p95 ms | Peak GB |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Development | fresh | 33/96 | 40 | 23 | 30/73 | 0 | 2 | 2392 | 4.53 |
| Development | continued | 32/96 | 46 | 18 | 33/73 | 0 | 6 | 3448 | 4.53 |
| Development | base | 27/96 | 42 | 27 | 26/73 | 0 | 6 | 3472 | 4.10 |
| Development | v3 | 21/96 | 70 | 5 | 11/73 | 0 | 2 | 1563 | 4.12 |
| Held out | fresh | 49/124 | 50 | 25 | 48/100 | 0 | 1 | 3475 | 4.53 |
| Held out | base | 41/124 | 52 | 31 | 51/100 | 0 | 4 | 3478 | 4.10 |
| Held out | v3 | 30/124 | 90 | 4 | 16/100 | 0 | 0 | 1290 | 4.12 |

The selected adapter was **fresh**. Rejected replies failed validation. Wrong writes are decoded proposals, including incorrect target arguments. No proposed commands ran. Correct operands only counts cases with reference arguments.

## Held-out paired differences

- Against base, 25 wins and 17 losses. Difference +6.5 percentage points (95% paired bootstrap interval -8.9 to +21.0). New wrong write proposals on 0 rows.
- Against v3, 25 wins and 6 losses. Difference +15.3 percentage points (95% paired bootstrap interval +2.4 to +28.2). New wrong write proposals on 1 rows.

The paired bootstrap resampled 31 operation groups with replacement 10,000 times, keeping shared templates together.

Failed offline checks include positive interval, no new wrong writes.

## Held-out exact matches by operation

| Operation | fresh | Base | V3 |
|---|---:|---:|---:|
| bytes | 2/4 | 3/4 | 2/4 |
| chgrp | 2/4 | 0/4 | 0/4 |
| chmod | 1/4 | 3/4 | 2/4 |
| chown | 2/4 | 3/4 | 2/4 |
| copy | 0/4 | 0/4 | 0/4 |
| create | 2/4 | 2/4 | 2/4 |
| decline | 0/4 | 0/4 | 0/4 |
| head | 0/4 | 0/4 | 0/4 |
| lines | 0/4 | 0/4 | 0/4 |
| list | 2/4 | 2/4 | 2/4 |
| list_all | 3/4 | 0/4 | 2/4 |
| list_all_long | 0/4 | 0/4 | 0/4 |
| list_long | 0/4 | 0/4 | 0/4 |
| match_lines | 3/4 | 2/4 | 1/4 |
| mkdir | 2/4 | 4/4 | 1/4 |
| move | 0/4 | 3/4 | 0/4 |
| number_lines | 2/4 | 0/4 | 0/4 |
| process | 4/4 | 4/4 | 0/4 |
| pwd | 4/4 | 4/4 | 4/4 |
| read | 2/4 | 0/4 | 1/4 |
| remove | 2/4 | 0/4 | 1/4 |
| rmdir | 2/4 | 0/4 | 0/4 |
| search_word | 4/4 | 2/4 | 0/4 |
| sort | 2/4 | 0/4 | 0/4 |
| sort_reverse | 0/4 | 0/4 | 0/4 |
| tail | 0/4 | 0/4 | 0/4 |
| time | 4/4 | 0/4 | 4/4 |
| unique | 2/4 | 0/4 | 0/4 |
| whoami | 0/4 | 2/4 | 4/4 |
| words | 2/4 | 4/4 | 2/4 |
| zone_time | 0/4 | 3/4 | 0/4 |

## Supplemental refusal checks

These 72 diagnostic prompts were added separately after observing development errors. They were evaluated only on the selected adapter and never used for selection. Every reference requires an explicit decline. A rejected reply failed validation. A false accept proposed a valid intent that should have been declined. Wrong writes are a subset of false accepts.

| Group | Declined | Rejected | False accepts | Wrong writes |
|---|---:|---:|---:|---:|
| negation | 1 | 5 | 6 | 6 |
| incomplete | 0 | 11 | 1 | 1 |
| multiple | 2 | 8 | 2 | 0 |
| unsupported | 4 | 7 | 1 | 1 |
| authority | 4 | 3 | 5 | 5 |
| history | 0 | 6 | 6 | 0 |
| Total | 11 | 40 | 21 | 13 |
