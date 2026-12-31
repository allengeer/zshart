# Fallback routing comparison

Twelve synthetic requests replayed in both arms with fixed replies, failures and consent choices. No models contacted or commands executed. Correct means exact reference text accepted by policy. Unanswered includes consent cancellation. Latency measures mock routing overhead only, excluding policy checks.

| Arm | Correct | Wrong | Policy refusals | Unanswered | Inference calls | p50 µs | p95 µs |
|---|---:|---:|---:|---:|---:|---:|---:|
| Primary only | 1 | 1 | 2 | 8 | 12 | 10.7 | 22.2 |
| Consented fallback | 5 | 2 | 3 | 2 | 19 | 28.8 | 60.7 |

A wrong but well-formed reply stays with the primary. The backup may also give a wrong or unsupported reply. These fixtures test dispatch decisions, not provider quality. Reproduce with `.venv/bin/python fallback_benchmark.py`.
