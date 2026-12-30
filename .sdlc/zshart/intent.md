# Intent: AI-aware Zsh command recovery
Author: Unconfirmed. Status: accepted.

## Problem
When Zsh cannot find a command, users need a way to turn their input into a Linux command without manually looking up the syntax.

## Proposed outcome
Zsh corrects typos while preserving any input token that names an existing filesystem entry, even if the name looks misspelled. Zsh automatically runs low-risk suggestions. It asks for approval before running mv, rm, chmod, chgrp, or any command using sudo. Users can approve a suggestion once, allowlist it for the current shell session, or allowlist it permanently across sessions. Declining leaves the suggestion unexecuted. A live Zsh benchmark measures command accuracy, response time, typo correction, preservation of existing filesystem names, and whether the approval rules hold.

## Affected users and systems
Interactive Zsh users, their files and system permissions, and the local GPUPipeline service.

## Constraints
Build 1,000 text-to-Linux-command benchmark pairs, fine-tune a LoRA adapter for Qwen/Qwen2.5-1.5B-Instruct, and use GPUPipeline for inference from a .zsh extension. Include the current operating system name and version and the running Zsh version in the system prompt for every inference request. Pass the last few commands from the current Zsh session as context for each suggestion.

## Open questions
- How many recent commands should be included, and how should sensitive history be filtered?
- Should allowlist entries match only the exact command and arguments? Should the five mandatory approval categories always prompt even if allowlisted?
- Should all other unverified suggestions, including compound commands and output redirection, prompt unless allowlisted?
- Should the extension support macOS command variants?
- Should all 1,000 benchmark pairs be held out from training?
- Who is the author and intended audience? Are there accuracy, latency, privacy, or resource targets?
