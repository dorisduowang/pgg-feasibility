# Human comment clusters: length audit

This retrospective analysis completes the length check for the existing
human-comment partition. It uses Morgan, Mason and Shupp's public human comments,
not new public-goods games. It adds no API requests, agent decisions or research
spending.

## Results

- The original 363-comment analysis reproduces: masked silhouette 0.09147,
  original silhouette 0.08289, original/masked ARI 0.95627, and median lengths
  of 9 versus 21 words.
- A length-only spline classifier predicts the fixed pooled cluster labels
  with leave-one-session-out balanced accuracy 0.71087 and AUC 0.69668.
  Its target is an already fitted partition; this is a descriptive association
  check, not an evaluation of an independently learned strategy label.
- Exact matching within session and original word count retains 58 pairs,
  or 116/363 comments (31.96%). Both matched groups have median length 6.5.
  The overlap sample is much shorter than the full corpus and does not
  represent its long-comment tail.
- The source authors' technical-comment code occurs in 2/58 versus 8/58
  matched comments. A separate review of explicit reasons finds 26 yes,
  24 no and 8 unclear in the shorter-median cluster, compared with 26 yes,
  32 no and 0 unclear in the longer-median cluster. Unclear is not recoded
  as no; identical yes counts do not establish equal underlying reason rates.
- Predicting the source technical code from length plus a **training-fold
  fitted** cluster reduces held-session log loss from 0.39891 to 0.39461,
  and Brier loss from 0.12796 to 0.12562. AUC changes from 0.81210 to 0.81988.
  Log loss improves in 4 of 6 sessions. All preprocessing and cluster centers
  for this evaluation use the training sessions only.
- Residualizing each embedding dimension on the specified length spline and
  refitting k=2 produces ARI −0.00146 with the original partition. This
  representation sensitivity does not estimate a causal share due to length.

Length is a substantial axis of the fitted partition. Some information about
the source content code remains beyond length, with a small and uneven
held-session increment. These results support describing variation in request
formulation; they do not validate distinct strategies, personalities, truthful
reports or successful persuasion.

## Reproduce

The cached feature export makes analysis possible without loading an encoder
or contacting a model service:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  python3 analysis/human_text_length/reproduce.py
```

The recorded runtime is Python 3.13.5, NumPy 2.1.3, pandas 2.2.3 and
scikit-learn 1.6.1. The default command verifies the saved summary and pair
assignments. `--write` explicitly regenerates the summary and review tables.
`plot.py` draws the SVG/PNG with matplotlib; it adds no inference.

`AUDIT_PLAN.json` records the choices and the evaluation correction. The initial
auxiliary calculation used fixed pooled cluster labels. Its log loss, 0.38406,
is preserved as a sensitivity. The stricter training-fold fit above is used for
the website's interpretation. No outcome-based tuning, caliper relaxation,
confirmatory p-values or cluster-count search is performed in this audit.

The assistant review uses all 116 matched comments, shuffled with cluster,
pairing, source content codes and game outcomes hidden. Its codebook and codes
are released. This is one assistant's exploratory coding, not independent
human validation. The source technical categories predate this analysis and
provide a separate auxiliary label, not a direct measure of reason quality.

## Inputs and attribution

Source: Morgan, S. N., Mason, N. M., and Shupp, R. S. (2019),
[Data for: The Effects of Voice With(out) Punishment: Public Goods Provision
and Rule Compliance](https://doi.org/10.17632/wz77fd99cz.1), version 1,
licensed CC BY 4.0. The linked [article](https://doi.org/10.1016/j.joep.2019.102190)
describes the experiment.

`comments.csv` is a derived, outcome-free export: 433 nonblank comments,
anonymous IDs, source request/type codes and original whitespace word count.
`retained` excludes the 70 replies that become `amount` alone after digit
masking. No chosen policymaker rules, contribution outcomes or payoffs are
included. Source codes are 0 general, 1 numeric, 2 technical and 3 emotional;
they are not personality types.

`embeddings.npz` contains normalized 384-dimensional original and masked
MiniLM features. The existing checkpoint revision is
`1110a243fdf4706b3f48f1d95db1a4f5529b4d41`. It was read from the local cache
to reconstruct 866 sentence encodings, without downloads or API calls.
`feature_provenance.json` records the original prepared-data hash and source.
`summary.json` hashes both public analysis inputs.
