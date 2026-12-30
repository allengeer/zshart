# Spec: AI-aware Zsh command recovery (from intent.md 2026-12-29)
Status: accepted

## Source intent
[Accepted intent](intent.md) covers command recovery, execution controls, LoRA training and live evaluation.

## Requirements
1. Reserve 1,000 unique Linux question/command pairs for testing. Train Qwen/Qwen2.5-1.5B-Instruct with LoRA on separate examples, splitting by task template before generating variants.
2. On interactive command lookup failure, send GPUPipeline the failed arguments, OS name and version, running Zsh version and up to five previous eligible session commands. Make history depth configurable down to zero.
3. Correct typos while preserving existing paths, including quoted names and dangling symlinks. Reject suggestions that change protected names.
4. Automatically run only verified low-risk invocations or eligible allowlisted commands. Always ask before mv, rm, chmod, chgrp or any sudo invocation.
5. For other unverified commands, offer cancel, run once, allow for this session or allow permanently. Default to cancel. Support listing and revoking grants.

## Non-goals
No interception of successful commands, automatic shell startup changes or training on personal history.

## Design
An interactive .zsh handler passes arguments to a local helper. The helper filters sensitive input, identifies existing paths and requests one command. A deterministic validator checks the executable, options and operands. Run validated argument arrays directly without eval. Display compound commands, redirects and opaque shell code for manual review only. On timeout, invalid output or missing approval input, execute nothing and return 127.

## Data and interfaces
Use GPUPipeline’s existing local InferenceClient and chat messages. Put OS and shell versions in the system prompt and history in a separate data field within the user message. Keep the MLX LoRA adapter and register separate base and fused model aliases. Store benchmark records as JSONL with ID, question, accepted answers and task family. Match grants by resolved executable, arguments and working directory. Keep session grants in shell memory and permanent grants in a user-only file.

## Flagged concerns
- Approval precedence: reviewer must confirm mandatory prompts override grants and complex shell syntax requires manual execution, blocking
- History privacy: filtering can miss secrets. Reviewer must confirm five eligible commands by default, excluding suspected secrets and skipping inference for sensitive input, blocking
- Shell parsing: Zsh may expand input or open redirects before the handler runs. Controls cover generated commands only, non-blocking
- Platform coverage: propose macOS and Linux suggestions with separate platform results. Linux execution requires a Linux environment, non-blocking
- Evaluation: propose holding out all 1,000 pairs. Accuracy and latency targets, authorship and wider distribution remain unspecified, non-blocking
- Policy: no project or organization policies found. GPUPipeline README and runtime source informed the integration, non-blocking

## Verification strategy
Check split overlap and adapter loading. Compare base and tuned models in fresh interactive Zsh sessions using identical fixtures and capture proposed commands without executing arbitrary predictions. Report accepted-answer accuracy, failures and cold and warm median and p95 latency. Separately test execution in disposable directories, including history filtering, typo preservation, approval bypass attempts, denial, grant expiry, persistence and revocation.
