# Case: perovskite tolerance factor τ (scientific ML, L2 evidence check)

A real evidence check of the authors' shipped data for the tolerance factor
that predicts perovskite stability. It reproduces the paper's headline
classification accuracy by counting agreement between two columns that the
release itself provides — no training and no featurization.

| | |
|---|---|
| Paper | *New tolerance factor to predict the stability of perovskite oxides and halides*, Bartel et al., Science Advances 5(2):eaav0693 (2019), [arXiv:1801.07700](https://arxiv.org/abs/1801.07700) |
| Claim | Fig. 2B caption: τ < 4.18 classifies **92%** of the 576 ABX3 solids correctly (Fig. 2A: Goldschmidt's *t* gets 74%) |
| Release | [CJBartel/perovskite-stability](https://github.com/CJBartel/perovskite-stability), commit `965b8de5b379dde09a6cb1f223ae0f0b9d3ce54e` |
| Data | `TableS1.csv`, 36,379 B, 576 rows, shipped in the release; SHA-256 `bea471ddb1ed63dcb94cc9cbc58c73f3bc1a12918e96cf24818b3aea2cbe3656` |
| Level | L2 — the release's own precomputed prediction columns, counted against the labels |
| Licence | MIT (`LICENSE` in the release) |
| Status | **REPRODUCED** — measured 0.9167 vs paper 0.92, delta −0.33 points, MATCH |

## Result — real numbers from a real run

```
paper     0.92    (arXiv:1801.07700, Fig. 2B caption, 576 ABX3, tau < 4.18)
measured  0.9167  (528 / 576 agreements between exp_label and tau_pred)
delta     -0.33 points (tolerance_abs 1.0 point)
status    MATCH
run       ok       (one command, exit 0)
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: TableS1.csv | examples: 576
goldschmidt_t: 0.7378
accuracy: 0.9167
```

The secondary line gives *t* accuracy 0.7378, matching the paper's 74% in the
Fig. 2A caption; only the τ line is the declared claim.

## How to reproduce

From a fresh clone, prepare the fixed checkout and verify the data:

```bash
python examples/cases/perovskite-tau/prepare.py --dest .scratch/perovskite
```

Then run the audit:

```bash
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1801.07700 \
  --repo .scratch/perovskite \
  --recipe examples/cases/perovskite-tau/recipe.json \
  --out examples/cases/perovskite-tau/result \
  --domain scientific_ml
```

The harness `eval_tau.py` uses only the Python standard library (`csv`), so no
dependency installation is needed. It is injected via `harness_dir`.

## Risks and limits

- The paper states 92% in a **figure caption and abstract**, not in a numbered
  table cell. The closest tabular evidence is the supplement's Table S1 (all
  576 rows, columns `exp_label` vs `tau_pred`); the recipe target records this
  exact provenance rather than inventing a table coordinate.
- 92% is the in-sample accuracy on the 576-compound fit set. The abstract also
  reports ~91% on an independent set of 1,034 realised perovskites (Table S3);
  this case checks the former only. Do not conflate the two.
- Counting two precomputed columns verifies the paper's arithmetic and data
  release, **not** the SISSO descriptor derivation or the Platt calibration in
  `PredictPerovskites.py`. This is an L2 evidence check, not a full L3 retrain.
- The harness prints `goldschmidt_t` (not `*_accuracy`) on purpose: the metric
  regex must isolate the τ line, and an `accuracy`-like substring on the *t*
  line would otherwise be parsed first.

## Deliberate deviations

The run used `--domain scientific_ml` directly. At the time of earlier cases,
domain profiles were not JSON-serializable and `--domain off` was required;
that was fixed in 0.13.0, and this case confirms the domain adapter path works
end-to-end (`scientific_ml` now also recognises classification `accuracy`).
