# DLinear on ETTh1 — 真实时间序列复现案例

本案例在 paperrepro 中**真实训练并评测**了 DLinear，所有数值均来自实际运行日志，目标值来自论文表格，未做任何手工改数。

| | |
|---|---|
| 论文 | Zeng et al., *Are Transformers Effective for Time Series Forecasting?*, AAAI 2023, [arXiv:2205.13504v3](https://arxiv.org/abs/2205.13504) |
| 目标 | Table 2，DLinear\* 行，ETTh1，T=96：**MSE 0.375 / MAE 0.399**（越低越好） |
| 代码 | [cure-lab/LTSF-Linear](https://github.com/cure-lab/LTSF-Linear)，commit `0c113668a3b88c4c4ee586b8c5ec3e539c4de5a6` |
| 数据集 | ETTh1.csv（2,589,657 B，列 `date,HUFL,HULL,MUFL,MULL,LUFL,LULL,OT`），放入 `dataset/ETTh1.csv` |
| 协议 | 论文附录 B.2：LTSF-Linear 的 look-back **L=336**，因此 `--seq_len 336 --pred_len 96`（不是仓库默认的 96→96） |
| 结论 | **REPRODUCED / MATCH**（tolerance 2.0 点 ≈ 0.02 MSE） |

## 实测结果

```
论文     0.375  (arXiv:2205.13504v3, Table 2, DLinear*, ETTh1 T=96)
实测 MSE 0.3841443657875061
实测 MAE 0.4047130048274994
delta    +0.914 点（compare.py 将 0.375 放大为 37.5 点；实测为 38.414 点）
status   MATCH
```

手工验证与 paperrepro 正式执行得到**完全相同**的 MSE（0.3841443657875061），说明该环境下这次训练是可复现的。训练在第 7 轮触发 early stopping（patience=3）。

原始证据行（`result/attempt-1/artifacts/99-eval.log:69`）：

```
mse:0.3841443657875061, mae:0.4047130048274994
```

完整状态：`result/results.json` 中 `status=REPRODUCED`、`run.status=ok`、`metrics.mse=0.3841443657875061`、`outcomes[0].status=MATCH`、`outcomes[0].delta=0.914`。

## 复现命令

从全新 clone 开始，先检出固定 commit，再用带 SHA-256 校验的脚本下载数据（仅标准库、支持断点续传）：

```bash
git clone --depth 1 https://github.com/cure-lab/LTSF-Linear.git .scratch/realcases/ltsf
git -C .scratch/realcases/ltsf checkout 0c113668a3b88c4c4ee586b8c5ec3e539c4de5a6
python examples/cases/dlinear-etth1/prepare.py --dest .scratch/realcases/ltsf
```

准备一个装好 torch / numpy / pandas / matplotlib 的隔离解释器（本次记录用 Python 3.14 + torch 2.15.0+cpu），然后从仓库根目录执行：

```bash
cd e:/Projects/new-project
PYTHONPATH=src python -m paperrepro run \
  https://ar5iv.labs.arxiv.org/html/2205.13504 \
  --repo ".scratch/realcases/ltsf" \
  --recipe "examples/cases/dlinear-etth1/recipe.json" \
  --out "examples/cases/dlinear-etth1/result" \
  --domain time_series
```

实际评测命令（由 recipe 展开）：

```bash
.paperrepro-venv/Scripts/python.exe -u run_longExp.py \
  --is_training 1 --root_path ./dataset/ --data_path ETTh1.csv \
  --model_id ETTh1_336_96 --model DLinear --data ETTh1 --features M \
  --seq_len 336 --pred_len 96 --enc_in 7 --des Exp --itr 1 \
  --batch_size 32 --learning_rate 0.005 --num_workers 0
```

固定 seed=2021（`run_longExp.py` 内置），train/val/test 由仓库按时间顺序切分（8209/2785/2785）。

## 产物

| 文件 | 说明 |
|---|---|
| `recipe.json` | 可执行配方；`metric=mse`，显式 `metric_regex`（度量词表不含 mse），`tolerance_abs=2.0` 点 |
| `result/results.json` | paperrepro 合规输出：status、outcomes、真实 metrics、命令与日志路径 |
| `result/run_report.md` | 自动生成的对比报告与风险审计 |
| `result/attempt-1/run.json` | 单次执行的原始 run 记录 |
| `result/attempt-1/artifacts/99-eval.log` | 训练与测试原始日志，含产生数值的那一行 |
| `result/paper/paper.html` | 抓取的论文正文 |
| `result/cli_run.log` | CLI 标准输出，记录真实执行情况 |

## 环境、适配与已知风险

- 依赖预置在临时 checkout 的 `.paperrepro-venv`：Python 3.14.8、torch 2.15.0+cpu、numpy 2.5.5、pandas 3.1.2、matplotlib 3.11.2、scipy 1.18.1、scikit-learn 1.10.0。recipe 的 `install`/`data` 因此为空，避免在当前沙箱中重复安装。
- 对发布代码只做了一处兼容性修改：`.scratch/realcases/ltsf/utils/tools.py` 中 `np.Inf` → `np.inf`（NumPy 2 移除别名），未改动模型、损失、优化或评测逻辑。
- 当前沙箱禁止该 venv 的 Python 删除文件，导致 `tempfile.gettempdir()` 不可用；recipe 通过 `env` 设置 `TORCHINDUCTOR_CACHE_DIR`、`TRITON_CACHE_DIR`、`MPLCONFIGDIR` 到工作区内目录绕过该限制。
- 运行当时 CLI 的 `--domain time_series` 会因 `ExperimentProfile` 无法 JSON 序列化而在写 `results.json` 时崩溃，且 `generic` 会被前置校验拒绝，因此该次记录使用 `--domain off` 保证可复现。**这两个 src 缺陷已在 0.13.0 修复**：`ExperimentProfile` 现可序列化、`generic`/别名可被解析，新运行可直接用 `--domain time_series`。domain 开关不影响从真实日志解析的指标与比较结果。
- DLinear 是训练型案例：seed 固定但 CPU 浮点非完全确定，换机器或依赖版本后 MSE 可能落在约 0.35–0.39；容差按点定义为 2.0（约 0.02 MSE），不应据此声称严格逐位一致。
- 静态审计提示该仓库无依赖清单、无许可证文件、超参散落在源码中；上游项目 LICENSE 为 Apache-2.0，本 scratch checkout 仅含运行所需源码与数据。

## 许可证

上游 [cure-lab/LTSF-Linear](https://github.com/cure-lab/LTSF-Linear) 与论文代码采用 **Apache-2.0**；ETTh1 数据集来自该仓库的 `dataset/` 目录。
