# Scientific source snapshots

These selected, byte-identical source files document the executed game,
policy, payoff and analysis implementations and major diagnostic variants.
Their original relative module layout is preserved within this archive.

Use the portable `studies/*/reproduce.py` scripts for data verification. These
source snapshots are not the default executable pipeline: collection-specific
inputs and runtime adapters are not all distributed here. They do not include
credential brokers or paid execution drivers.

`pgg_opacity_check` is a shelved design. Its information-aggregation argument
was withdrawn after the monotone-deduction leakage check; its source is retained
for the record, not recommended as a valid new experiment. The early repair and
mixed-model sources represent their own versions, not extra main-study games.

See `SOURCE_SNAPSHOT_MANIFEST.json` for source hashes and the study registry for
which results each implementation supports. The fixed-10 main source is distinct
from the root legacy Qwen `payoff_rules.py` and `scoring.py`.
