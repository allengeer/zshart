# Plan: Local provider discovery and first-run setup (from spec.md 2026-12-30)

## Files that change
Add settings.py, providers.py, AppleProvider.swift, tests/test_settings.py and tests/test_providers.py.
Update helper.py, zshart.zsh, package_cask.py, Casks/zshart.rb, README.md, tests/test_shell.py and tests/test_package.py.

## Order of work
1. Validate nonempty environment values over saved preferences over discovery. Lock private config updates and replace atomically. Save confirmed answers only, never history or grants.
2. Use bounded, prompt-free probes in order. Check GPUPipeline models() on a trusted local socket for V3 or the requested local model. Check Foundation Models availability via Swift and skip unavailable Apple Intelligence. For Ollama use direct loopback HTTP without proxies or redirects. Require positive local model evidence and reject remote or ambiguous metadata. Never switch a pinned provider.
3. Add interactive setup for unresolved required values, including ambiguous model choices. Cancel without saving. Explain the pinned failure or summarize all automatic failures before offering session disable, persistent disable or cancel on unavailability. Send session state to the parent shell. Add zshart-config status, setup, enable, disable and reset. Keep grants intact.
4. Check disable state and sensitive input before discovery. Send filtered context once to the chosen provider. Apply existing validation and approvals. Return 127 on failure or cancellation. Preserve noninteractive bypass and benchmark capture.
5. Use a trusted Python runtime independent of GPUPipeline. Build and bundle the Swift helper at release time. Update the cask checksum, dependencies, caveats and shared tap instructions.

## Risks
Missing local evidence can exclude providers. Report why in status. Guard against stalled probes, config races and setup answers entering history. Roll back by disabling recovery or restoring the prior client. Leave services, grants and startup files untouched.

## Proof
Use disposable homes and simulated providers for priority, pinned and automatic failure explanations, remote rejection, timeouts, no replay, missing values, cancellation, concurrent saves, history and approval tests. Verify both disable modes, re-enable, reset and noninteractive behavior in Zsh. Test the extracted archive without GPUPipeline. Check available real providers with synthetic input only. No Docker, live generated command execution, training or benchmark changes.

## Approved scope changes
After initial implementation the user requested multiword prompts, configurable suggestion output and Homebrew initialization. The launcher zshart and onboarding.py implement explicit opt-in startup integration. Homebrew may offer setup, and only an affirmative response permits editing the marked block. tests/test_package.py exercises activation and removal in disposable homes.
