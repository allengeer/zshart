# Qwen2.5 Instruct size comparison

The 0.5B and 1.5B adapters started from the corresponding unmodified Instruct checkpoints. Both used the same 1,392 examples (928 external and 464 Zsh-specific), rank 8 on the last eight layers, masked prompts, seed 1042, batch size 8, learning rate 0.00002 and 174 updates. The 1.5B control reloads the prior fresh adapter fused into its base. The 0.5B baseline has no adapter.

| Model | Native / 1,000 | Without Markdown / 1,000 | Validation / 114 | External / 96 | Warm median ms | Warm p95 ms | Errors | Weights MB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| 0.5B original | 69 | 125 | 0 | 0 | 69.2 | 177.3 | 0 | 988.1 |
| 0.5B tuned | 202 | 202 | 9 | 3 | 168.9 | 437.5 | 0 | 988.1 |
| 1.5B tuned | 336 | 336 | 17 | 6 | 130.4 | 375.7 | 0 | 3087.5 |

Tuning the smaller model added 179 matches and lost 46. The tuned models shared 118 matches, with 84 only for 0.5B and 218 only for 1.5B. Both missed 580.

Native scoring uses parsed arguments on Linux-target prompts in interactive macOS Zsh, with 40 templates and 25 paths each. The second score removes one Markdown wrapper. Validation and external holdout scores compare literal command text. Equivalent commands can miss. Predictions are captured without execution. These checks measure matching, not operational safety.

The three aliases ran sequentially through a private GPUPipeline service. Warm timings include dispatch through a persistent capture helper and exclude per-command Python startup, loading and approval. Hardware load can still vary. Weight sizes are decimal MB on disk, not peak memory.

## Validation matches out of six

| Topic | 0.5B original | 0.5B tuned | 1.5B tuned |
|---|---:|---:|---:|
| awk | 0 | 0 | 4 |
| cat | 0 | 0 | 0 |
| cd | 0 | 0 | 0 |
| chgrp | 0 | 0 | 0 |
| chmod | 0 | 0 | 5 |
| chown | 0 | 0 | 0 |
| curl | 0 | 0 | 0 |
| echo | 0 | 1 | 1 |
| jq | 0 | 0 | 0 |
| ls | 0 | 0 | 0 |
| mv | 0 | 0 | 0 |
| open | 0 | 2 | 0 |
| pip | 0 | 0 | 2 |
| python | 0 | 4 | 5 |
| sed | 0 | 0 | 0 |
| syntax | 0 | 0 | 0 |
| variables | 0 | 2 | 0 |
| vim | 0 | 0 | 0 |
| wget | 0 | 0 | 0 |

## Native matches out of 25

| Example | 0.5B original | 0.5B tuned | 1.5B tuned |
|---|---:|---:|---:|
| show the first 7 lines of access.log | 0 | 7 | 3 |
| print the last 12 lines from access.log | 0 | 0 | 25 |
| count lines in access.log | 0 | 22 | 25 |
| count words in access.log | 0 | 5 | 25 |
| count bytes in access.log | 0 | 0 | 19 |
| display access.log with line numbers | 0 | 1 | 1 |
| show access.log backwards by line | 0 | 0 | 0 |
| reverse each line of access.log | 0 | 9 | 18 |
| sort access.log numerically | 0 | 24 | 17 |
| sort access.log in descending lexical order | 0 | 0 | 11 |
| sort and deduplicate access.log | 2 | 19 | 18 |
| count consecutive duplicate lines in access.log | 0 | 0 | 0 |
| show only adjacent repeated lines once in access.log | 0 | 0 | 0 |
| find lines containing ERROR in access.log | 0 | 5 | 17 |
| ignore case when searching for warning in access.log | 0 | 3 | 20 |
| exclude lines containing debug from access.log | 0 | 20 | 0 |
| count lines matching INFO in access.log | 0 | 1 | 3 |
| show line numbers for matches of failed in access.log | 0 | 5 | 9 |
| print field two of comma separated access.log | 0 | 0 | 0 |
| extract characters one through eight from each line of access.log | 0 | 0 | 0 |
| print the third line of access.log | 0 | 0 | 4 |
| print first whitespace separated column of access.log | 0 | 0 | 0 |
| replace all foo with bar in access.log on stdout | 0 | 0 | 2 |
| show detailed metadata for access.log | 0 | 0 | 0 |
| identify file type of access.log | 0 | 0 | 12 |
| show disk space used by access.log in human readable units | 0 | 0 | 0 |
| show filesystem capacity containing access.log in readable units | 0 | 4 | 0 |
| compute SHA256 digest of access.log | 0 | 20 | 0 |
| compute MD5 checksum of access.log | 19 | 20 | 23 |
| base64 encode access.log | 0 | 0 | 0 |
| hex dump access.log in canonical format | 0 | 4 | 24 |
| print printable strings in access.log | 0 | 0 | 0 |
| show long listing for access.log | 3 | 17 | 25 |
| show inode number of access.log | 0 | 0 | 0 |
| make access.log executable by owner | 0 | 0 | 9 |
| set permissions on access.log to owner read and write only | 0 | 0 | 0 |
| delete access.log with confirmation | 0 | 0 | 3 |
| move access.log into archive/ | 24 | 1 | 20 |
| copy access.log preserving timestamps and permissions to backup/ | 0 | 15 | 3 |
| create a gzip compressed tar archive named out.tar.gz containing access.log | 21 | 0 | 0 |
