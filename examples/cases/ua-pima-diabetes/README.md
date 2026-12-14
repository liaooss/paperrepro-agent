# Case: Pima Indians Diabetes, DNN baseline accuracy (tabular ML, L3 retrain)

A real scikit-learn MLP on the 768-row Pima Indians Diabetes data, compared with
a cited DNN baseline in a real arXiv paper's comparison table.

| | |
|---|---|
| Paper | *Reduction of Overfitting in Diabetes Prediction Using Deep Learning Neural Network*, Ashiquzzaman, Tushar, Islam & Kim, 7th iCatse International Conference on IT Convergence and Security (2017), [arXiv:1707.08386](https://arxiv.org/abs/1707.08386) |
| Claim | Table 3 "Results of Different Methods Compared", row **"Kayaer et al. Test Set"**, column **Accuracy** = **80.21%** (DNN) |
| Code | No author code release is used. The harness in this case directory is authored here; there is no upstream commit to pin. |
| Data | Pima Indians Diabetes CSV, 768 rows × 8 features + `Outcome` (268 positive / 500 negative), SHA-256 `698c203a14aa31941d2251175330c9199f3ccdb31597abbba2a3e35416257a72`, mirrored from `https://raw.githubusercontent.com/plotly/datasets/master/diabetes.csv` |
| Level | L3 — real training on the same public dataset with a 90/10 stratified split |
| Status | **REPRODUCED** — accuracy 0.8052 vs paper 0.8021, delta +0.31 points, MATCH |

## Result — real numbers from a real run

```
paper     accuracy 0.8021 (arXiv:1707.08386 Table 3, Kayaer et al. Test Set / Accuracy)
measured  accuracy 0.8052
delta     +0.31 points (tolerance_abs 2.0 points)
status    MATCH
run       ok
```

Verbatim from the run's own log (`result/attempt-1/artifacts/99-eval.log`):

```
dataset: pima.csv rows=768 features=8 train=691 test=77 seed=42
accuracy: 0.8052
```

## How to reproduce

From a fresh clone, prepare the data and an isolated interpreter with
scikit-learn / pandas (the recorded run used Python 3.14 + scikit-learn 1.10):

```bash
python examples/cases/ua-pima-diabetes/prepare.py --dest .scratch/bulk-a/ua-pima-diabetes
PYTHONPATH=src python -m paperrepro run \
  https://arxiv.org/abs/1707.08386 \
  --repo .scratch/bulk-a/ua-pima-diabetes \
  --recipe examples/cases/ua-pima-diabetes/recipe.json \
  --out examples/cases/ua-pima-diabetes/result \
  --domain off
```

The harness `eval_pima_diabetes.py` is shipped in the case directory and injected
via `harness_dir`. The MLP takes about 4 seconds of CPU.

## Risks and limits

- The target is a **cited prior DNN result** inside the paper's Table 3, not the
  paper's own dropout DNN (88.41%). That distinction is deliberate and recorded
  in `target.source`.
- The cited DNN's hidden widths, seed and split are not published. This harness
  uses a conventional `MLPClassifier(hidden_layer_sizes=(64, 32))` with a fixed
  90/10 stratified split (seed 42) and train-fitted standardisation. It is a
  statistical analogue, not a bit-for-bit reimplementation.
- The CSV is a public mirror of the UCI Pima data; SHA-256 and class counts are
  verified by `prepare.py`, but the mirror is not the UCI original download.
- One split, one seed, one environment: no variance claim is made.
- The dataset is public health data from UCI; only aggregate metrics are
  published here, and no dataset file is committed.

## Licence

The Pima data is referenced, not redistributed. Upstream terms apply to the
data; the harness in this case is part of this repository.
