# PaperRepro

[![CI](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

PaperRepro 解决一个很具体的问题：论文说"我的方法准确率 91.3%"，代码就放在 GitHub 上，那到底能不能真跑出这个数？

你给它论文地址和代码地址，它自己去读论文、看代码、装环境、跑实验，把跑出来的数字和论文里的数字摆在一起比，最后给你一份报告：复现了没有、差多少、这篇论文值不值得当基线。报告里每个数字都能点回去看是哪条命令、哪行日志打出来的——没法倒着查回去的报告，跟宣传稿没区别。

```bash
paperrepro run https://arxiv.org/abs/2010.01412 \
  --repo https://github.com/google-research/sam
```

当前版本 **0.15.0**，344 个测试通过，CI 全绿。

---

## 装起来

```bash
git clone https://github.com/liaooss/paperrepro-agent
cd paperrepro-agent
pip install -e .
```

运行时只用 Python 标准库，不装第三方包。要 Python 3.10 以上。

## 最常用的一条命令

```bash
paperrepro run <论文地址或文件> --repo <代码地址或本地目录>
```

就这两个参数，别的都不用给。它会自己规划怎么跑、真正执行、比对结果、写报告。

跑完长这样：

```
status    REPRODUCED  all 1 compared claim(s) match within tolerance
run       ok
metrics   accuracy=0.9106
claims    MATCH:1
viability 4.3/5  use as a baseline
time      0.6 min   disk 1.7 GB
advice    use as a baseline
```

结果默认写在 `runs/<名字>/`，里面有几个文件：

| 文件 | 是什么 |
|---|---|
| `run_report.md` | 人看的完整报告：状态、比对、审计、命令日志、建议 |
| `results.json` | 同样内容的结构化版本，方便程序读 |
| `evaluation.md` | 六维评价：这篇论文值不值得参考 |
| `plan.md` | 这次到底打算跑什么命令 |
| `artifacts/*.log` | 每条命令的原始输出，带退出码和耗时 |

### 几个你会用到的开关

```bash
# 先看它打算怎么跑，不真的执行。不熟的仓库建议先来这一下
paperrepro run paper.tex --repo ./code --plan-only

# 不用 LLM，只用仓库里的 README/入口点推断命令（没有 API key 时也是这个）
paperrepro run paper.pdf --repo ./code --auto

# 想自己审核命令再跑：写一个 recipe.json，加上 --manual
paperrepro run paper.tex --repo ./code --recipe recipe.json --manual

# 指定领域和隔离方式
paperrepro run paper.pdf --repo ./code --domain cv --backend docker

# 用状态机跑：能重试、记录每一步、遇到缺资源就停下
paperrepro run paper.pdf --repo ./code --orchestrated --task-store .paperrepro-tasks

# 只把结果打到终端，不写文件
paperrepro run paper.pdf --repo ./code --json
```

`--backend` 可选 `local`（venv）、`conda`、`docker`。加 `--limit-minutes N` 可以卡死执行时间，`--gpu` 把显卡传给 Docker 容器。

### 不想让它自己决定？

默认行为就是自动跑。要恢复"人工审过才执行"的老办法，两种方式：

```bash
paperrepro run paper.tex --repo ./code --recipe recipe.json --manual
export PAPERREPRO_AUTONOMY=0    # 全局关掉自动规划
```

自动规划是怎么保证不乱来的：LLM 提的命令和指标必须对得上仓库里真实存在的文件；对不上或者带 shell 元字符（`;` `|` 反引号这些）就丢掉，退回确定性规划器。计划从哪来、依据是什么、有没有告警，全都写进 `results.json` 的 `plan_provenance` 字段。

## 只想先看值不值得动手

不跑代码，几秒钟出结果：

```bash
paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke
```

它读论文和仓库，抽出结论台账，跑 17 条风险规则，给每条结论标证据等级（E1/E2/E3/X），最后给 R0–R3 的判定。结果写在 `reproduction-assessment/`：

- `report.md` — 人看的分析
- `scorecard.json` — 结构化评分
- `reproduction_plan.md` — 如果要复现，建议怎么做

放进 CI 也很简单，判定低于 R1 就返回 2：

```bash
paperrepro assess paper.md --repo ./code --smoke --fail-on R1
```

## 后台跑、批量跑

```bash
# 提交一个后台任务，recipe 可省略（省略就自动规划）
paperrepro queue --root runs/.queue submit paper.pdf --repo ./code
paperrepro queue --root runs/.queue list
paperrepro queue --root runs/.queue status JOB_ID --logs
paperrepro queue --root runs/.queue cancel JOB_ID

# 一次跑好几组论文+代码
paperrepro batch examples/batch.json --orchestrated

# 看编排任务
paperrepro tasks
paperrepro task TASK_ID --events
paperrepro adapters
```

提交完立即返回 job id，后台 worker 用固定的 argv 启动复现，日志一行行落盘，随时能查能取消。

## 三种用法，一套引擎

命令行、MCP、网页都连着同一个队列和同一堆产物。

```bash
# MCP：给 AI 客户端用，走标准输入输出上的 JSON-RPC 2.0
paperrepro mcp

# 网页：打开 http://127.0.0.1:8765
paperrepro web --runs runs/
```

MCP 默认只给只读工具：`assess_paper`、`list_runs`、`get_run`、`get_report`、`get_evaluation`、`get_plan`、`list_tasks`、`get_task`、`get_task_events`、`list_adapters`、`get_run_status`、`get_run_logs`、`list_queue`。

要让它能提交任务，启动时加环境变量，会多出 `start_run` 和 `cancel_run`：

```bash
PAPERREPRO_MCP_ALLOW_EXECUTE=1 paperrepro mcp
```

`start_run` 不再要 `confirm=true`，recipe 也可以不给（不给就自动规划），但论文和代码地址必须有。它不收任意命令字符串，也不走 shell。网页那边的 `/api/queue` 一样可以省略 recipe 提交，只绑在 `127.0.0.1`，不对外。

## 复现状态怎么读

| 状态 | 意思 |
|---|---|
| **REPRODUCED** | 参与比对的结论全在容差内吻合 |
| **PARTIALLY_REPRODUCED** | 有的吻合有的不吻合 |
| **NOT_REPRODUCED** | 一条都没吻合 |
| **BLOCKED** | 缺只有作者能给的东西：权重、要申请的数据 |
| **INSUFFICIENT_EVIDENCE** | 这次没跑出能比的数字 |

状态和"能不能当基线"是两件事。基线评分看五个方面：能不能跑、数字对不对、成本高不高、协议可比不可比、东西开放不开放。"我们没跑起来"不等于"论文数字是假的"。

## 论文和代码对不对得上

报告会把论文写的参数和代码里配的参数一项项对着列，两边都给出处：

| 参数 | 论文写的 | 代码里的 | 结果 |
|---|---|---|---|
| batch_size | 64 | 32 | MISMATCH |
| learning_rate | 1e-3 | 0.001 | MATCH |

目前查十类：学习率、batch size、epoch 数、weight decay、dropout、优化器、输入尺寸、F1 平均方式（macro/micro）、数据划分、逐通道归一化均值。

出现 MISMATCH 不等于论文有问题。可能是 README 没更新，可能是同一仓库里另一个实验，也可能确实有出入——报告只负责把问题摆出来。

失败也分类：`ENV_CONFLICT`、`MISSING_WEIGHTS`、`DATA_UNAVAILABLE`、`OOM`、`NETWORK`、`TIMEOUT`、`NO_METRIC_PARSED`、`COMMAND_FAILED`、`BACKEND_UNAVAILABLE`。每种对应不同的处理办法，报告会引用证明它的那行日志。

## 二十个真跑过的案例

这些不是演示用的玩具。每个都有论文里的出处、真实执行日志和完整报告。

**DistilBERT / SST-2**（NLP）：论文 91.3（Table 2），实测 **91.06**，差 −0.24 点，**REPRODUCED**，基线评分 4.3/5。同一份 recipe 在 venv 和 Docker 里各跑一次，三位小数完全一样；三个种子的标准差是 0.0000，说明那 0.24 点不是采样抖动。

**MIMIC-III benchmarks**：一个诚实的失败。静态判定 R1（数据要在 PhysioNet 申请），执行判定 INSUFFICIENT_EVIDENCE（`tensorflow==1.15.0` 现在没有 wheel）。工具没盲目推荐它。去掉版本钉后能装了，但代码是 Keras 2.1.2 时代的，import 还是挂，报告如实写"没帮上忙"，补丁留着，checkout 还原。

另外四个覆盖 CV、时间序列、图学习和科学 ML：

| 案例 | 论文目标 | 实测 | 状态 |
|---|---|---|---|
| Fashion-MNIST MLP | accuracy 0.871（arXiv:1708.07747 Table 3） | **0.8793**（+0.83 点） | REPRODUCED |
| DLinear / ETTh1 | MSE 0.375（arXiv:2205.13504 Table 2） | **0.3841**（+0.91 点） | REPRODUCED |
| GCN / Cora | accuracy 81.5%（arXiv:1609.02907 Table 2） | **82.9**（+1.4 点） | REPRODUCED |
| 钙钛矿 τ | accuracy 92%（arXiv:1801.07700 图 2B 图注） | **0.9167**（−0.33 点） | REPRODUCED |

这里面的门道都写在各案例 README 里：Fashion-MNIST 的论文值是五次 shuffle 平均、这里只用单种子；DLinear 必须用 look-back 336；pygcn 作者自己说是 proof-of-concept，CPU 上多个种子在 81–84% 之间跳；钙钛矿核对的是作者算好的列，目标值来自图注不是编号表格。

**Superconductor Tc**：UCI 超导数据重新训了个梯度提升模型，R² **0.9224** vs 论文 0.92（arXiv:1803.10260），**REPRODUCED**。论文用的是 R 的 xgboost 而且数字写在正文里，所以这是等价模型，不是逐行复刻。

**SMB LTE benchmarks**：第一条真实的 **BLOCKED**。论文（arXiv:2609.04802 Table 3）说 45.3% SMB LTE STR，但官方明说 600 条金标和评测代码没发布；真去抓就是 HTTP 404，归为 `DATA_UNAVAILABLE` → `BLOCKED`。不编数字，除非作者放出来，这事没别的解法。

再有十二个是表格/科学 ML 的重训，全部 **REPRODUCED** 且 MATCH，人工给的参考标签是 `CAUTIOUS`：

| 案例 | 论文目标 | 实测 |
|---|---|---|
| WDBC SVM | 0.98（arXiv:1807.01334 Table 2） | **0.9825**（+0.25） |
| Pima DNN | 0.8021（arXiv:1707.08386 Table 3） | **0.8052**（+0.31） |
| UCI Wine OvR | 0.9815（arXiv:2510.14449 Table 2） | **0.9815**（0.0） |
| Wine Quality MID | MAE 0.46216（arXiv:1810.08914 Table 7） | **0.46758**（+0.542） |
| Concrete RF | R² 0.903（arXiv:2611.01447 Table 2） | **0.9031**（+0.01） |
| Concrete SVR | R² 0.643（arXiv:2611.01447 Table 2） | **0.6429**（−0.01） |
| Energy cooling RF | R² 0.969（arXiv:2611.01447 Table 2） | **0.9687**（−0.03） |
| Energy heating GP | R² 0.998（arXiv:2611.01447 Table 2） | **0.9982**（+0.02） |
| Adult income GB | 0.8816（arXiv:1810.10076 Table 2） | **0.8746**（−0.70） |
| Iris MLP | 0.956（arXiv:2305.00987 Table 1A） | **0.9556**（−0.04） |
| WDBC MLP | 0.9472（arXiv:2305.00987 Table 1B） | **0.9649**（+1.77） |
| Wine from-scratch GD | 0.9259（arXiv:2510.14449） | **0.9259**（0.0） |

论文数字都来自真实表格或正文，实测数字都来自真实日志。每个案例的细节看它自己的 README：

[distilbert-sst2](examples/cases/distilbert-sst2/README.md) · [mimic3-benchmarks](examples/cases/mimic3-benchmarks/README.md) · [fashion-mnist-mlp](examples/cases/fashion-mnist-mlp/README.md) · [dlinear-etth1](examples/cases/dlinear-etth1/README.md) · [gcn-cora](examples/cases/gcn-cora/README.md) · [perovskite-tau](examples/cases/perovskite-tau/README.md) · [superconductor-tc](examples/cases/superconductor-tc/README.md) · [smb-lte-blocked](examples/cases/smb-lte-blocked/README.md) · [ua-breast-cancer](examples/cases/ua-breast-cancer/README.md) · [ua-pima-diabetes](examples/cases/ua-pima-diabetes/README.md) · [ua-uci-wine](examples/cases/ua-uci-wine/README.md) · [ua-wine-quality](examples/cases/ua-wine-quality/README.md) · [ub-concrete-rf](examples/cases/ub-concrete-rf/README.md) · [ub-concrete-svr](examples/cases/ub-concrete-svr/README.md) · [ub-energy-cooling-rf](examples/cases/ub-energy-cooling-rf/README.md) · [ub-energy-heating-gp](examples/cases/ub-energy-heating-gp/README.md) · [uc-adult-income](examples/cases/uc-adult-income/README.md) · [uc-iris-mlp](examples/cases/uc-iris-mlp/README.md) · [uc-wdbc-mlp](examples/cases/uc-wdbc-mlp/README.md) · [uc-wine-gd](examples/cases/uc-wine-gd/README.md)

## 一致性基准

拿这 20 个案例做了一次对账：每个 `results.json` 里的机器判定和人工标签逐条比。结果 **20/20 判定一致、推荐一致性 20/20**，其中 18 个 REPRODUCED、1 个真 BLOCKED、1 个 INSUFFICIENT_EVIDENCE。

基准只读已经提交的产物，不重跑实验；人工标签是独立读证据日志标的，不是从机器判定抄的。要重新生成报告：

```bash
python -m paperrepro benchmark --manifest docs/benchmark/manifest.json --out docs/benchmark
```

报告在 [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md)。说句实话：样本只有 20 个，标签也是同一批人看的，这个一致率不能当成"工具普遍正确"的证明。

## 环境变量

| 变量 | 干什么 |
|---|---|
| `PAPERREPRO_API_KEY`、`PAPERREPRO_MODEL` | 配了才用 LLM 规划；不配就走确定性规划器 |
| `PAPERREPRO_BASE_URL` | OpenAI 兼容接口地址，比如 `https://api.deepseek.com/v1` |
| `PAPERREPRO_CACHE_DIR` | LLM 结果缓存目录 |
| `PAPERREPRO_AUTONOMY=0` | 关掉自动规划，恢复人工审核 |
| `PAPERREPRO_AUTONOMY_LLM_REQUIRED=1` | 必须有 LLM，否则直接报错不降级 |
| `PAPERREPRO_AUTONOMY_MAX_REPAIRS=N` | 自适应修复次数上限，默认 3 |
| `PAPERREPRO_MCP_ALLOW_EXECUTE=1` | MCP 开放执行类工具 |
| `PAPERREPRO_QUEUE_DIR` | 队列根目录，CLI/MCP/Web 共用 |

LLM 是可选的。配了之后它会根据论文结论和仓库证据提计划；没配就用仓库的 README、入口点和依赖清单推断。LLM 只在静态评估里还会顺手润色摘要、给缺数据集的结论提个建议——而且建议必须引用它看过的证据，对不上就丢掉。事实永远来自确定性流水线。

自动修复只动环境和超时：装依赖、去掉失效的版本钉、建缺失目录、改个确认过的 API 名、延长超时。模型、损失函数、训练参数一概不改——改了就不是论文的方法了。

## 它做不到的事

说清楚比吹厉害重要：

- **一台机器、一个种子。** 吻合是证据，不是证明。
- **协议一致性得人看。** 数据怎么划的、怎么预处理的，工具不会自动确认，"可比性"这一项会明写警告。
- **不判断创新性。** 复现回答不了"这方法有没有意思"，硬要回答反而会失去可信度。
- **缺资源就是缺资源。** 权重没放、数据要申请，结果就是 BLOCKED，会停在那，不会想办法绕过去，也不编数字。
- **确实没有可执行入口的大仓库**，它会报错让你写 recipe，而不是随便找个脚本跑。

## 文档

详细文档目前是英文，需要中文版可以告诉我，我逐篇翻译。

| 文件 | 内容 |
|---|---|
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | 目标、约束、各阶段的验收标准 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 分层、模块地图、数据流 |
| [docs/RUBRIC.md](docs/RUBRIC.md) | 证据等级与判定标准的正式定义 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 那些改起来很贵的技术决策 |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | 改了什么、坏了什么 |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | 测了什么、没测什么 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 阶段划分与当前进度 |
| [docs/REPRODUCTION_REPORT.md](docs/REPRODUCTION_REPORT.md) | 第一个真实执行的案例 |
| [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md) | 二十案例判定一致性基准 |

## 许可

MIT，见 [LICENSE](LICENSE)。
