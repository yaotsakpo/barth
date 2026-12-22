# 002: Use existing methods instead of home-made ones

Date: 2026-12-22

## Context

A survey of prior work ([reports/Barth prior art landscape.md](../../reports/Barth%20prior%20art%20landscape.md)) found that almost every piece of Barth already exists under another name. Barth's own contribution is the combination: a from-scratch mind raised by its owner, with the owner governing how it learns. So wherever a standard method exists, Barth should use it.

## Changes

| Was | Now | Why |
|---|---|---|
| Home-made 3-gram scoring with IDF | BM25 (`rank_bm25`) over character 3-grams, with stop terms (pieces in over 5% of lines dropped from the query) | Standard ranking. Without stop terms, BM25 alone brought back earlier questions instead of the fact, the same bug the old 5% rule fixed. The raised `overnight` Barth scored the same on where-is with the new search (75% untaught, 54% made-up, 100 questions). |
| Surprise-weighted sampling, no correction | Prioritized experience replay with importance-sampling weights (correction 0.5) | Schaul et al. 2016. Only the surprise skew is corrected; favouring lessons stays on purpose. |
| Nothing against loss of plasticity | Continual backpropagation with its bias correction (renewal 1e-4 per step, maturity 100) | Dohare et al. 2024: long-running learners lose the ability to learn; replay does not fix it. |
| Reflection adopted a winner from one split | Same exploit/explore step (PBT), but the winner must also win on a second split | Held-back sets are tiny and scores noisy; a 2026 audit of self-improvement studies found most never re-ran their loop. |
| Growth backups only | Snapshot before every sleep (last 5 kept) and owner-only `/rollback` | No method can certify that an open-ended update stayed local (2026 change-envelope work); rollback is the practical safety net. |

## Not built, on purpose

- A hyperparameter-search framework (Ray Tune, Optuna): one small mind per sleep on a laptop needs a few trials, not a framework.
- A continual-learning framework (Avalanche, Mammoth): built for image classification; their metrics are worth borrowing, not the code.
- Code-rewriting self-improvement (Darwin Gödel Machine, AlphaEvolve): needs a pretrained LLM, which Barth does not have.
- A new policy language or approval protocol: when Barth asks for outside abilities, use MCP's authorization flow and the owner's inbin-gate / inbin-guard.

## Kept as Barth's own

The gate over learning settings and brain size, praise and teaching as replay priority, and the fast-memory/skill display in the CLI.
