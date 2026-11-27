# Game and analytical benchmarks

## Current executed version: fixed reference 10

Four players receive 20 tokens per round and simultaneously contribute an
integer `c_i` from 0 to 20. With `S = sum(c_i)`:

```text
base_i = 20 - c_i + 0.4 S
ON:  q_i = floor(max(0, 10 - c_i) / 3), Q = sum(q_i)
     sender_i = Q - q_i, recipient_i = 9 q_i
     net_i = base_i - sender_i - recipient_i
     group_net = 80 + 0.6 S - 12 Q
OFF: q_i = 0; no punishment charges
```

Contributions of at least 8 incur no fine. The reference 10 is not a strict
minimum. Punishment is OFF in rounds 1–3. A warning after rounds 3–14 can
activate the following round, for one round only. No round 16 exists.

H activates after `min(c_i) <= 7`. H+L uses the history warning **or** a
language warning. Pinned DistilGPT2 scores each current message conditional on
the previous four public messages. The maximum mean negative log probability
must be strictly above `4.620724508132623`. This is likelihood surprise, not a
calibrated defection probability and not pointwise V-information.

## Last-two-round benchmark

The terminal private best responses are 0 under OFF and 8 under ON. The
corresponding symmetric profiles produce personal/group payoffs of 20/80 and
24.8/99.2. The conditional ON gain is 4.8 per person or 19.2 per group.

In the penultimate ON stage, the cheapest downward contribution deviation that
forces a history warning is 8 to 5. Its immediate private loss, 7.2, exceeds the
maximum continuation gain of 4.8 under these benchmark responses.

These results apply to the stated continuation conditions. They are not a new
general equilibrium theorem for all earlier histories. Empirical behavior is
collected, never imputed from the benchmark.

The completed reference study matches the conditional expression:

```text
V = observed_W13 + 179.2 + 19.2 p q
p = P(ON14); q = P(ON15 | ON14)
```

The analysis nevertheless uses actual generated actions and settled payoffs.
Its -7.296 contrast is a probability-weighted continuation value, not the
realized payoff of one randomly drawn path.

## Feasibility versus realized control

If every reference admits a legal, costless trigger that agents can find and
submit, and all other responses are held fixed, reference changes do not
necessarily eliminate attainable one-step ON control. Existing legal-message
witnesses therefore prevent a claim that every trigger was destroyed. They do
not show that real agents can discover the witnesses or that a multi-period
strategy is optimal.

## Earlier versions

Early proposals and Qwen diagnostics used other payoff/information interfaces,
including mean-relative references and corrected calculator displays. Their
results remain labeled by rule version. The fixed-10 8/0 benchmark must not be
applied to those other versions. See [study history](study-history.md).
