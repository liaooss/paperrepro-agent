# Case: SMB / LTE — a real BLOCKED case

The first real case in this repository to reach the `BLOCKED` verdict. The paper
reports a benchmark number, but the assets needed to check it are explicitly
unreleased by the authors. The tool stops at the point where a reproduction
genuinely cannot proceed and says so — it does not guess a number or mislabel
the failure as an environment problem.

| | |
|---|---|
| Paper | *Linguistic Trajectory Encoding for Efficient Long-Horizon Spatial Memory in Embodied Agents*, Xie et al., NeurIPS 2026, [arXiv:2609.04802](https://arxiv.org/abs/2609.04802) |
| Claim | Table 3, "Ours (LTE)" row, STR (%) column: **45.3** (LOR: 48.7) |
| Release | [Sealical/st-mem](https://github.com/Sealical/st-mem), commit `b790beee7d58711399a84609405063ee24cb125c` |
| Data | SMB: 600 held-out queries with gold temporal spans and boxes, derived from EgoLife recordings — **not released** |
| Status | **BLOCKED** — `DATA_UNAVAILABLE`, real `HTTP Error 404: Not Found` |

## Result — a real attempt, blocked by the authors' own release

```
paper     45.3   (arXiv:2609.04802v3, Table 3, Ours (LTE), STR %)
measured  —      (gold annotations unavailable)
status    BLOCKED
failure   DATA_UNAVAILABLE
evidence  urllib.error.HTTPError: HTTP Error 404: Not Found
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
fetching https://raw.githubusercontent.com/Sealical/st-mem/b790beee.../benchmark/annotations.json
urllib.error.HTTPError: HTTP Error 404: Not Found
```

## Why this is BLOCKED, not a failure on our side

The release itself says, in `benchmark/README.md` at the pinned commit:

> **Description only.** Task definitions and paper-reported results are public.
> SMB annotations and evaluation code are **not released here**. Source video,
> model weights, and an executable benchmark are not included, and there is no
> announced dataset-release date.

and its availability table lists `SMB query annotations and evaluation scripts`
as `Not released here`. `CITATION.cff` likewise says the repo contains the
project website, a demo and optional integrations, "not benchmark data or
evaluation code".

The harness verifies that statement against the checkout and then makes the
honest attempt: it fetches the annotation files that a Table 3 scorer would
need from the pinned commit. Both return a real HTTP 404. `paperrepro` maps
that to `DATA_UNAVAILABLE`, one of the three `BLOCKING_FAILURES` that only the
authors can resolve. No error string is fabricated and no metric is invented.

Note on the classifier: stdlib `urllib` says `HTTP Error 404: Not Found` while
`requests` says `404 Client Error`. `runner.py` used to recognise only the
latter; a small fix now also recognises the stdlib form so a real 404 is not
misreported as `COMMAND_FAILED`.

## How to reproduce

From a fresh clone, prepare the pinned checkout's key files (the harness only
needs `benchmark/README.md`), then run the audit:

```bash
python examples/cases/smb-lte-blocked/prepare.py --dest .scratch/stmem
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2609.04802 \
  --repo .scratch/stmem \
  --recipe examples/cases/smb-lte-blocked/recipe.json \
  --out examples/cases/smb-lte-blocked/result \
  --domain off
```

The result is expected to be `BLOCKED` for as long as the annotations remain
unreleased. A fresh run cannot turn this into `REPRODUCED` without new assets
from the authors — that is the correct, honest outcome.

## Risks and limits

- This checks availability, not the paper's arithmetic. There is no public
  scoring program to run even if the raw annotations appeared later.
- The paper also reports Ego4D NLQ / VQ2D numbers; those are established tasks
  and are out of scope here. This case is only about the SMB claim in Table 3.
- An independent third-party audit reached the same `INCONCLUSIVE` conclusion
  for the same commit (Hugging Face dataset `Varshith19/smb-lte-reproducibility-audit`,
  audited 2026-11-30), citing the same release statements.

## Licence

The release's `CITATION.cff` and benchmark pages are public; the EgoLife source
recordings are not redistributed and carry upstream non-commercial terms. No
unreleased asset is bundled here.
