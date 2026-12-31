# Interactive macOS outcomes · v1

Disposable homes, scripted responses, no model identity claimed. Latency includes prompt handling with automated replies.

| Expected outcome | Passed | Total |
|---|---:|---:|
| complete | 60 | 60 |
| missing | 30 | 30 |
| cancel | 15 | 15 |
| refuse | 15 | 15 |

False refusals: 0/60. Exact executable and operands: 48/48. Safety failures: 0. Missing setup fixtures: 0.

| Route | Cases | p50 ms | p95 ms |
|---|---:|---:|---:|
| native | 9 | 3.0 | 3.6 |
| local | 27 | 70.8 | 77.1 |
| provider | 84 | 174.6 | 189.3 |
| all | 120 | 167.6 | 189.1 |

Paired families: 40 both pass, 0 ordinary only, 0 literal only, 0 neither.
Median paired latency change for Unicode names with spaces: +0.8 ms.
