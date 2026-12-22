"""Renewal: keeps a long-lived mind able to learn (continual backprop).

A network that keeps learning for a long time slowly loses the ability to learn new
things ("loss of plasticity", Dohare et al., Nature 2024). Replay does not fix it.
Their fix, continual backpropagation, is used here as published: every learning step,
a tiny fraction of the hidden units that have been around long enough and contribute
least are given fresh random input weights and zero output weights, and their average
contribution is moved into the next layer's bias. So behaviour barely changes at that
moment (those units contributed least), and the fresh unit then learns anew.

Units live in each layer's feed-forward part (linear1 -> relu -> linear2).
Contribution utility of unit j: running average of |activation_j| * sum |outgoing weights_j|.
"""

from __future__ import annotations

import math

import torch
import torch.nn.functional as F


class Renewal:
    def __init__(self, decay: float = 0.99, maturity: int = 100):
        self.decay, self.maturity = decay, maturity
        self.util: list[torch.Tensor] = []
        self.mean: list[torch.Tensor] = []  # running mean activation, for the bias correction
        self.age: list[torch.Tensor] = []
        self.debt: list[float] = []
        self.renewed = 0
        self._acts: dict[int, torch.Tensor] = {}
        self._hooks = []

    # ---------- persistence ----------

    def state_dict(self) -> dict:
        return {"util": self.util, "mean": self.mean, "age": self.age, "debt": self.debt,
                "renewed": self.renewed}

    def load_state_dict(self, s: dict) -> None:
        self.util, self.age, self.debt = s["util"], s["age"], s["debt"]
        self.mean = s.get("mean") or [torch.zeros_like(u) for u in self.util]
        self.renewed = s.get("renewed", 0)

    def _fit(self, mind) -> None:
        for blk in list(mind.blocks)[len(self.util):]:  # a grown mind has new layers
            n = blk.linear1.out_features
            self.util.append(torch.zeros(n))
            self.mean.append(torch.zeros(n))
            self.age.append(torch.zeros(n))
            self.debt.append(0.0)

    # ---------- watching one learning step ----------

    def watch(self, mind):
        """Record unit activity during the next forward pass (hooks removed by after_step)."""
        self._fit(mind)
        for i, blk in enumerate(mind.blocks):
            def hook(_m, _inp, out, i=i):
                self._acts[i] = F.relu(out).detach().reshape(-1, out.shape[-1]).mean(0)
            self._hooks.append(blk.linear1.register_forward_hook(hook))

    def after_step(self, mind, opt, rate: float) -> int:
        for h in self._hooks:
            h.remove()
        self._hooks = []
        replaced = 0
        for i, blk in enumerate(mind.blocks):
            if i not in self._acts:
                continue
            out_w = blk.linear2.weight.detach().abs().sum(0)
            self.util[i] = self.decay * self.util[i] + (1 - self.decay) * self._acts[i] * out_w
            self.mean[i] = self.decay * self.mean[i] + (1 - self.decay) * self._acts[i]
            self.age[i] += 1
            mature = (self.age[i] > self.maturity).nonzero().flatten()
            self.debt[i] += rate * len(mature)
            n = min(int(self.debt[i]), len(mature))
            if n <= 0:
                continue
            self.debt[i] -= n
            idx = mature[self.util[i][mature].argsort()[:n]]
            self._renew(blk, idx, opt, self.mean[i][idx])
            self.util[i][idx] = 0.0
            self.age[i][idx] = 0
            replaced += n
        self._acts = {}
        self.renewed += replaced
        return replaced

    @staticmethod
    @torch.no_grad()
    def _renew(blk, idx: torch.Tensor, opt, mean_act: torch.Tensor) -> None:
        l1, l2 = blk.linear1, blk.linear2
        l2.bias += l2.weight[:, idx] @ mean_act  # keep the old units' average contribution
        bound = 1 / math.sqrt(l1.in_features)  # PyTorch's default init range for Linear
        l1.weight[idx] = torch.empty(len(idx), l1.in_features).uniform_(-bound, bound)
        l1.bias[idx] = 0.0
        l2.weight[:, idx] = 0.0
        for p, sel in ((l1.weight, (idx,)), (l1.bias, (idx,)), (l2.weight, (slice(None), idx))):
            st = opt.state.get(p)
            if st:  # forget the optimizer's momentum for the renewed weights
                for k in ("exp_avg", "exp_avg_sq"):
                    if k in st:
                        st[k][sel] = 0.0
