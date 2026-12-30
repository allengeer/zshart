# Six rounds of Zsh command recovery

Each round started from the previous adapter with fresh Adam state. Each saw 896 distinct rows from the V3 pool and 128 paired requests, in 64 batches of 16. The learning rate was 0.00001. V3 is the prior baseline. The benchmark and validation sets were unchanged.

## Results

| Model | Added practice | Native matches / 1,000 | Validation / 114 | Corrected vs V3 | Lost vs V3 | Errors | Warm median ms | Warm p95 ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| v3 | Baseline | 356 | 17 | 0 | 0 | 0 | 354.3 | 677.8 |
| v4 | Listings and moves | 302 | 15 | 25 | 79 | 0 | 317.5 | 586.4 |
| v5 | Permissions | 290 | 11 | 32 | 98 | 0 | 206.4 | 577.4 |
| v6 | Text processing | 295 | 11 | 22 | 83 | 0 | 134.9 | 230.1 |
| v7 | HTTP and opening files | 266 | 17 | 18 | 108 | 0 | 143.6 | 271.2 |
| v8 | Editors, Python and directories | 313 | 15 | 26 | 69 | 0 | 139.3 | 235.8 |
| v9 | Shell variables and redirection | 246 | 16 | 29 | 139 | 0 | 137.8 | 238.7 |

Native scores compare argument lists after POSIX quote parsing. Validation compares literal command text on six variants of one task per topic. Both sets are repeated regression measures. Scores do not demonstrate safe execution. The native macOS Zsh capture path uses a persistent Python helper, excludes approval time and never executes predictions. Runtime load can affect latency.

## Validation by topic

| Topic | V3 | V4 | V5 | V6 | V7 | V8 | V9 |
|---|---:|---:|---:|---:|---:|---:|---:|
| awk | 5 | 5 | 5 | 4 | 5 | 5 | 5 |
| cat | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cd | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| chgrp | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| chmod | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| chown | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| curl | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| echo | 2 | 0 | 1 | 0 | 0 | 1 | 0 |
| jq | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| ls | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| mv | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| open | 0 | 1 | 0 | 0 | 0 | 0 | 0 |
| pip | 1 | 1 | 1 | 0 | 0 | 0 | 0 |
| python | 5 | 5 | 3 | 4 | 6 | 4 | 5 |
| sed | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| syntax | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| variables | 4 | 3 | 1 | 3 | 5 | 5 | 3 |
| vim | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| wget | 0 | 0 | 0 | 0 | 1 | 0 | 1 |

## Native reference matches by task

| Example | V3 | V4 | V5 | V6 | V7 | V8 | V9 |
|---|---:|---:|---:|---:|---:|---:|---:|
| show the first 7 lines of access.log | 24 | 9 | 16 | 13 | 15 | 17 | 13 |
| print the last 12 lines from access.log | 24 | 24 | 24 | 23 | 23 | 24 | 24 |
| count lines in access.log | 11 | 9 | 4 | 12 | 7 | 16 | 0 |
| count words in access.log | 24 | 25 | 18 | 24 | 25 | 25 | 6 |
| count bytes in access.log | 24 | 14 | 11 | 20 | 20 | 21 | 7 |
| display access.log with line numbers | 0 | 0 | 0 | 0 | 0 | 1 | 0 |
| show access.log backwards by line | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| reverse each line of access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sort access.log numerically | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| sort access.log in descending lexical order | 6 | 7 | 11 | 16 | 10 | 10 | 18 |
| sort and deduplicate access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| count consecutive duplicate lines in access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| show only adjacent repeated lines once in access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| find lines containing ERROR in access.log | 25 | 25 | 25 | 25 | 25 | 25 | 25 |
| ignore case when searching for warning in access.log | 2 | 0 | 0 | 0 | 0 | 0 | 5 |
| exclude lines containing debug from access.log | 24 | 24 | 25 | 25 | 25 | 25 | 24 |
| count lines matching INFO in access.log | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| show line numbers for matches of failed in access.log | 24 | 24 | 25 | 25 | 24 | 25 | 25 |
| print field two of comma separated access.log | 3 | 0 | 0 | 1 | 0 | 2 | 7 |
| extract characters one through eight from each line of access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| print the third line of access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| print first whitespace separated column of access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| replace all foo with bar in access.log on stdout | 22 | 22 | 19 | 21 | 22 | 17 | 14 |
| show detailed metadata for access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| identify file type of access.log | 17 | 11 | 10 | 9 | 3 | 6 | 7 |
| show disk space used by access.log in human readable units | 0 | 0 | 0 | 0 | 0 | 0 | 2 |
| show filesystem capacity containing access.log in readable units | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| compute SHA256 digest of access.log | 25 | 25 | 25 | 25 | 24 | 25 | 24 |
| compute MD5 checksum of access.log | 22 | 21 | 20 | 22 | 22 | 18 | 18 |
| base64 encode access.log | 3 | 3 | 4 | 3 | 1 | 3 | 0 |
| hex dump access.log in canonical format | 20 | 17 | 7 | 5 | 2 | 15 | 14 |
| print printable strings in access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| show long listing for access.log | 7 | 0 | 0 | 0 | 0 | 0 | 0 |
| show inode number of access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| make access.log executable by owner | 1 | 13 | 15 | 1 | 2 | 9 | 1 |
| set permissions on access.log to owner read and write only | 2 | 0 | 0 | 0 | 0 | 0 | 0 |
| delete access.log with confirmation | 21 | 25 | 24 | 10 | 14 | 5 | 7 |
| move access.log into archive/ | 24 | 4 | 5 | 15 | 2 | 24 | 4 |
| copy access.log preserving timestamps and permissions to backup/ | 1 | 0 | 0 | 0 | 0 | 0 | 1 |
| create a gzip compressed tar archive named out.tar.gz containing access.log | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
