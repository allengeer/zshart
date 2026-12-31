# Slot adapter confirmation protocol

Use the [existing gates](release-plan.md) unchanged, with new wording and paths. The previous confirmation and 72 refusal cases are now development regressions. Choose the highest exact count across 280 development examples among steps 80, 160 and 240 with zero wrong writes and zero false accepts. Prefer earlier steps for ties. If none pass, stop before confirmation. Step 80 was already observed when this selection rule was recorded.

Run once on 112 new examples with the same 16 action, four incomplete and eight unsupported family structure and four filename variants per family. Compare to raw JSON 1.5B, native V3 and raw command 0.5B. Require paired gain of at least five points with positive lower bounds against all three. Count only explicit declines as correct refusals. Score the entire adapter and local decoder together. Preserve raw predictions separately, measure the effect of local checks and run policy tests. This experiment cannot authorize deployment.

## Second round

The first confirmation missed the confidence bound against the untuned base. Continue from step 160 on expanded paraphrases. Apply the same development selection to steps 40, 80 and 120. Keep the same accuracy, refusal, write and resource thresholds. Double the number of distinct wording families to 56 with the same operation mix and four new filename variants each. Resample the 56 families as blocks. Reject ambiguous source order in both rounds. This was added during fixture review before second confirmation, so the comparison is for the combined system. The first confirmation is now a regression check only.

## Third round

Round two had four false accepts from one external destination family. Continue its selected adapter for 36 steps with additional transfer and incomplete requests. Require zero false accepts and wrong writes on both development and the second-round regression before confirmation. Freeze another 56 wording families with four filenames each. Retain the same thresholds, decoder, batch size and comparison methods. Use the single final checkpoint.

## Fourth round

The third round confused appending a timestamp with creating a file. Continue step 36 with examples distinguishing edits from file metadata and a local veto for external actions, content edits and indirect write targets. Vetoes count as rejected, never as correct declines. Require zero false accepts and wrong writes across the 280 development rows and 560 prior confirmation regressions before a new 224-row comparison. The original gates, control protocols, operation mix and sampling remain fixed. Evaluate the combined model and validator. Also report the effect of the new veto separately.
