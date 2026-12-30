# External training comparison

Both runs used Qwen2.5-1.5B-Instruct with a rank-8 adapter on the last eight layers. The continuation loaded V3 adapter weights. The fresh run initialized a new adapter. Both reset Adam and used the same seed (1042), data order, prompt masking, batch size (8), learning rate (0.00002) and final step (174). Each ran one complete epoch. V3 is an unchanged historical control, with new external predictions.

The shared training set includes 871 [Tellina](https://github.com/TellinaTool/nl2bash/tree/master/data/bash) records, 49 [AnishJoshi](https://huggingface.co/datasets/AnishJoshi/nl2bash-custom) records, 8 [Kindext](https://huggingface.co/datasets/BelugaDataSetCoder/KindextThinkDataSet) records and 464 Zsh examples. The latter come from the prior V3 training pool. External filtering removed duplicate prompts and answers, restricted utilities and capped repeated patterns. Related tasks may remain. External responses were treated as inert text.

Training SHA-256 `4c82a5bbb7f8e5954b9ecd258db31f4397ba3844f8644467e145783f064e288b`

| Model | Native / 1,000 | Validation / 114 | External / 96 | Native errors | Warm median ms | Warm p95 ms |
|---|---:|---:|---:|---:|---:|---:|
| v3 | 356 | 17 | 2 | 0 | 354.3 | 677.8 |
| from-v3 | 325 | 17 | 6 | 0 | 125.5 | 316.8 |
| fresh | 336 | 17 | 6 | 0 | 180.6 | 487.4 |

On the native set, 254 predictions matched for both, 71 only for continuation and 82 only for fresh. Both missed 593.

Interactive macOS Zsh captures GPUPipeline predictions without executing commands. Native reference matching compares parsed arguments for 40 templates with 25 paths each. The persistent helper excludes approval and normal Python startup overhead. Timings depend on host load. Validation and external scores require exact command text after trimming outer whitespace. Equivalent answers may miss. The external set contains 96 Tellina examples from held-out groups of utilities and flags. It was excluded from training and loss monitoring. The validation set was used for monitoring. None of these measures establishes execution safety.

## Validation matches out of six

| Topic | V3 | From V3 | Fresh |
|---|---:|---:|---:|
| awk | 5 | 4 | 4 |
| cat | 0 | 0 | 0 |
| cd | 0 | 0 | 0 |
| chgrp | 0 | 0 | 0 |
| chmod | 0 | 4 | 5 |
| chown | 0 | 0 | 0 |
| curl | 0 | 0 | 0 |
| echo | 2 | 0 | 1 |
| jq | 0 | 0 | 0 |
| ls | 0 | 0 | 0 |
| mv | 0 | 0 | 0 |
| open | 0 | 0 | 0 |
| pip | 1 | 2 | 2 |
| python | 5 | 4 | 5 |
| sed | 0 | 0 | 0 |
| syntax | 0 | 0 | 0 |
| variables | 4 | 3 | 0 |
| vim | 0 | 0 | 0 |
| wget | 0 | 0 | 0 |
