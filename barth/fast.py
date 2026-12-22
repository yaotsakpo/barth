"""Fast memory: Barth can use what it experienced *immediately*, before any learning.

Two learning systems, like a brain's hippocampus and cortex:
- slow (mind.py): weights change a little with every experience; skill builds up.
- fast (here): exact recall. While speaking, find the longest stretch of the current
  context that also appears in memory, and lean toward what came next there.
  One exposure is enough. Nothing is pretrained: it can only recall what it lived.

The longer the match, the more Barth trusts recall over skill.
"""

from __future__ import annotations

import torch

from .mind import VOCAB

SEP = b"\x00"       # boundary between memories: recall never crosses it
MAX_MATCH = 48      # longest context stretch it tries to match
MAX_HITS = 64       # most recent occurrences it consults
TRUST = 1.0         # lambda = k / (k + TRUST): longer exact matches are trusted more


class FastMemory:
    def __init__(self, texts: list[str]):
        # most recent memories last; rfind searches backwards, so recent wins ties
        self.corpus = SEP + SEP.join(t.encode("utf-8", errors="replace") for t in texts) + SEP

    def recall(self, context: bytes) -> tuple[torch.Tensor | None, float, int]:
        """Next-byte distribution from recall, how much to trust it, and the match length."""
        c = self.corpus
        for k in range(min(MAX_MATCH, len(context)), 0, -1):
            pat = context[-k:]
            if SEP in pat:
                continue
            counts = torch.zeros(VOCAB)
            end, hits = len(c), 0
            while hits < MAX_HITS:
                i = c.rfind(pat, 0, end)
                if i < 0:
                    break
                nxt = c[i + k] if i + k < len(c) else 0
                if nxt != 0:  # a memory boundary is not evidence of what comes next
                    counts[nxt] += 1
                    hits += 1
                end = i + k - 1  # allow overlapping matches
                if end <= 0:
                    break
            if hits:
                return counts / counts.sum(), k / (k + TRUST), k
        return None, 0.0, 0
