# Spec: Local provider discovery and first-run setup (from intent.md 2026-12-30)
Status: accepted

## Source intent
[Accepted intent](intent.md) and [issue #1](https://github.com/allengeer/zshart/issues/1).

## Requirements
1. While enabled, prefer explicit nonempty settings over saved values, then discovery. Auto mode checks GPUPipeline V3, on-device Apple Intelligence, then local Ollama. Never silently replace a pinned provider.
2. On first interactive recovery, ask only for missing required values. Save confirmed answers across sessions. Cancel without saving partial answers.
3. If a pinned provider or all automatic choices are unavailable, explain why. Offer session disable, disable until re-enabled, or cancel. Return 127 without executing anything. Never prompt noninteractively.
4. Discovery sends no request text or history. No cloud inference, downloads, service changes or startup edits. Preserve filtering, OS and Zsh versions, path protection and approval rules.

## Non-goals
No model training, remote endpoints or changes to benchmark provider selection.

## Design
Check disable state and sensitive input first. Use bounded readiness checks for the configured GPUPipeline socket and model, Apple's on-device model availability, then installed local Ollama models. Ask for a model if several qualify and none is configured. Keep auto mode automatic. Submit once to one provider. Never replay failed requests elsewhere.

Use the existing validator and approval flow for every response. Keep session disable in the parent shell. Package fallback support independently of the GPUPipeline Python environment.

## Data and interfaces
Add ZSHART_PROVIDER (auto, gpupipeline, apple, ollama), ZSHART_OLLAMA_PORT and ZSHART_OLLAMA_MODEL. Retain GPU_PYTHON, ZSHART_SOCKET, ZSHART_MODEL and ZSHART_HISTORY_DEPTH. Use loopback only for Ollama.

Store confirmed preferences and persistent disable state atomically in a private, owner-only ~/.config/zshart/config.json. Exclude prompts, history and grants. Add zshart-config status, setup, enable, disable and reset. Reset leaves grants intact.

## Flagged concerns
- Local inference: loopback alone cannot establish that inference stays local. Reject remote endpoints, cloud-backed and unverifiable models. Some installations may be skipped, non-blocking.
- Availability: unavailable Apple Intelligence, unsupported Apple devices and missing runtimes must be skipped with an explanation in status, non-blocking.
- Privacy: existing history filters can miss secrets. Keep depth zero available and exclude setup answers from history, non-blocking.

## Verification strategy
Use disposable homes and interactive Zsh with simulated providers. Check priority, overrides, missing models, cancellation, persistence, both disable modes, reset, timeouts, history isolation and approvals. Verify packaged fallback without GPUPipeline. Check real providers with synthetic input where available. No Docker or live generated command execution.

Project guidance comes from the [existing spec](../zshart/spec.md), README and policy.py. No additional organization policy was found.

## Subsequent user direction
Provider discovery still cannot edit startup files. The separate installer now runs zshart init and may add a managed block only with interactive consent. Support multiword questions and optional suggestion output without weakening approval and filename protections.
