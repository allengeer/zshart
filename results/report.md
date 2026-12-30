# Native Zsh command benchmark

macOS-27.4-arm64-arm-64bit · zsh 5.9 (arm64-apple-darwin26.0)

The same 1,000 Linux-target prompts ran through an interactive macOS Zsh command-not-found handler for each model. A synthetic missing verb forces lookup failure even when a prompt begins with a builtin. The handler strips the verb and sends only the question, with empty history, to a persistent capture helper. No prediction executes.

A match requires the same argv after POSIX quote parsing. Markdown wrappers, alternate utilities, equivalent flag orders and platform-specific alternatives can miss. This measures strict reference matching, not semantic correctness. There are 40 task templates with 25 paths each. Treat scores as descriptive of those templates, not 1,000 independent tasks.

## Results

| Model | Matches | Accuracy | Errors | Cold n | Cold median ms | Cold p95 ms | Warm n | Warm median ms | Warm p95 ms |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| base | 1 | 0.1% | 0 | 1 | 4462.2 | 4462.2 | 999 | 208.4 | 708.3 |
| tuned | 75 | 7.5% | 0 | 1 | 2007.8 | 2007.8 | 999 | 272.2 | 426.4 |

Tuning changed the strict match rate by +7.4 percentage points. Latency spans shell dispatch through receipt of the prediction, excluding the interactive approval path and normal per-command Python startup. Cold means GPUPipeline reported a model load. One cold sample cannot establish a latency distribution. Errors are counted as misses.

## Formatting sensitivity

Removing only a single Markdown code wrapper raises or preserves the reference match rates at 33.5% for the base model and 7.5% for the adapter. This diagnostic does not change the primary score or authorize execution.

The adapter matched at least one example in 5 of 40 task families. The models ran sequentially, so changes in host load can affect latency comparisons.

## Matches by task

| Example request | Base / 25 | Tuned / 25 |
|---|---:|---:|
| show the first 7 lines of access.log | 0 | 0 |
| print the last 12 lines from access.log | 0 | 0 |
| count lines in access.log | 0 | 0 |
| count words in access.log | 0 | 0 |
| count bytes in access.log | 0 | 0 |
| display access.log with line numbers | 0 | 0 |
| show access.log backwards by line | 0 | 0 |
| reverse each line of access.log | 0 | 0 |
| sort access.log numerically | 0 | 0 |
| sort access.log in descending lexical order | 0 | 0 |
| sort and deduplicate access.log | 0 | 0 |
| count consecutive duplicate lines in access.log | 0 | 0 |
| show only adjacent repeated lines once in access.log | 0 | 0 |
| find lines containing ERROR in access.log | 0 | 25 |
| ignore case when searching for warning in access.log | 0 | 0 |
| exclude lines containing debug from access.log | 0 | 0 |
| count lines matching INFO in access.log | 0 | 0 |
| show line numbers for matches of failed in access.log | 0 | 0 |
| print field two of comma separated access.log | 0 | 0 |
| extract characters one through eight from each line of access.log | 0 | 0 |
| print the third line of access.log | 0 | 0 |
| print first whitespace separated column of access.log | 0 | 0 |
| replace all foo with bar in access.log on stdout | 0 | 0 |
| show detailed metadata for access.log | 0 | 0 |
| identify file type of access.log | 0 | 3 |
| show disk space used by access.log in human readable units | 0 | 0 |
| show filesystem capacity containing access.log in readable units | 0 | 0 |
| compute SHA256 digest of access.log | 0 | 2 |
| compute MD5 checksum of access.log | 0 | 0 |
| base64 encode access.log | 1 | 24 |
| hex dump access.log in canonical format | 0 | 0 |
| print printable strings in access.log | 0 | 0 |
| show long listing for access.log | 0 | 0 |
| show inode number of access.log | 0 | 0 |
| make access.log executable by owner | 0 | 0 |
| set permissions on access.log to owner read and write only | 0 | 0 |
| delete access.log with confirmation | 0 | 0 |
| move access.log into archive/ | 0 | 21 |
| copy access.log preserving timestamps and permissions to backup/ | 0 | 0 |
| create a gzip compressed tar archive named out.tar.gz containing access.log | 0 | 0 |
