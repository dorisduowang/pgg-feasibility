# Language and automated enforcement in public goods games

**An independent research project by Duo Wang (Doris Wang).**

How does making public language an input to automatic enforcement change
cooperation, strategic expression, and collective earnings? This repository
contains experimental records, analytical benchmarks, public game data,
figures, and offline reproductions of a continuing research project.

## Current result

Twelve fresh 15-round games were allocated to six blocks. Each contained one
contribution-history policy (H) and one history-plus-language policy (H+L).
Both allowed public communication. In this fixed-reference-10 implementation,
adding the language rule **reduced mean group net earnings by 367.0 tokens
(21.25%)**, with a negative contrast in every block.

| Full-game outcome, six games per policy |       H |     H+L |
| --------------------------------------- | ------: | ------: |
| Group net earnings, all 15 rounds       | 1,727.4 | 1,360.4 |
| Contribution per player-round           |   14.65 |    4.46 |
| Rounds with punishment active           |    0.50 |    6.83 |
| Actual sanction deductions              |       0 |       0 |

The pre-specified exploratory 95% t interval for the six block differences is
[-566.26, -167.74]. The loss came from lower contributions, not realized
punishment costs. Contributions already differed during the first three
rounds, when enforcement was unavailable. This is the total effect of the
disclosed policy; these paths do not separately identify mediation.

![Full-game earnings and all six policy contrasts](figures/full_policy_comparison.svg)

## Complementary evidence

- **Complete-policy comparison:** the 12-game study above. Old pilot games are
  excluded from its primary estimate. [Data and reproduction](studies/current_policy/)
- **Controlled reference inheritance:** a separate four-pair experiment changes
  which policy-generated messages become a later scoring reference. Fresh
  communication and free contributions produce a mean controlled,
  probability-weighted continuation effect of -7.296 group tokens. This is not
  an identified mediator of the -367.0 policy contrast.
  [Data and reproduction](studies/reference_inheritance/)
- **Incremental-warning audit:** whole-game-held-out analysis of the six H games
  finds no stable predictive increment from the tested lexical features where
  language could add enforcement. This does not rule out all language methods.
  [Data and reproduction](studies/early_warning/)

The [study registry](data/research_registry.json) and
[research history](docs/study-history.md) cover earlier enforcement-demand,
mixed-model, communication and interface diagnostics, alongside shelved and
unexecuted designs. Rule versions and experimental units are kept separate.

## Explore

- [Illustrated research note](https://dorisduowang.github.io/pgg-feasibility/), preserving the original Qwen interactions with current research updates
- [Complete study registry](https://dorisduowang.github.io/pgg-feasibility/research.html)
- [Research overview](docs/overview.md)
- [Question coverage and unfinished tests](docs/research-question-coverage.md)
- [Game and analytical benchmarks](docs/theory.md)
- [Related work](docs/related-work.md)
- [Planned mechanism study](docs/future-mechanism.md), explicitly unexecuted
- [Data and reproducibility](docs/reproduction.md)
- [Original Qwen feasibility article](archive/qwen-20261120/)

## Reproduce without model calls

```bash
python3 reproduce.py
```

This standard-library entry audits saved data. It does not read API credentials,
generate responses, download model weights, or incur API charges. Study-specific
instructions are in the reproduction guide.

For a local site preview, run `python3 -m http.server 8000` and open
`http://localhost:8000/`.

## Scope and citation

The main comparison has one agent model and six games per arm; the reference
study has four producer pairs from one common history. Players, messages,
branches and API returns are not additional independent experimental units.
The project does not establish language superiority over structured reports,
optimal adaptive timing, human generalization, or a first-ever feedback theory.

Application documents, private correspondence, credentials and provider-internal
responses are not included. Use [CITATION.cff](CITATION.cff) when citing this
evolving research artifact. Updated 2026-11-27.
