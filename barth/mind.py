"""Barth's mind: a tiny byte-level transformer.

Genesis state: random weights. It perceives raw bytes (0-255) and has no
built-in vocabulary, words, grammar or facts. Everything it can say must be
learned from experience.

Why a transformer: it can look back over everything it has in mind at once, so it
can learn to find what it was told and use it. A recurrent mind of similar size
memorized answers but never learned that (see research/decisions/001-transformer-mind.md).
"""

from __future__ import annotations

import math

import torch
import torch.nn as nn
import torch.nn.functional as F

VOCAB = 256  # raw bytes: the only innate "alphabet"
NEWLINE = ord("\n")


class Mind(nn.Module):
    def __init__(self, d: int = 128, layers: int = 4, heads: int = 4, context: int = 384):
        super().__init__()
        self.config = {"d": d, "layers": layers, "heads": heads, "context": context}
        self.context = context
        self.embed = nn.Embedding(VOCAB, d)
        self.pos = nn.Embedding(context, d)
        self.blocks = nn.ModuleList(self._block(d, heads) for _ in range(layers))
        self.norm = nn.LayerNorm(d)
        self.out = nn.Linear(d, VOCAB)

    @staticmethod
    def _block(d: int, heads: int) -> nn.TransformerEncoderLayer:
        return nn.TransformerEncoderLayer(d, heads, 4 * d, dropout=0.0, batch_first=True,
                                          norm_first=True)

    def forward(self, x: torch.Tensor, h=None):
        x = x[:, -self.context:]
        n = x.shape[1]
        mask = torch.triu(torch.full((n, n), float("-inf")), 1)
        y = self.embed(x) + self.pos(torch.arange(n))
        for blk in self.blocks:
            y = blk(y, src_mask=mask, is_causal=True)
        return self.out(self.norm(y)), None

    def grow(self) -> nn.Module:
        """Add one layer on top that starts as a pass-through, so behaviour is unchanged.

        In a pre-norm block the output is x + attention(...) + mlp(...). Zeroing the last
        projection of both makes the new block return x exactly; training then gives it
        a role. Returns the new block so an optimizer can start tracking it.
        """
        d, heads = self.config["d"], self.config["heads"]
        blk = self._block(d, heads)
        for lin in (blk.self_attn.out_proj, blk.linear2):
            nn.init.zeros_(lin.weight)
            nn.init.zeros_(lin.bias)
        self.blocks.append(blk)
        self.config["layers"] += 1
        return blk

    def params(self) -> int:
        return sum(p.numel() for p in self.parameters())

    def loss(self, seqs: list[bytes], weights: list[float] | None = None) -> torch.Tensor:
        """Mean next-byte prediction error (nats) over a batch of byte strings."""
        seqs = [s[-(self.context + 1):] for s in seqs if len(s) >= 2]
        if not seqs:
            return torch.tensor(0.0)
        n = max(len(s) for s in seqs)
        x = torch.zeros(len(seqs), n, dtype=torch.long)
        mask = torch.zeros(len(seqs), n - 1)
        for i, s in enumerate(seqs):
            x[i, : len(s)] = torch.tensor(list(s))
            mask[i, : len(s) - 1] = 1.0
        logits, _ = self(x[:, :-1])
        nll = F.cross_entropy(logits.reshape(-1, VOCAB), x[:, 1:].reshape(-1), reduction="none")
        nll = nll.view(len(seqs), n - 1) * mask
        per_seq = nll.sum(1) / mask.sum(1)
        w = torch.tensor(weights if weights else [1.0] * len(seqs))[: len(seqs)]
        return (per_seq * w).sum() / w.sum()

    @torch.no_grad()
    @torch.no_grad()
    def surprise(self, seq: bytes, start: int = 0) -> float:
        """Bits per byte: how unexpected this experience was. Random mind ~8.

        start: only count bytes from this position on (e.g. the answer after a question).
        """
        if len(seq) < 2:
            return 0.0
        if start <= 0:
            return self.loss([seq]).item() / math.log(2)
        cut = max(0, len(seq) - (self.context + 1))  # what fits in mind
        seq, start = seq[cut:], max(1, start - cut)
        x = torch.tensor([list(seq[:-1])])
        y = torch.tensor(list(seq[1:]))
        ce = F.cross_entropy(self(x)[0][0], y, reduction="none")
        return ce[start - 1:].mean().item() / math.log(2)

    @torch.no_grad()
    def speak(self, context: bytes, max_len: int = 160, temperature: float = 0.8,
              generator: torch.Generator | None = None, fast=None,
              trace: list | None = None) -> bytes:
        """Continue the context byte by byte until a newline.

        fast: optional FastMemory. Its recall is blended with the mind's own prediction.
        trace: if given, gets one (byte, recalled: bool, match_len) per byte spoken.
        """
        self.eval()
        ctx = context or b"\n"
        out = bytearray()
        for _ in range(max_len):
            logits, _ = self(torch.tensor([list(ctx + bytes(out))]))
            probs = F.softmax(logits[0, -1] / max(temperature, 1e-3), dim=-1)
            k, recalled = 0, False
            if fast is not None:
                p_fast, lam, k = fast.recall(ctx + bytes(out))
                if p_fast is not None:
                    # trust whichever system is more sure: an unsure mind defers to recall
                    lam = 1 - (1 - lam) * float(probs.max())
                    mixed = (1 - lam) * probs + lam * p_fast
                    b = int(torch.multinomial(mixed, 1, generator=generator))
                    recalled = bool(lam * p_fast[b] > (1 - lam) * probs[b])
                else:
                    b = int(torch.multinomial(probs, 1, generator=generator))
            else:
                b = int(torch.multinomial(probs, 1, generator=generator))
            if b == NEWLINE:
                break
            out.append(b)
            if trace is not None:
                trace.append((b, recalled, k))
        self.train()
        return bytes(out)
