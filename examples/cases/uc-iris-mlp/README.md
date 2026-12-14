# Case: UCI Iris, MLP on real data (L3 retrain)

A real MLP training on the public UCI Iris data compared with the paper's
reported mean accuracy for models trained on real-world data.

| | |
|---|---|
| Paper | *A novel algorithm can generate data to train machine learning models in conditions of extreme scarcity of real world data*, Niel, [arXiv:2305.00987](https://arxiv.org/abs/2305.00987) |
| Claim | In the abundance condition, neural networks trained on real-world Iris data reach **0.956 mean accuracy** (70% train/test, 30% validation; Section 3.3.1 / Table 1A) |
| Data | UCI Iris, 150 rows × 4 features, 3 classes; sklearn-bundled copy written to `iris.csv`, SHA-256 `912c40456974d28a19c2cf86ef88d381b9109bef73e6fa63e5a8e2f45707f8dc` |
| Level | L3 — real MLP training with the paper's 70/30 split |
| Status | **REPRODUCED** — 0.9556 vs paper 0.956, delta −0.04 points, MATCH |

## Result — real numbers from a real run

```
paper     0.956   (arXiv:2305.00987 Section 3.3.1 / Table 1A: 0.956 mean accuracy)
measured  0.9556  (43 / 45 validation rows correct over the 30% hold-out)
delta     -0.04 points (tolerance_abs 1.0)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: iris.csv rows=150 features=4 train=105 val=45 seed=42
accuracy: 0.9556
```

## How to reproduce

```bash
python examples/cases/uc-iris-mlp/prepare.py --dest .scratch/bulk-c/uc-iris-mlp
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/2305.00987 \
  --repo .scratch/bulk-c/uc-iris-mlp \
  --recipe examples/cases/uc-iris-mlp/recipe.json \
  --out examples/cases/uc-iris-mlp/result \
  --domain scientific_ml
```

The harness `eval_iris_mlp.py` is injected from the case directory via
`harness_dir`. Training is ~2 seconds of CPU.

## Risks and limits

- Table 1A of the paper is an image; the exact value 0.956 is stated in the
  Section 3.3.1 prose tied to that table. The recipe target records that
  provenance rather than inventing a table coordinate.
- The paper's network is a TensorFlow fully-connected MLP whose seed and exact
  hidden-layer size are not fixed in the text; this case uses an equivalent
  scikit-learn MLPClassifier (one 10-unit hidden layer, seed 42). The
  paper-independent 0.956 is a mean over random splits, whereas this case
  reports a single seeded split.
- Only the "real-world data, abundance" condition is compared (0.956), not the
  synthetic-data conditions or the scarcity study (Table 2A).
- The UCI Iris data is public; no dataset binary is committed, only the
  checksummed CSV written by `prepare.py`.
