# Measurement and the timing of compliance

Interpretation updated 3 December 2026. These diagnostics reuse existing
observations; they add no games, model calls, scorer calls or research spending.
The latest behavioral experiment completed on 27 November.

## What the two policy samples establish

The 60-block announcement experiment compares H, SHADOW and LIVE in 180 fresh
openings. All first 3 rounds are forced OFF. LIVE earns 54.19 fewer tokens than
SHADOW (16.45%), with the pre-specified 98.75% interval [−70.37, −38.01]. This
is an effect of the announced policy arrangement before a realized sanction.
It does not separate the connection to one's own messages from the added
enforcement route or establish why agents change their contributions.

The earlier 6-block pilot contains 12 complete 15-round games. Its language
policy earns 367.0 fewer tokens than H (21.25%). Actual fines and sender costs
are zero in every game: the earnings loss is a contribution outcome rather
than money deducted as punishment. The samples estimate different outcomes;
the new openings do not update the rounds 4–15 effect.

## Compliance and the forecast baseline

In the complete language-policy games, the 41 ON group-rounds contain 164
individual choices, all equal to 8, the lowest contribution avoiding a fine.
In the 49 OFF group-rounds, 164 of 196 choices equal 0. The current state is
announced before contributions. Because that state depends on earlier play,
this comparison describes timing rather than a randomized punishment effect.

The forecast diagnostic uses within-game mean contributions and identical
origins, rounds 5–14, targeting rounds 6–15. There are 10 targets per game,
120 in total. A trailing window of 1 is persistence. Windows 2, 3 and 5 average
only data already observed at each origin. Each average reduces mean absolute
error in all 6 language-policy games, but only 2 of 6 H games.

| Window          | H: mean absolute error | Language policy: mean absolute error |
| --------------- | ---------------------: | -----------------------------------: |
| 1 (persistence) |                 2.2583 |                               7.0667 |
| 2               |                 2.3667 |                               4.2000 |
| 3               |                 2.5194 |                               4.9333 |
| 5               |                 2.6383 |                               4.4033 |

The units are tokens of mean individual contribution. A smoothed prediction
can reduce errors on a swinging path without representing sustained
cooperation. Prediction accuracy, compliance during active enforcement, and
complete-game welfare therefore answer different questions. This retrospective
diagnostic is distinct from the held-out language early-warning audit.

## Literal proposals in the agent openings

A post-hoc extraction reads a single numerical contribution target in a
`let's` / `let’s` clause, following `contribute`, `contributing`, `aim for`,
`start with` or `match`. Only digits 0–20 are accepted. Ambiguous and unmatched
text remains unknown. The exact regular expressions are in the script below.

| First-round messages (240 per condition) |   H | SHADOW | LIVE |
| ---------------------------------------- | --: | -----: | ---: |
| Any matched target                       | 235 |    227 |  217 |
| Target 20                                | 122 |    154 |   66 |
| Unknown or ambiguous                     |   5 |     13 |   23 |

Across all 3 opening rounds, a proposal of 10 accompanies the speaker's own
contribution of 0 in 9 of 142 matched cases under H, 39 of 221 under SHADOW,
and 300 of 561 under LIVE. Overall target coverage is 312/720, 591/720 and
673/720, respectively. These rates are specific to the narrow literal rule.

The observations show a difference in explicit proposals and their relationship
with actions under these policy arrangements. They do not explain the earnings
effect. A group recommendation is not a personal commitment; proposals of 10
and actions of 0 can become more frequent independently. These counts establish
neither deception nor preference falsification. Messages are nested within
60 randomized blocks, not 2,160 independent replicates. Rules were specified
after inspection, so no confirmatory tests are reported. Independent semantic
coding and a design isolating communication's behavioral effect would be
needed to support a mediation account.

## Human text clustering

This separate measurement check concerns 433 nonblank private pregame comments
from [Morgan, Mason and Shupp's replication data](https://data.mendeley.com/datasets/wz77fd99cz/1).
The comments come from 109 players in the project's 110-game, 6-session subset.
They are private requests to a policymaker, not public AI-to-AI messages.

Reading comments near the cluster centers exposed a masking artifact: 70 bare
numerical replies collapsed to the same input, `amount`. On the same remaining
363 comments, original and masked representations yield silhouette scores of
0.083 and 0.091, a gap of 0.008 rather than the full-sample gap of 0.043. The
adjusted Rand index between these partitions is 0.956. The new length audit
reproduces all three values from the same cached encoder revision.

### Completed length audit

The fixed masked partition has 209 shorter-median and 154 longer-median
comments, with medians of 9 and 21 words. A length-only spline classifier,
evaluated by leaving out entire sessions, predicts those fixed labels with
balanced accuracy 0.7109 and AUC 0.6967. This is an association with an already
fitted partition, not independent evidence of a strategy class.

Exact matching within session and original whitespace word count retains
58 pairs (116/363 comments, 31.96%). Each comment is used at most once. The
word-count distribution is identical between matched clusters, with median
6.5 in each. The matched sample covers the short-comment overlap and cannot
stand for the entire long-comment tail.

| Content among the 58 pairs       | Shorter-median cluster | Longer-median cluster |
| -------------------------------- | ---------------------: | --------------------: |
| Explicit reason: yes             |                     26 |                    26 |
| Explicit reason: no              |                     24 |                    32 |
| Explicit reason: unclear         |                      8 |                     0 |
| Original authors' technical code |                      2 |                     8 |

The explicit-reason review used all 116 comments, shuffled without cluster,
pairing, source codes or game outcomes. It is one assistant's exploratory
coding, not independent human validation. A benefit claim counts as a reason
without needing to be correct; a bare request does not. Unclear cases stay
separate. The identical yes counts do not establish equal underlying reason
rates, but the observations do not support calling one cluster reason-giving
and the other bare requests.

The source authors' technical-comment code provides a separate content label.
Predicting it with a length spline gives held-session log loss 0.39891 and
Brier loss 0.12796. Adding a k=2 cluster fitted within each training fold gives
0.39461 and 0.12562, respectively. AUC changes from 0.81210 to 0.81988; log
loss improves in 4 of 6 sessions. The fully pooled fixed-label sensitivity is
preserved in the package, but the stricter training-fold result is used for
interpretation. Neither model uses game outcomes.

Removing each masked embedding dimension's fitted spline association with
length and refitting k=2 yields ARI −0.00146 with the original partition.
That sensitivity shows the original division depends on how length-related
variation is represented. It does not isolate a causal length effect or
establish that all remaining variation is semantic.

Together, these checks identify a substantial length axis and a small, uneven
increment for the source content label. A continuous description of request
formulation fits this evidence better than naming two strategies or
personalities. These measurements do not establish persuasion success and
do not explain the separate agent-policy earnings effect.

The [public audit package](../analysis/human_text_length/) includes data,
cached embeddings, exact pairing, review codebook/codes and offline analysis:

```bash
OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 \
  python3 analysis/human_text_length/reproduce.py
```

This statistical refit uses no model service. Reconstructing the existing
features used the locally cached MiniLM revision, with no downloads, paid
calls or new games. The package states its dependencies and distinguishes
local sentence encodings from new API calls.

## Recompute the agent-data diagnostics

```bash
python3 analysis/existing_data_diagnostics.py
```

The standard-library script recomputes the state descriptions, forecast errors,
and literal counts directly from the released complete-game and announcement
data, then verifies the [saved summary](../analysis/saved_data_diagnostics.json).
The summary records hashes of both inputs. `--write` explicitly regenerates
the summary. Neither mode reads credentials or loads a model.

The six primary study reproductions remain separate:

```bash
python3 reproduce.py
```
