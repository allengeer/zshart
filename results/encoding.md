# V3 paired request replay

macOS 27.4, Zsh 5.9, MLX LM 0.32.2. Frozen weights SHA-256 `7b47746e66d18f83c2b4a27de3d7306cf33b5adeeaa2a07ebbbc7185728de1c5`.

First 3 cases per family in frozen file order plus eight synthetic edge cases. Direct local MLX with greedy decoding, one warm-up, alternating order and a 20-second deadline. No model output executed. Excludes GPUPipeline and interactive routing.

| Subset | Encoding | Exact | Parseable | Missing literal | Timeouts | Median ms | p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|
| Native | argv-v1 | 38/120 | 119 | — | 0 | 203.1 | 363.5 |
| Native | text-v1 | 50/120 | 119 | — | 0 | 197.7 | 311.2 |
| Edge | argv-v1 | 6/8 | 8 | 2/6 | 0 | 201.6 | 281.9 |
| Edge | text-v1 | 5/8 | 8 | 2/6 | 0 | 152.2 | 351.9 |

Exact compares parsed argv. Parseable checks basic single-line syntax only. Missing literal counts the six edge cases with an explicit expected operand. Neither metric tests safe execution.

| Family | Both correct | Array only | Text only | Neither |
|---|---:|---:|---:|---:|
| 0 | 2 | 1 | 0 | 0 |
| 1 | 2 | 0 | 1 | 0 |
| 2 | 0 | 1 | 0 | 2 |
| 3 | 2 | 1 | 0 | 0 |
| 4 | 2 | 1 | 0 | 0 |
| 5 | 0 | 0 | 0 | 3 |
| 6 | 0 | 0 | 0 | 3 |
| 7 | 0 | 0 | 0 | 3 |
| 8 | 0 | 0 | 0 | 3 |
| 9 | 0 | 1 | 2 | 0 |
| 10 | 0 | 0 | 0 | 3 |
| 11 | 0 | 0 | 0 | 3 |
| 12 | 0 | 0 | 0 | 3 |
| 13 | 3 | 0 | 0 | 0 |
| 14 | 0 | 0 | 1 | 2 |
| 15 | 3 | 0 | 0 | 0 |
| 16 | 0 | 0 | 0 | 3 |
| 17 | 2 | 0 | 0 | 1 |
| 18 | 0 | 0 | 2 | 1 |
| 19 | 0 | 0 | 2 | 1 |
| 20 | 0 | 0 | 0 | 3 |
| 21 | 0 | 0 | 1 | 2 |
| 22 | 2 | 0 | 1 | 0 |
| 23 | 0 | 0 | 1 | 2 |
| 24 | 1 | 0 | 1 | 1 |
| 25 | 0 | 0 | 0 | 3 |
| 26 | 0 | 0 | 0 | 3 |
| 27 | 3 | 0 | 0 | 0 |
| 28 | 3 | 0 | 0 | 0 |
| 29 | 0 | 0 | 2 | 1 |
| 30 | 1 | 0 | 2 | 0 |
| 31 | 0 | 0 | 0 | 3 |
| 32 | 1 | 0 | 1 | 1 |
| 33 | 0 | 0 | 0 | 3 |
| 34 | 0 | 0 | 0 | 3 |
| 35 | 0 | 0 | 0 | 3 |
| 36 | 3 | 0 | 0 | 0 |
| 37 | 3 | 0 | 0 | 0 |
| 38 | 0 | 0 | 0 | 3 |
| 39 | 0 | 0 | 0 | 3 |
| edge | 5 | 1 | 0 | 2 |
| All | 38 | 6 | 17 | 67 |
