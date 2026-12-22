# 001: Barth's mind is a tiny transformer, not a recurrent network

Date: 2026-12-21. Status: adopted.

## Question

Can Barth's mind learn to answer from what it was told ("the key is under the bed" ... "where is the key?") rather than memorize answers? Without that skill, no game can teach it to answer questions.

## Test

`where is X?` examples: 4 facts held in mind, then the question, then the answer (the matching fact). 1,500 training batches of 32. Quiz on objects never asked about in training ("untaught") and on words never seen ("new"), greedy decoding, 40 questions per group. Script: kept in the session scratchpad, to be moved to `experiments/`.

| Mind | Params | Training world | Drilled | Untaught | New | Time (M4 CPU) |
|---|---|---|---|---|---|---|
| GRU, 2x384 | 1.52M | 10 fixed objects | 72% | 0% | 0% | 15 min |
| Transformer, 4x128 | 0.89M | 10 fixed objects | 62% | 0% | 0% | 8 min |
| GRU, 2x384 | 1.52M | made-up names | 0% | 0% | 0% | 5 min |
| Transformer, 4x128 | 0.89M | made-up names | 45% | 65% | 0% | 7 min |

"New" stayed at 0% for all because new places began with prepositions absent from training ("behind", "inside"); the transformer did copy the unseen object name ("the frog is on the floor").

## Decision

1. The mind is a transformer (4 layers, width 128, 4 heads, 384-byte context). Still random at birth, still bytes only.
2. Games must carry variety. A fixed small world teaches memorization; many new names force the skill of using what was said. This is the main rule for game authors.

## Limits

One seed per arm, one task, short training. Enough to choose a direction, not to claim a result.
