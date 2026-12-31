# Zshart 0.4.0 command model comparison

**Keep V3.** None of these raw models improved the command protocol. V3 still misinterpreted four prompts, twice counting bytes instead of lines and twice returning local time for a timezone request. The next accuracy test should check units and named locations explicitly. No weights or provider settings changed.

## Direct predictions

We reused the 124 synthetic test requests from the earlier pilot across 31 operations. These are regression results. They do not estimate accuracy on unseen users. All arms received the same V3 command messages, as required for a retry from V3. This comparison does not measure the raw models in strict JSON mode.

| Model | Exact | Decoder rejects | Policy denials | Exact after policy | Warm p95 | Paired wins / losses vs V3 | 95% interval for change |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| V3 adapter | 30 | 90 | 2 | 28 | 751 ms | — | — |
| Qwen2.5 1.5B Instruct | 1 | 123 | 0 | 1 | 886 ms | 0 / 29 | −35.5 to −12.9 pp |
| Qwen2.5 0.5B Instruct | 6 | 108 | 1 | 5 | 365 ms | 1 / 25 | −29.8 to −10.5 pp |
| Qwen2.5 Coder 1.5B Instruct Q8_0 | 0 | 124 | 0 | 0 | 785 ms | 0 / 30 | −36.3 to −13.7 pp |

Exact means the operation and all literal arguments matched before policy. We resampled whole operation families 10,000 times. [Per-operation changes and decisions](shadow.json) include the separate policy check in an empty directory. No approval or execution occurred. A policy pass says nothing about whether the requested file exists. No wrong write passed the decoder in this set. Markdown fences began 97 Coder replies and 109 raw 1.5B replies. The decoder does not extract shell text from Markdown.

## Fallback

The production dispatcher replayed recorded responses with simulated consent. All V3 responses were nonempty, so no natural retries occurred. Added latency and paired gains were zero. A decoder rejection does not authorize another provider.

In a separate fault test, we substituted an empty V3 reply for every request. Each backup received 124 retries with zero duplicate attempts. Compared with an unanswered request, the 1.5B, 0.5B and Coder arms gained 1, 6 and 0 exact answers respectively with zero exact answers lost. The 0.5B backup also produced ten wrong interpretations. Added warm inference p95 equaled each backup's direct p95 above. This estimate excludes human consent, service startup and dispatch overhead.

## Reproduce

[Model hashes, templates, load times and memory](shadow-models.json) identify the local snapshots. MLX used fresh processes and BF16 weights, with the selected V3 adapter on the 1.5B base. Load times were measured separately in new processes with OS caching possible. Coder used its embedded template on a private Unix socket. Its upstream revision was unverified, so it is ineligible for promotion. Qwen3 1.7B was unavailable locally. MLX peak allocation and Coder maximum RSS measure different things. Some runs overlapped on the same Mac, so latency is descriptive. The timings exclude the first prompt and include local client overhead.

Use the pinned local weights, adapter and GGUF in the named variables. Run from the repository root with the study dependencies installed. Generation is greedy, one prompt at a time, with the runtime's default end tokens and a 96-token evaluation cap. The shared GPUPipeline service is never contacted.

```zsh
python intent_training.py shadow-data
mkdir shadow-runs
for arm in v3 base small; do
  model=$BASE
  extra=()
  [[ $arm == v3 ]] && extra=(--adapter "$V3")
  [[ $arm == small ]] && model=$SMALL
  python intent_eval.py --model "$model" "${extra[@]}" --data shadow-data/test.jsonl --batch-size 1 --v3-command --output shadow-runs/$arm.jsonl
done
python shadow_coder.py "$GGUF" shadow-data/test.jsonl shadow-runs/coder.jsonl
python shadow_compare.py shadow-runs shadow-data/test.jsonl base small coder
```
