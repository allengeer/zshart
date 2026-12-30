# Intent: Local provider discovery and first-run setup
Author: Allen Geer (@allengeer). Status: accepted.

## Problem
Zshart requires a configured GPUPipeline service. Users who already have a usable local model elsewhere cannot recover commands without setting up another service.

## Proposed outcome
Respect explicit configuration variables. Otherwise prefer GPUPipeline with V3, then on-device Apple Intelligence, then local Ollama. On first interactive use, ask only for required settings that remain unknown. Save confirmed settings across sessions. If the selected provider is unavailable or none is ready, explain why and offer to disable Zshart for this session or until explicitly re-enabled. Allow cancellation.

## Affected users and systems
Interactive Zsh users, including Homebrew users, and their local inference providers.

## Constraints
Keep discovery free of shell input and history. Preserve command approvals, filename protection and history filtering. Avoid cloud inference, automatic downloads and startup file edits. Never prompt in noninteractive shells. Return 127 without executing a suggestion if setup is cancelled or no provider is usable.

## Open questions
None.
