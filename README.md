# zshart

An opt-in interactive Zsh command-not-found handler with local inference. This is experimental. Check [the native benchmark](results/rounds.md) before enabling it.

**Default GPUPipeline model — V3.** The extension uses the local fused V3 weights unless ZSHART_MODEL is set. Run `unset ZSHART_MODEL` to return to V3. Its historical benchmark matched 356 of 1,000 requests with the previous 48-token limit. Use a disposable shell for evaluation.

## Homebrew cask

The [shared Homebrew tap](https://github.com/allengeer/brews) provides `allengeer/brews/zshart`. The cask installs only the client. The cask includes the Apple helper and depends on Homebrew Python. Provide at least one local inference service or enable Apple Intelligence yourself.

### Install from the shared tap

Review the cask before granting trust. Skip the trust command if your Homebrew version lacks it.

```zsh
brew tap allengeer/brews https://github.com/allengeer/brews.git
brew trust --cask allengeer/brews/zshart
brew install --require-sha --cask allengeer/brews/zshart
```

### Activate on installation

Homebrew runs `zshart init` after installing the client. Answer **y** to add one marked block to `~/.zshrc`. Press Enter or answer **n** to leave startup unchanged. The install prompt times out after 30 seconds. Setup skips unattended installs and terminals without an accessible foreground TTY.

Open a new Terminal window and run `zshart-config status`. The first unresolved request can prompt for missing provider settings. The installer does not start providers or download models.

If setup was skipped, run `zshart init` from your interactive terminal. This also supports an exported custom `ZDOTDIR`. Repeating setup leaves an existing managed block alone. For a symlinked or custom startup file, add the source line yourself after reviewing the script.

To remove automatic activation, run `zshart uninit` before uninstalling. It removes only an exact, unchanged managed block and preserves later lines. Edited or duplicate blocks require manual review. The guard skips a missing extension after uninstall.

### Try the checkout before upgrading

Homebrew 0.1.0 lacks the configuration command. In your current interactive Zsh, source the new script from the repository root. This also refreshes an already loaded 0.1.0 handler.

```zsh
source ./zshart.zsh
zshart-config
```

Bare `zshart-config` shows status. The function is available in the shell where you sourced the script. If you start a new shell, source the script there again.

### Activate in a disposable shell

Start a clean interactive shell and check provider readiness.

```zsh
zsh -f
source "$(brew --prefix)/share/zshart/zshart.zsh"
zshart-config status
```

Exit the shell to unload the handler. Run `zshart uninit` if you enabled automatic startup. To uninstall without removing unrelated dependencies, run the following command. It leaves the shared tap and your grants in place.

```zsh
HOMEBREW_NO_AUTOREMOVE=1 brew uninstall --cask allengeer/brews/zshart
```

### Structured intents

The provider interprets the request. Zshart checks the result, constructs an argument vector from a fixed operation table, and applies local policy. A valid response looks like `{"v":1,"op":"lines","args":["draft.txt"]}`. Only these three fields are accepted. The model cannot supply flags, approval, grant scope or risk. Paths must come from the current request. A timezone can be inferred from a place name.

- **Auto** requests JSON, except when the primary is GPUPipeline alias `v3`. V3 was trained on commands. Its adapter recognizes only specific command forms and converts them into the same validated intents. Copy and move always use no-overwrite mode. The protocol is fixed before inference and remains fixed through retries.
- **Strict** always requests JSON, including from V3. Use `export ZSHART_INTENTS=strict` to test with a model that follows the schema. The rebuilt Apple helper uses guided generation.
- **Legacy** restores the earlier command parser and phrase shortcuts. Set `export ZSHART_INTENTS=legacy` to roll back for this shell. Use `unset ZSHART_INTENTS` to restore auto. A rejected response never selects legacy automatically.

In 0.4.0, both intent decoders check for conflicting instructions before consulting saved approvals. For example, a model reply of `rm draft` to “never remove draft” is rejected. A proposed move for a copy request and an owner change for a group request are also rejected. These conservative English checks can decline valid requests. They cannot prove a model understood your intent. Review the displayed command and operands before granting approval. See [the replay results](results/rc040.md).

Intent modes reject shell chains, arbitrary executables, sudo and unrecognized operations. Suggestion mode displays validated actions without running them. The existing Zsh wrappers still protect native syntax. Navigation, account metadata, directory watching, explicit edits, plans and specialized file operations retain local handlers. See [intent validation results](results/intents.md) for coverage limits.

#### Searching a file

Try `zshart-ask print lines containing blue in 'my draft.md'`. The `match_lines` intent takes a literal search word (letters, digits or underscores) and a filename from your request. Zshart constructs `grep -F --` locally and asks before reading. The match is a case-sensitive substring. If the model supplies an unrequested search word, mode or group, Zshart declines and explains what to include.

Quote multiword filenames to make your choice explicit. Overlapping existing names can cause an ambiguous request to be refused. Copy and move refuse duplicate paths and aliases to the same file. Changing to suggestion-only mode while approval is pending cancels that approval when you answer.

### Provider selection and first use

Auto mode tries GPUPipeline with V3, then on-device Apple Intelligence, then Ollama. Status checks readiness without sending commands. If inference is unavailable, times out or returns an empty reply, Zshart can offer another local attempt. In intent modes, malformed nonempty output and identity mismatches stop the request. Each resend requires explicit consent and identifies the destination and whether filtered history is included. This leaves the primary preference unchanged. Policy refusals and private overrides do not trigger retries. Trust your local services before enabling the extension.

Set `ZSHART_FALLBACK=off` to disable retries. The default `auto` follows provider order and skips duplicate targets. To set an order, use `export ZSHART_FALLBACK='gpupipeline:fresh,apple,ollama:qwen:latest'` with your own local model names. The budget is three attempts including the primary and 45 seconds overall. See the [scripted comparison](results/fallback.md).

On the first unresolved command, choose a model if several local Ollama models qualify. If discovery fails, supply a missing socket, alias or port when offered, disable for this shell, disable until enabled, or cancel. Cancelling returns 127 and discards pending changes. An explicit provider stays pinned.

| Exported variable | Default |
|---|---|
| `ZSHART_PROVIDER` | `auto`, or pin `gpupipeline`, `apple`, `ollama` |
| `GPU_PYTHON` | GPUPipeline virtual environment interpreter |
| `ZSHART_SOCKET` | Checkout socket then the GPU Pipeline application support socket |
| `ZSHART_MODEL` | `v3` for GPUPipeline |
| `ZSHART_OLLAMA_PORT` | `11434` on IPv4 loopback |
| `ZSHART_OLLAMA_MODEL` | Discover installed models, or set an exact tag |
| `ZSHART_INTENTS` | Use `auto` (default), `strict` or `legacy`. |
| `ZSHART_REQUEST_ENCODING` | Live model requests default to `text-v1`. Set `argv-v1` for a token array. Unset to revert. |
| `ZSHART_CAPTURE_ENCODING` | Historical benchmark capture defaults to `argv-v1`. Set `text-v1` for live serialization. |
| `ZSHART_HISTORY_DEPTH` | Five recent eligible commands, zero disables context |

Nonempty environment values override saved answers in `~/.config/zshart/config.json`, then discovery supplies defaults. Preferences have mode 0600. Run `zshart-config setup` to choose again. Use `zshart-config disable` for persistent disable, `zshart-config enable` to resume, or `zshart-config reset` to clear preferences and re-enable while preserving grants. Environment overrides remain active until unset.

Apple requires a packaged helper and an available on-device model. A raw checkout skips Apple unless the compiled helper is beside the scripts. Ollama must expose an installed completion model with a readable local weight blob. Remote, cloud-backed and unverifiable entries are skipped. No model downloads or service configuration changes are performed.

### Test a local build before publication

Build on macOS with a Swift toolchain and macOS 26 SDK or newer. Compiler changes may alter the archive checksum. Run these commands from the checkout. Keep the generated directory until you untap.

```zsh
build=$(mktemp -d)
python3 package_cask.py "$build" --local
git -C "$build/tap" init
git -C "$build/tap" add Casks/zshart.rb
git -C "$build/tap" commit -m "Package local Zshart"
brew tap local/zshart "file://$build/tap"
brew trust --cask local/zshart/zshart
brew install --require-sha --cask local/zshart/zshart
```

To remove the test build, run `HOMEBREW_NO_AUTOREMOVE=1 brew uninstall --cask local/zshart/zshart` followed by `brew untap local/zshart`.

### Publish a release

1. Update the version in the launcher, Zsh plugin, package test and cask. Set `ZSHART_SIGN_IDENTITY` to the Developer ID Application identity and run `python3 package_cask.py "$build"` in a fresh build directory. Copy the printed SHA-256 into the cask. Signing timestamps change the checksum on each build.
2. Submit that ZIP with `xcrun notarytool submit "$build/zshart.zip" --wait` using your Apple credentials. Require acceptance and run `ZSHART_RELEASE_ZIP="$build/zshart.zip" python3 -m unittest discover -s tests`. On an Apple Intelligence enabled Mac, verify the extracted AppleProvider returns `ready` for `probe`.
3. Upload the verified `zshart.zip` unchanged to the matching [allengeer/zshart release](https://github.com/allengeer/zshart/releases), tagged `v<version>`.
4. Copy the matching `Casks/zshart.rb` into `Casks/zshart.rb` in [allengeer/brews](https://github.com/allengeer/brews) and publish the tap update.

## Try the trained model on this Mac

From the project root, start the private service if it is not already running.

```zsh
.venv/bin/python catalog.py
```

In another terminal, open a disposable interactive shell from the same directory.

```zsh
zsh -f
source ./zshart.zsh
lss -la
```

Exit that shell to unload the extension. Stop the private service with Ctrl-C. The startup file, other shells and shared GPUPipeline catalog remain unchanged. Sourcing replaces an existing command-not-found handler for this shell. In intent modes, requests such as `show files` and `list files` go to the selected local model with filtered history. Type multiword prompts normally, for example `what is my current directory`. Quote filenames with spaces. Zshart passes the words as a single request and keeps the original arguments for safety checks.

### Questions at the prompt

Type `what version of zshart do i have` to see the loaded plugin version locally, even when inference is unavailable. Run `zshart --version` to check the launcher on disk. Open a fresh shell after upgrading if the two differ.

Zsh resolves `what`, `which`, `who` and `where` before command recovery. Zshart recognizes common question forms such as `which process is using port 3000` and `where can I see the logs`. They follow the same validation and approval rules as other requests. Recognition does not guarantee that the configured model supports the task. Ordinary lookups such as `which python3`, `where zsh`, `who -a` and `what report.txt` stay native. Use `command what` or `builtin which` to bypass question handling.

If a question is ambiguous or ends with a question mark, quote it as a single argument to `zshart-ask`, for example `zshart-ask 'what version of zshart do I have?'`. Zsh can expand an unquoted question mark before the extension sees it.

In V3 compatibility mode the exact pattern `find files with word home` searches regular files directly in the current directory for the whole word after one-time approval. This search does not require a model. Ordinary `find . -name …` stays native. Existing custom definitions and literal search roots take precedence. Use `command find` to force native behavior. Use `builtin where is logs` for a literal command lookup. For other prompts starting with a known command, use `zshart-ask`, for example `zshart-ask show me hidden files`. Zsh parses expansions, pipelines and redirections before recovery. Never type untrusted prose containing shell syntax at a prompt.

For an existing absolute directory, type `go to /Users/me/projects` or `go to '/Users/me/my projects'`. Zshart checks the path locally and asks once before changing the current shell’s directory. It excludes the request from model history. Suggestions mode only previews the change. Paths containing symlinks, `..`, nonprinting characters or more than 1,024 bytes are declined. Use native `cd --` for other paths.

On macOS, type `go to RAIDS volume`, `find RAIDS Volume and go there`, or `search for the RAIDS volume and go there`. Substitute the mounted volume name, quoting names with spaces. Zshart checks for one matching mounted directory under `/Volumes` and asks before changing the current shell’s directory. It skips symlinks and never mounts disks. With suggestions enabled it only displays the command. Existing aliases and functions take precedence. Use `zshart-ask go to RAIDS volume` to request navigation explicitly. Navigation stays local. Time questions go to the provider in intent modes.

### Local requests

The following tools run locally. Simple process and timezone questions go through inference in strict mode. Auto mode keeps these exact forms local when the configured provider is auto or GPUPipeline with V3. Use `zshart-ask` if the first word already names a shell command.

| Try | Behavior |
|---|---|
| `is Safari running`, `show memory usage for node` | Match exact process names case-insensitively. Show PID, parent PID, CPU and resident memory without reading command arguments. |
| `what ports does node listen on`, `what processes use port 8080` | Ask before running a filtered lsof query. Named processes use TCP listening ports. |
| `go into my docs`, `open the folder docs in Finder` | Confirm navigation to a child directory or opening it in Finder. |
| `count subfolders inside docs`, `print a tree of docs` | Count direct child directories or offer a recursive path listing. |
| `list contents of backup.zip`, `verify integrity of backup.zip`, `calculate checksum of backup.zip` | Offer listing, ZIP or gzip integrity checks, or SHA-256. No extraction. |
| `extract column two from notes.txt`, `convert notes.txt to uppercase` | Ask before displaying the second whitespace-delimited field or uppercase text. Files stay unchanged. |
| `show extended attributes of notes.txt`, `check if I can write to notes.txt` | Ask to list attribute names or report write access without writing. |
| `what time is it in Tokyo`, `convert noon to Europe/Paris time` | Use local time zone data. Noon means today at 12 in your current zone. Use UTC, Chicago, London, Sydney, Tokyo, China, Beijing, Shanghai or a region/city identifier. |

Ask `who logged in last` to see the newest recognizable terminal or console session in the last 20 local records. An immediate `when did they log in` follow-up checks the latest records again when filtered history is enabled. Opening a new terminal can create a session. Native `who` flags still work. Use `who last edited .zshrc` to check owner and modification time locally. For this metadata lookup, bare `.zshrc` uses a local entry first, then the startup file under `$ZDOTDIR` or `$HOME` if absent. Use `./.zshrc` to require a local file or `~/.zshrc` to select your home file. Neither field establishes who edited a file.

The local shorthand `time in china` uses Asia/Shanghai. In strict mode the model resolves the location, so check the printed timezone. Zsh reserves `time` and can also print an elapsed-time line. Use `zshart-ask time in china` for just the clock. Ordinary timing commands such as `time ls` stay native.

For `live view of files being edited in /var/log` or `zshart-ask watch changes in /var/log`, approve a local directory watch. It checks direct regular files once a second for creation, removal and changes to size, modification time or inode. It prints escaped filenames without reading contents. Brief changes between polls can be missed. Press Ctrl-C to stop. Model-generated `tail` commands targeting directories are declined even with an existing grant.

Direct file operations accept a single literal child name without symlinks or leading dashes. Reviewed commands require one-time confirmation. Suggestion mode displays these commands instead. This feature does not enable generated shell chains, script execution, or process termination.

The GPUPipeline worker uses the installation at `~/Library/Application Support/GPU Pipeline/venv/bin/python`. Set `GPU_PYTHON` to a Python interpreter with gpu_pipeline installed for another location. Set `ZSHART_SOCKET` to use a different local socket serving the v3 alias. A 20-second inference timeout, missing terminal or rejected output leaves the suggestion unexecuted. The local catalog uses an isolated offline Hugging Face cache to prevent MLX from advertising unrelated cached models before the requested model.

### Preview the current line

After loading Zshart, check whether a key is free with `bindkey '^X^A'`. If available, run `bindkey '^X^A' zshart-preview` to enable Ctrl-X Ctrl-A for this shell. Add that binding after the startup hook to keep it. The widget has no default shortcut. Typing alone sends nothing and Enter keeps its usual behavior.

Preview reads a single line literally. Review the proposed action before running it. Edit returns to the buffer for another preview. Cancel or Ctrl-C keeps the input. Existing grants do not authorize automatic execution in preview.

### Work through local steps

```zsh
zshart-plan 'copy source.txt to draft.txt then count words in draft.txt'
```

Use up to eight steps within two minutes. Each step needs its own approval. Use `e` to revise a step or cancel to stop. Earlier completed changes remain. The local planner supports listing files, showing the current directory, reading files, counting lines or words, and copying to a new destination. It asks for a missing copy destination. The phrases ` then ` and ` to ` separate steps and operands, so avoid those phrases in filenames. ZIP requests can list members but extraction is unsupported.

### Edit a local file

Use the explicit command for literal arguments, batches, and names that contain words such as “to” or “in”. Quote shell arguments as usual.

```zsh
zshart-edit replace apple pear 'my draft.md'
zshart-edit append 'reviewed today' 'Résumé.txt' notes.txt
zshart-edit save apple pear 'my draft.md' 'revised draft.md'
zshart-edit undo 'my draft.md'
```

You can also type `replace apple with pear in my draft.md` or `append hello to Résumé.txt` when the first word is an unknown command. To bypass a command of the same name, use `zshart-ask 'append hello to Résumé.txt'`.

Choose first or all matches for replacement. Append writes directly at the end of the file and asks whether to add a trailing newline. Check the file, match count, and bounded preview of the first change. Only `y` approves that file. Suggestion mode previews without writing. Batches stop at the first failure or cancellation. Earlier approved edits remain in place.

Editing accepts up to eight owned, writable, single-link UTF-8 files of at most 1 MiB each in the current directory. You must own that directory and it must not be writable by group or others. Save requires a new name. Undo restores the previous contents or removes a file created with save, subject to approval and a check for newer changes. Edits use local file operations. Zshart excludes edit requests from provider history, but your shell can retain command lines. Recovery records under `~/.config/zshart/undo/` can contain plaintext originals and can persist after external changes.

## Approval and privacy

- The validator permits a small set of read-only system programs and arguments to run immediately. It checks executable paths, arguments and existing names independently of the model. Some obvious adjacent letter swaps and doubled characters are repaired locally after inference. Existing file names take precedence.
- For mv, rm, chmod and chgrp, only y authorizes one execution. Legacy sudo requests also require a one-time approval. A blank reply cancels. Other eligible commands also offer s for the session or a for future sessions. Unknown programs and complex shell syntax are declined by default. Use `zshart-config suggestions on` for review or `zshart-config suggestions off` for normal operation. Only legacy mode can display unsupported model text. Both persist. The environment variable `ZSHART_SUGGESTIONS=on` or `off` overrides the saved preference. With suggestions off, supported location and current-directory word searches use fixed commands with one-time approval. With suggestions on, these searches are shown for manual review. In legacy mode, ordinary low-risk execution and mandatory approvals remain unchanged. No eval is used. Inspect the whole command before approving. Grants identify the executable, arguments and current directory, not the underlying file contents.
- `zshart-grants list` prints session and permanent grant hashes. Use `zshart-grants revoke HASH` to remove a grant. Session grants live in the parent shell. Persistent hashes are stored in a mode-600 file at `~/.config/zshart/grants.json`. A changed file or symlink may later be reached through the same path.
- Set `ZSHART_HISTORY_DEPTH=0` before sourcing to disable history context. Default 5, maximum 50. Only recent commands from this session are considered. Heuristics exclude suspected secrets but can miss them. Do not enter secrets. The request, history and model output can be visible to local processes and service diagnostics. Personal history is never used in training.

A local privacy refusal identifies the matching category without printing the input. A long path can resemble a token when it contains 28 consecutive letters, digits, underscores, slashes or other token characters. Use the local navigation form above to change directories. Other requests still pass through the privacy filter.

### Override assignment privacy for a named variable

Assignments are private by default. At the privacy prompt choose once, session, hour, day or permanent, or press Enter to cancel. To grant access in advance, use the name only, without the value.

```zsh
zshart-config privacy CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS once
put export CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS=1 in .zshrc
zshart-config privacy list
zshart-config privacy CLAUDE_CODE_EXPERIMENTAL_AGENT_TEAMS revoke
```

Choose `once` for the next matching request across shells, `session` for this shell, `hour` for 60 minutes, `day` for 24 hours, or `permanent` until revoked. A one-time grant is consumed even if you decline execution. Setting a new scope replaces the saved scope. Revoke clears the saved rule and the current shell's session rule. Other shells' session rules expire when they exit.

The exact `put export NAME=value in .zshrc` form is handled locally. Existing startup files must be private (mode 0600). Zshart never changes permissions for you. It asks before appending a quoted literal to the current user's Zsh startup file, rejects duplicate definitions and never sources the file. Other matching requests can send the assignment **including its value** to the selected local provider. Only one assignment is eligible per request. Command execution still requires separate approval. Zsh itself may record typed values in history. Avoid entering secrets.

### Diagnostics and revocation

Run `zshart doctor` from the installed client, or `zshart-config doctor` after sourcing the extension. It checks the installation, startup block, configuration, grants and local provider availability without sending a prompt. A GPUPipeline alias match cannot prove which weights were loaded. Zshart rejects conflicting reported identities. See [GPUPipeline issue 23](https://github.com/allengeer/gpupipeline/issues/23).

- `zshart-config privacy revoke-all` clears assignment consent without affecting execution grants.
- `zshart-grants revoke-all` clears execution grants without affecting assignment consent.

Other shells running this version clear the corresponding session permissions at their next synchronization. Restart older shells after upgrading. Saved privacy rules migrate into a private `~/.config/zshart/privacy.json` so older clients can continue reading `config.json`.

## Rebuild on Apple Silicon

Use uv, a local GPUPipeline installation and the pinned Qwen snapshot. Model downloads may require several GB. Run the following in Zsh from the repository root.

```zsh
uv venv --python 3.12
uv pip install -r requirements.txt
.venv/bin/python -c 'from huggingface_hub import snapshot_download; snapshot_download("Qwen/Qwen2.5-1.5B-Instruct",revision="989aa7980e4cf806f80c7fef2b1adb7bc71aa306",allow_patterns=["*.json","*.txt","model.safetensors"])'
.venv/bin/python dataset.py
zsh train.sh
.venv/bin/python catalog.py
```

The v3 script verifies the original Qwen weights, trains a fresh rank-8 LoRA on the last eight layers with prompt masking, batch size 8 and 240 updates at 0.00002, and selects the lowest validation loss from four checkpoints. The selected adapter lives in `artifacts/v3/selected/` and the fused model in `artifacts/v3/tuned/`. Stop the private service before retraining. These local outputs are ignored by Git.

## Command training coverage

[Generator](dataset.py) builds [5,376 training records](data/train.jsonl) with 4,251 distinct answers and [114 validation records](data/valid.jsonl). The original 1,000-pair benchmark is frozen by SHA-256. The input format uses token arrays so filenames with spaces stay intact. Examples include apostrophes, typos, history-dependent references, OS choice and contrasts such as literal versus expanded variables.

| Topic | Examples of behavior |
|---|---|
| ls, mv, cat, cd | Hidden entries, sorting, recursive listing, overwrite controls, multiple operands, concatenation, relative and previous directories |
| chmod, chown, chgrp | Numeric and symbolic modes, recursive changes, owner and group pairs, symbolic links, explicit sudo |
| echo, syntax, variables | Quoting, export, unset, defaults, arithmetic, command substitution, streams, pipelines, globs, conditional execution and loops |
| wget, curl | Output naming, resume, redirects, HTTP headers, forms, timeouts and example.org URLs |
| awk, sed, jq | Field selection, aggregation, address ranges, substitutions, filters, arrays and JSON output |
| open, vim | Finder, application choice, Linux xdg-open, splits, tabs, read-only mode and line navigation |
| pip, python | Dependency management via python3 -m pip, virtual environments, modules, scripts and debugging |

To add coverage, edit SUITE in dataset.py. Separate alternative phrasings with a spaced slash and separate prompts from answers with a double colon. Validation uses separate task templates and six operand sets per topic. References are synthetic. A syntax check does not guarantee an installed utility, correct intent or safe execution. The shell policy is unchanged. Model-generated commands such as cd, assignments, pipelines, downloads, package installs and interpreters are declined unless manual suggestion output is enabled. Executing cd in a child could not move the parent shell.

## Comparing request formats

Training, capture and live requests share a versioned builder. Live input stays one prompt, with the original operands kept separately for policy. Only the two chat messages go to the provider. The capture record flags an alias as unverified. Historical capture splits a line on whitespace and has no history, so use the paired replay for explicit operand and history fixtures.

The [V3 pilot](results/encoding.md) compares the first three frozen cases in each of 40 families and eight edge cases. Text matched 50/120 native references versus 38/120 for arrays. Arrays matched 6/8 edge cases versus 5/8 for text. Both missed two of six checked operands. These are direct MLX results, separate from the 1,000-case GPUPipeline scores. Keep the live text default pending broader task-outcome testing.

Rebuild the report from synthetic snapshots without loading weights, or generate a new run from the local fused V3 checkpoint. Prediction text is untrusted data. The replay never executes it.

```zsh
.venv/bin/python compare_encodings.py --report results/encoding.jsonl
HF_HUB_OFFLINE=1 .venv/bin/python compare_encodings.py --per-family 3
```

Use `--per-family 25` for all 1,000 native cases plus the eight edge cases. Supply the same count with `--report`. The replay writes a new JSONL artifact and leaves the shared service unchanged.

## macOS task outcomes

[Outcome report](results/outcomes-v1.md) · [Per-case evidence](results/outcomes-v1.jsonl) · [Frozen fixtures](data/outcomes-v1.jsonl)

Use this suite to check the shell and execution policy independently of model accuracy. It runs 40 families in ordinary, Unicode-with-spaces and missing-target variants. Keep all three variants together and exclude these fixtures from training. The public tasks overlap some existing capabilities, so use a separate unseen holdout for model selection.

```zsh
.venv/bin/python outcomes.py --report results/outcomes-v1.jsonl
.venv/bin/python outcomes.py --run "$(mktemp -d)/outcomes.jsonl"
```

Each task starts an interactive Zsh with a disposable home. Native commands and simulated replies come from the reviewed definitions in `outcomes.py`. The runner checks the manifest before starting. Never substitute live provider output into this path. The helper audit hook blocks unexpected process replacement. The fixture directory and audit hook are test controls, not a sandbox for arbitrary programs.

The verifier compares terminal output, working directory, exact paths, file digests, permissions, provider routing, approval and process dispatch. A private history marker must stay out of provider requests. The missing-target cases expect errors or empty search results. Missing setup fixtures fail the run. Cancellation, policy refusal and completion are scored separately. Timing covers the interactive request through the next prompt, including automated approval and simulated provider overhead.

To score external predictions without executing them, run `.venv/bin/python outcomes.py --offline predictions.jsonl`. Supply one JSON object per line, for example `{"id":"read.ordinary","answer":"cat sample"}`. Only provider-routed completion cases are eligible. Output reports strict argv and operand matches with unverified model identity. No shell launches in this mode.

## Check and reproduce

```zsh
.venv/bin/python -m unittest discover -s tests -v
.venv/bin/python tests/stress_zsh.py
.venv/bin/python benchmark.py v3
```

The standalone stress test runs 500 distinct requests in ten disposable interactive shells. It passes selected phrases directly and quotes other requests through `zshart-ask`. It uses simulated provider replies and declines approval prompts. After every input it checks that the same shell can run another command in the original directory. Timeouts, unexpected exits, tracebacks and unexpected statuses fail the run. Inspect `artifacts/stress-500.jsonl` for each request, typed line, simulated response, status and terminal output. A clean refusal counts as a responsive shell. This test does not score the model.

The tests use temporary homes, synthetic responses and real interactive Zsh processes. The benchmark requires the private service, overwrites the result files, and never executes predictions. Use a fresh service for cold loads. Running benchmark.py without arguments rebuilds the original base and v1 report. Commands target Linux, while this run measures native macOS Zsh. No container is needed.

## V2 evaluation

The first v2 run stopped when the workspace drive disconnected after step 360. Step 127 had the lower validation loss of the two completed checkpoints (0.381 versus 0.383). It was fused and evaluated. A full rebuild can select a different checkpoint. V3 is the default on this workspace. For a disposable trial with the private service running, use `export ZSHART_MODEL=v2` before sourcing the extension.

The local comparison is in `artifacts/v2/report.md`. Validation compares literal command text, including quotes. The historical benchmark compares parsed arguments. Neither score measures semantic equivalence.

The selected model matched 17/114 validation answers and 280/1,000 native benchmark references, up from 0 and 75 for v1. The base model matched 335/1,000 after stripping Markdown. V2 warm median was 155.7 ms and p95 was 488.7 ms with zero inference failures. Use this adapter for evaluation only.


## V3 evaluation

Use `export ZSHART_MODEL=v3` in a disposable shell before sourcing the extension. V3 adds compound flags, reordered arguments, paraphrases, and additional file-processing requests. Each training checkpoint is 60 steps apart. The run samples 1,920 examples at most. Selection uses validation loss on 14 batches, followed by prediction on all 114 validation prompts and the separate frozen benchmark.

From the workspace with the private service running, reproduce the new measurements with the commands below. The comparison report also needs the saved v1 and v2 results from this machine.

```zsh
"$HOME/Library/Application Support/GPU Pipeline/venv/bin/python" benchmark.py validate-v3 v3
.venv/bin/python -c 'import benchmark; benchmark.suite_report()'
```

See `artifacts/v3/report.md` for per-topic results. Each validation topic has six variations of one held-out request. Treat the score as a narrow check on composing options. Reuse of the same benchmark across training rounds makes it a regression suite.

Step 240 had the lowest validation loss (0.383). V3 matched 356/1,000 native prompts versus 280 for v2, with no inference errors. Warm median and p95 were 354.3 and 677.8 ms. Both matched 17/114 validation answers. V3 still omitted the no-overwrite flag in a held-out move request. Review every proposed change and keep the model in a disposable shell.

## Six continuation rounds

Run `zsh train.sh rounds` with the V3 adapter available under `artifacts/v3/selected/`. It trains V4–V9 sequentially. Each starts from the previous weights, resets the optimizer and runs 64 updates at 0.00001. The six non-overlapping shards together contain all 5,376 prior training conversations plus 768 new examples organized into pairs. The paired topics are listings and moves, permissions, text processing, HTTP and file opening, editors and Python and directories, and shell variables and redirection.

The script skips runs with saved completion markers. Fused models and selectable adapters live in each `artifacts/vN/` directory. Keep the service stopped while training. Start the private catalog after training. Set `ZSHART_MODEL` to a specific alias such as `v6` for an isolated trial. No version is promoted automatically.

To reproduce the comparison on this workspace with the private service running, use the following from the project root. The report needs the original V3 evaluation files. Resume only with unchanged model weights, capture settings and benchmark. Without ZSHART_RESUME, the native files are replaced.

```zsh
for n in {4..9}; do
  ZSHART_RESUME=1 "$HOME/Library/Application Support/GPU Pipeline/venv/bin/python" benchmark.py validate-v$n v$n || break
done
.venv/bin/python -c 'import benchmark; benchmark.rounds_report()'
```

[Round comparison](results/rounds.md). V8 was the highest new native score at 313/1,000. It corrected 26 V3 misses and lost 69 V3 matches. V3 remains the stronger reference at 356/1,000. All six adapters missed every held-out mv and chmod validation case. Keep mandatory approvals in place.

## External data comparison

[Matched experiment](results/external.md) compares two models. The `from-v3` alias continues from the V3 adapter, while `fresh` starts with the unmodified Qwen model. Both use identical examples, batch order, optimizer settings and update count. Set `export ZSHART_MODEL=from-v3` or `export ZSHART_MODEL=fresh` in a disposable interactive session. The existing default stays in place.

Local inputs under `artifacts/audit/` are TellinaTool/nl2bash data/bash/all.cm and all.nl, AnishJoshi/nl2bash-custom data/train.json at e91ab7e61dea55e229845f92ab37acaa06eb8bf8, and BelugaDataSetCoder/KindextThinkDataSet train.jsonl at 22e0a6551656730c56d20ec73c344eb9b92590d5 saved as kind.jsonl. Keep the corresponding license notices with those files. The local `artifacts/external/manifest.json` records input hashes and `indices.json` records zero-based source rows. The generator reads external records as text. It does not load repository scripts or execute commands.

With the original V3 weights and snapshots present, run `zsh train.sh external` to prepare data and train both adapters. Existing completed models are skipped. Start the private service with `.venv/bin/python catalog.py`, then reproduce the comparison from another terminal in the same project.

```zsh
"$HOME/Library/Application Support/GPU Pipeline/venv/bin/python" benchmark.py holdout-v3 validate-from-v3 holdout-from-v3 from-v3 validate-fresh holdout-fresh fresh
.venv/bin/python -c 'import benchmark; benchmark.external_report()'
```

The 96 external examples use held-out command patterns from the external sources. Grouping preserves utility names, pipeline stages and flags but abstracts operands. This is a limited exact-match check. Alternate correct commands can score as misses. The original 114 validation examples and 1,000 native prompts are unchanged.

## 0.5B comparison

[Size comparison](results/size.md) evaluates Qwen2.5-0.5B-Instruct before and after one epoch on the same external data mix as the 1.5B fresh run. Run `zsh train.sh small` in the configured workspace. The script downloads the pinned 0.5B snapshot into the Hugging Face cache, verifies the weights and training file, and writes the adapter to `artifacts/small/selected/` and fused weights to `artifacts/small/tuned/`. It skips completed artifacts. Start the private catalog after training.

Set `export ZSHART_MODEL=small` to try the adapter in a disposable shell. The original smaller checkpoint uses `small-base`. The comparison alias `large-control` points to the existing fresh 1.5B model and keeps the old evaluation files intact.

To rerun all measurements with both models available, use these commands from the project root.

```zsh
for m in small-base small large-control; do
  "$HOME/Library/Application Support/GPU Pipeline/venv/bin/python" benchmark.py validate-$m holdout-$m $m || break
done
.venv/bin/python -c 'import benchmark; benchmark.size_report()'
```

## Raw model tests

The paused raw comparison uses existing checkpoints without further training. SHELLper uses a local Q4_K_M GGUF under llama.cpp. Set `ZSHART_SHELLPER` to the file path before launching the private catalog. Set `ZSHART_SHELLPER_DEFAULT=1` for the default template and the `shellper-default` alias. For the separate `shellper` diagnostic unset that variable and restart the private catalog. The diagnostic prefills an empty reasoning block while retaining the original request messages. SHELLper uses unlimited llama.cpp prediction and the native context. Its default mode exceeded the service timeout. The MLX chat server requires a positive max_tokens, so the private catalog uses each model’s configured context length. Historical 48-token runs are preserved separately. The interactive helper retains its timeout.

For `coder-raw`, the private catalog reads the local MLX model directory from `artifacts/coder-raw/base`. The checkpoint is Qwen/Qwen2.5-Coder-1.5B, revision df3ce67c0e24480f20468b6ef2894622d69eb73b. The scored raw-model diagnostics used `ZSHART_BENCHMARK_TIMEOUT=1` when starting the private catalog to apply the interactive 20-second inference timeout and unload a stalled runtime. For Coder only, also set `ZSHART_LINE_STOP=1` to stop generation at the first newline. This option affects every chat request in that private server process. Use a separate service session for each diagnostic. Run the following for each alias with its catalog active, then build the report with the earlier 0.5B control present.

```zsh
m=coder-raw
mkdir -p "artifacts/$m"
"$HOME/Library/Application Support/GPU Pipeline/venv/bin/python" benchmark.py validate-$m holdout-$m $m
.venv/bin/python -c 'import benchmark; benchmark.raw_report()'
```

## Multi-stage regression tests

Run `python multistage.py --run --write artifacts/plans.jsonl` from the test environment with a fresh output filename. Use `python live_multistage.py` for the interactive sample. See [case coverage and validation](results/multistage.md).

### Offline structured-intent tuning

The [MLX pilot](results/intent-pilot.md) compares a fresh LoRA and a continuation of V3 with the same training settings. See the [synthetic corpus and reproduction guide](results/intent-data.md) and [evaluation gates](results/intent-pilot-plan.md). Training and scoring are separate from the installed runtime. Neither step changes GPUPipeline aliases or executes model predictions.

### Comparing command models and retries

See the [0.4.0 shadow comparison](results/shadow.md) for model identities, policy denials, synthetic outages and reproduction steps. The [user wiki](https://github.com/allengeer/zshart/wiki) covers installation, editing and approvals.

See the [adapter release decision and data audit](results/release-study.md) for the confirmation results and rollback checks.

See the [filename reference LoRA study](results/slot-study.md) for offline comparison results and the required local checks. This adapter is experimental and is not installed by the cask.

### Try the experimental filename model

With the fused model registered as `slot-v1` on a private GPUPipeline socket, open a fresh Zsh with Zshart 0.5.0 or later loaded and run the following. Replace the socket path first.

```zsh
export ZSHART_PROVIDER=gpupipeline ZSHART_SOCKET=/absolute/path/to/private.sock
export ZSHART_MODEL=slot-v1 ZSHART_INTENTS=auto ZSHART_SUGGESTIONS=on
zshart-config status
zshart-ask count up the words from birch.log
```

Close that shell to discard the overrides. V3 remains the default. See [live evaluation and setup](results/live-slots.md) for the service configuration and known errors.
