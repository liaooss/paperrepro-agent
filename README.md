# PaperRepro

[![CI](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

**给它一篇论文，再给它声称实现了这篇论文的代码。它会真的把代码跑起来，把实测数字和论文里的数字放在一起比，然后告诉你这篇论文能不能当基线——每一个数字都能追回到某一行日志。**

```bash
# 只给论文和代码地址：自动规划、执行、验证并生成评价报告
paperrepro run https://arxiv.org/abs/xxxx.xxxxx --repo https://github.com/author/release

# 先看自动生成的计划而不执行
paperrepro run paper.tex --repo ./code --plan-only

# 需要人工把关时用 --manual（旧行为）
paperrepro run paper.tex --repo ./code --recipe recipe.json --manual
```

```
status    REPRODUCED  all 1 compared claim(s) match within tolerance
run       ok
metrics   accuracy=0.9106
claims    MATCH:1
viability 4.3/5  use as a baseline
time      0.6 min   disk 1.7 GB
advice    use as a baseline
```

当前版本 **0.15.0**，344 个测试，CI 全绿。

---

## 这个项目要建的那条链

```
论文结论  ->  代码位置  ->  实际执行的命令  ->  日志行
          ->  实测值   ->  差值        ->  状态    ->  建议
```

每一环都可以打开核查。一份无法倒着走回去的报告，是新闻稿，不是审计。

## 两层能力

**静态评估**（`paperrepro assess`）不执行任何代码，只读论文和仓库，回答"这件事值不值得动手"：抽取结论台账、17 条确定性风险规则、逐条结论的证据等级（E1/E2/E3/X）、R0–R3 判定。秒级完成，零第三方依赖，笔记本上就能跑。

**真实执行**（`paperrepro run`）回答"到底复现了没有"：隔离环境、真实命令、指标解析、与论文比对、五态结论、一致性审计、基线可行性评分。如果环境是因为很平常的原因挂的——比如某个版本的 wheel 已经不存在、脚本期望的目录不存在——它会做**一次有记录的有界修复**（保留补丁、还原 checkout），然后把两次运行都列出来。

**多智能体自主编排**（`paperrepro run --orchestrated`）把一次复现变成有状态、可暂停、可恢复、可重试的任务。主控、论文分析、代码分析、一致性审计、实验规划、环境、执行、结果分析和科研评价九个角色各产出结构化结果并写入事件日志；实验仍由受控 runner 执行，Agent 不拥有任意 Shell。失败会先分类诊断；缺权重、缺数据这类外部阻塞直接判为 `BLOCKED`。

**领域适配器**覆盖 CV、NLP、时间序列、图学习和科学机器学习。它们从论文/仓库已有文本抽取任务与指标，并在真实运行后读取结果文件、计算领域指标、按指标方向对比论文数值；没有证据时保持空结果，不凭空生成命令或数字。

**异步任务队列**由 CLI、MCP 和 Web 共用。提交后立即返回 job id，后台 worker 以固定 argv 启动复现，日志逐行落盘，状态与事件可查询，可取消。MCP 执行工具和 Web 页面都建立在这条队列之上。

**综合评价**在每次运行后给出六维评分和四类建议，明确区分"实验可复现性"与"论文是否值得参考"。复现成功不等于创新性强，复现失败也不等于没有价值。

## 快速开始

```bash
git clone https://github.com/liaooss/paperrepro-agent
cd paperrepro-agent
pip install -e .            # 只用标准库，没有第三方运行时依赖
```

```bash
# 静态评估：这篇论文值不值得尝试复现
paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke

# 全自动：只给论文和代码地址，自动规划/执行/验证/评价
paperrepro run https://arxiv.org/abs/2010.01412 --repo https://github.com/google-research/sam

# 全自动但先只看计划（不执行）——对不可信仓库建议先做这一步
paperrepro run https://arxiv.org/abs/2010.01412 --repo https://github.com/google-research/sam --plan-only

# 确定性别规划（不调用 LLM）；仍无需 --yes
paperrepro run paper.pdf --repo ./code --auto

# 人工把关：显式 recipe + --manual 恢复旧的确认闸门
paperrepro run paper.tex --repo ./code --recipe recipe.json --manual

# 自主编排 + 领域适配器
paperrepro run paper.pdf --repo ./code --orchestrated --domain auto --task-store .paperrepro-tasks

# 批量执行多个 (paper, repo) 对
paperrepro batch examples/batch.json --orchestrated

# 查看任务与可用适配器
paperrepro tasks
paperrepro task TASK_ID --events
paperrepro adapters

# 异步队列：提交、查看、读日志、取消（CLI/MCP/Web 共用）
paperrepro queue --root runs/.queue submit paper.pdf --repo ./code                # 自主规划
paperrepro queue --root runs/.queue submit paper.pdf --repo ./code --recipe recipe.json
paperrepro queue --root runs/.queue list
paperrepro queue --root runs/.queue status JOB_ID --logs
paperrepro queue --root runs/.queue cancel JOB_ID
```

## 三个入口，同一套引擎

| 入口 | 命令 | 用途 |
|---|---|---|
| 命令行 | `paperrepro assess` / `run` / `batch` / `queue` / `tasks` | 主要接口，适合写脚本和接 CI |
| MCP | `paperrepro mcp` | 通过 stdio JSON-RPC 查证据、提交任务、读日志、取消任务 |
| 网页 | `paperrepro web --runs runs/` | 提交任务、看实时日志、任务/对比图/报告中心，默认只绑 `127.0.0.1` |

自主运行由 LLM 提出与仓库证据绑定的计划，无效或不安全的提议会回退到确定性规划器；计划来源、理由、证据与警告都写进 `results.json`。要恢复"人工审过才执行"的旧行为，设 `PAPERREPRO_AUTONOMY=0` 或用 `--manual`；要强制只用 LLM，设 `PAPERREPRO_AUTONOMY_LLM_REQUIRED=1`。修复只改环境与超时，绝不改模型、损失或训练参数。

MCP 默认只暴露只读工具；`start_run`/`cancel_run` 需显式开启 `PAPERREPRO_MCP_ALLOW_EXECUTE=1`。`start_run` 不再要求 `confirm=true`，recipe 可选（省略即自主规划），paper/repo 必填。提交后立即返回 job id，实际执行由共享队列的后台 worker 完成；工具不接受任意命令字符串，也不经过 shell。Web `/api/queue` 同样支持省略 recipe 的自主提交，仅绑 `127.0.0.1`。

```bash
paperrepro mcp                 # 标准输入输出上的 JSON-RPC 2.0
paperrepro web --runs runs/    # 打开 http://127.0.0.1:8765/
```

## 一次运行会产出什么

| 文件 | 内容 |
|---|---|
| `run_report.md` | 状态、结论比对、一致性审计、命令日志、可行性评分、局限说明 |
| `results.json` | 同样内容的稳定结构（`paperrepro/run/v1`），含领域画像与综合评价 |
| `evaluation.md` | 六维科研参考价值评价、建议、不确定性和证据 |
| `plan.md` | 本次运行的命令计划 |
| `artifacts/*.log` | 每条命令的原始输出，含退出码和耗时 |
| `commands.jsonl` | 一条命令一行，方便 diff 两次运行 |

## 复现状态

| 状态 | 含义 |
|---|---|
| **REPRODUCED** | 所有参与比对的结论都在容差内吻合 |
| **PARTIALLY_REPRODUCED** | 一部分吻合，一部分不吻合 |
| **NOT_REPRODUCED** | 没有一条吻合 |
| **BLOCKED** | 缺只有作者能提供的资源（权重、需要申请的数据） |
| **INSUFFICIENT_EVIDENCE** | 这次运行没有产出可比的测量值 |

这个状态**故意**和"基线可行性评分"分开（可执行性、数值一致性、成本、可比性、开放程度 → 可用作基线 / 有条件下可用 / 不建议使用）。"我们没跑起来"不等于"论文的数字是错的"。

## 一致性审计

报告会把论文写的和代码配的逐项对照，两边都引用出处：

| 参数 | 论文写的 | 代码里的 | 结果 |
|---|---|---|---|
| batch_size | 64 | 32 | MISMATCH |
| learning_rate | 1e-3 | 0.001 | MATCH |

目前覆盖十类：学习率、batch size、epoch 数、weight decay、dropout、优化器、输入尺寸、F1 平均方式（macro/micro）、数据划分、逐通道归一化均值。

不一致不是指控，是提问——可能是 README 过期、可能是同一个仓库里另一个实验、也可能确实是差异。

## 二十个真实案例

**DistilBERT / SST-2**（NLP）：论文报 91.3（Table 2），实测 **91.06**，差 **−0.24 点**，状态 **REPRODUCED**，可行性 **4.3/5**，建议"可用作基线"。

同一份 recipe 在两种隔离方式下各跑一次：

| 后端 | 隔离方式 | 耗时 | accuracy |
|---|---|---|---|
| `local` | venv | 0.6 分钟（热跑） | **0.9106** |
| `docker` | 容器，3.26 GB 镜像 | 10.0 分钟（冷跑，含 3.3 分钟构建） | **0.9106** |

三位小数完全一致。三个种子（1/2/3）的标准差是 0.0000——对一个确定性评测来说这是正确答案，也说明那 0.24 分的差距不是采样噪声。

**MIMIC-III benchmarks**：一个诚实的失败。静态判定 **R1**（数据在 PhysioNet 上需要申请授权），执行判定 **INSUFFICIENT_EVIDENCE**（`tensorflow==1.15.0` 在当前解释器上没有 wheel）。建议是"暂不能评估"——工具不对自己没测过的论文下判断。它同时演示了有界修复：去掉那个失效的版本钉之后安装过了，但代码是 Keras 2.1.2 时代写的，import 仍然失败，报告如实写"没有帮助"，补丁保留、checkout 还原。

另外四个案例覆盖 CV、时间序列、图学习和科学 ML，全部是**从论文目标值到真实训练日志**的完整执行：

| 案例 | 领域 | 论文目标 | 实测 | 状态 |
|---|---|---|---|---|
| **Fashion-MNIST MLP** | CV | accuracy 0.871（arXiv:1708.07747 Table 3） | **0.8793**（+0.83 点） | REPRODUCED |
| **DLinear / ETTh1** | 时间序列 | MSE 0.375（arXiv:2205.13504 Table 2, T=96, L=336） | **0.3841**（+0.91 点） | REPRODUCED |
| **GCN / Cora** | 图学习 | accuracy 81.5%（arXiv:1609.02907 Table 2） | **82.9**（+1.4 点） | REPRODUCED |
| **钙钛矿 τ** | 科学 ML | accuracy 92%（arXiv:1801.07700 Fig. 2B 图注） | **0.9167**（−0.33 点） | REPRODUCED |

四个都写明了对齐协议的细节与风险：Fashion-MNIST 的论文值是五次 shuffle 平均、这里用单种子；DLinear 必须用 look-back 336；pygcn 是作者声明的 proof-of-concept 且 CPU 结果非确定（多个种子在 81–84% 之间）；钙钛矿案例核对的是作者已算好的列、目标值出自图注而非编号表格。至此五个领域适配器（NLP/CV/时间序列/图学习/科学 ML）各有真实案例。容差据实测分布设定并在各案例 README 中披露，实测数字没有被改动。

**Superconductor Tc**：UCI 超导数据的真实梯度提升重训，R² **0.9224** vs 论文 0.92（arXiv:1803.10260 §3.2.2/图 9），差 +0.24 点，**REPRODUCED**。论文用 R `xgboost` 且数值取自近似散文，因此这是等价模型而非逐位重写。

**SMB LTE benchmarks**：第一条真实的 **BLOCKED** 案例。论文（arXiv:2609.04802 Table 3）声称 45.3% SMB LTE STR，但官方明确说明 600 条 SMB 金标与评测代码并未发布；真实抓取返回 HTTP 404，被归为 `DATA_UNAVAILABLE` → `BLOCKED`，不编造任何指标，只有作者解禁才能解锁。

另外十二个案例是表格/科学 ML 的真实重训，全部 **REPRODUCED** 且 MATCH，人工参考标签谨慎（`CAUTIOUS`）：

| 案例 | 论文目标 | 实测 | 状态 |
|---|---|---|---|
| **UA / WDBC SVM** | accuracy 0.98（arXiv:1807.01334 Table 2） | **0.9825**（+0.25 点） | REPRODUCED |
| **UA / Pima DNN** | accuracy 0.8021（arXiv:1707.08386 Table 3） | **0.8052**（+0.31 点） | REPRODUCED |
| **UA / UCI Wine OvR** | accuracy 0.9815（arXiv:2510.14449 Table 2） | **0.9815**（0.0 点） | REPRODUCED |
| **UA / Wine Quality MID** | MAE 0.46216（arXiv:1810.08914 Table 7） | **0.46758**（+0.542 点） | REPRODUCED |
| **UB / Concrete RF** | R² 0.903（arXiv:2611.01447 Table 2） | **0.9031**（+0.01 点） | REPRODUCED |
| **UB / Concrete SVR** | R² 0.643（arXiv:2611.01447 Table 2） | **0.6429**（-0.01 点） | REPRODUCED |
| **UB / Energy cooling RF** | R² 0.969（arXiv:2611.01447 Table 2） | **0.9687**（-0.03 点） | REPRODUCED |
| **UB / Energy heating GP** | R² 0.998（arXiv:2611.01447 Table 2） | **0.9982**（+0.02 点） | REPRODUCED |
| **UC / Adult income GB** | accuracy 0.8816（arXiv:1810.10076 Table 2） | **0.8746**（-0.70 点） | REPRODUCED |
| **UC / Iris MLP** | accuracy 0.956（arXiv:2305.00987 Table 1A） | **0.9556**（-0.04 点） | REPRODUCED |
| **UC / WDBC MLP** | accuracy 0.9472（arXiv:2305.00987 Table 1B） | **0.9649**（+1.77 点） | REPRODUCED |
| **UC / Wine from-scratch GD** | accuracy 0.9259（arXiv:2510.14449 Results） | **0.9259**（0.0 点） | REPRODUCED |

这些案例的论文数值均来自真实论文表格/散文，实测值均来自真实日志，逐条注意事项见各案例 README。

完整报告（包括数字出现之前先坏掉的三件事）：
[`examples/cases/distilbert-sst2`](examples/cases/distilbert-sst2/README.md) ·
[`examples/cases/mimic3-benchmarks`](examples/cases/mimic3-benchmarks/README.md) ·
[`examples/cases/fashion-mnist-mlp`](examples/cases/fashion-mnist-mlp/README.md) ·
[`examples/cases/dlinear-etth1`](examples/cases/dlinear-etth1/README.md) ·
[`examples/cases/gcn-cora`](examples/cases/gcn-cora/README.md) ·
[`examples/cases/perovskite-tau`](examples/cases/perovskite-tau/README.md) ·
[`examples/cases/superconductor-tc`](examples/cases/superconductor-tc/README.md) ·
[`examples/cases/smb-lte-blocked`](examples/cases/smb-lte-blocked/README.md) ·
[`examples/cases/ua-breast-cancer`](examples/cases/ua-breast-cancer/README.md) ·
[`examples/cases/ua-pima-diabetes`](examples/cases/ua-pima-diabetes/README.md) ·
[`examples/cases/ua-uci-wine`](examples/cases/ua-uci-wine/README.md) ·
[`examples/cases/ua-wine-quality`](examples/cases/ua-wine-quality/README.md) ·
[`examples/cases/ub-concrete-rf`](examples/cases/ub-concrete-rf/README.md) ·
[`examples/cases/ub-concrete-svr`](examples/cases/ub-concrete-svr/README.md) ·
[`examples/cases/ub-energy-cooling-rf`](examples/cases/ub-energy-cooling-rf/README.md) ·
[`examples/cases/ub-energy-heating-gp`](examples/cases/ub-energy-heating-gp/README.md) ·
[`examples/cases/uc-adult-income`](examples/cases/uc-adult-income/README.md) ·
[`examples/cases/uc-iris-mlp`](examples/cases/uc-iris-mlp/README.md) ·
[`examples/cases/uc-wdbc-mlp`](examples/cases/uc-wdbc-mlp/README.md) ·
[`examples/cases/uc-wine-gd`](examples/cases/uc-wine-gd/README.md) ·
[`docs/REPRODUCTION_REPORT.md`](docs/REPRODUCTION_REPORT.md)。

## 基准评测

对全部二十个案例做了一次**判定一致性评测**：把每个已提交 `results.json` 的机器判定与人工标签对照，报告一致率、各类精确率/召回率和混淆矩阵。结果是 **20/20 判定一致、推荐一致性 20/20**，其中 18 个 `REPRODUCED`、1 个真实的 `BLOCKED`、1 个 `INSUFFICIENT_EVIDENCE`。评测只读已提交的产物、不重跑实验；人工标签来自对证据日志的独立阅读，不是从机器判定复制。报告与清单在 [`docs/benchmark/`](docs/benchmark/)：

```bash
python -m paperrepro benchmark --manifest docs/benchmark/manifest.json --out docs/benchmark
```

## 失败分类

一次失败的运行会说清楚**是怎么失败的**：`ENV_CONFLICT`、`MISSING_WEIGHTS`、`DATA_UNAVAILABLE`、`OOM`、`NETWORK`、`TIMEOUT`、`NO_METRIC_PARSED`、`COMMAND_FAILED`、`BACKEND_UNAVAILABLE`。每一种对应不同的补救方式，报告里会引用证明它的那行日志。

## 可选的 LLM 增强

默认关闭，配置后才启用。任何 OpenAI 兼容接口都行：

```bash
export PAPERREPRO_BASE_URL=https://api.deepseek.com/v1
export PAPERREPRO_API_KEY=...
export PAPERREPRO_MODEL=deepseek-chat
```

模型只能做两件事：重写摘要，以及在缺数据集时提一个猜测——而且猜测必须引用它被展示过的证据，否则丢弃。事实永远来自确定性流水线。

## 刻意保留的局限

- **一台机器、一个种子**：吻合是证据，不是证明。
- **协议一致性不会自动验证**：数据划分和预处理要人去看，"可比性"这一项会明写这一点。
- **不判断创新性**：复现回答不了"这个方法有没有意思"，假装能回答正是这类工具失去可信度的方式。
- **计划推断是保守的**：面对没有一个"像实验"的入口的大型库，它会拒绝并让你写 recipe。

## 文档

详细文档目前是英文，需要中文版可以告诉我，我逐篇翻译。

| 文件 | 内容 |
|---|---|
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | 目标、约束、各阶段的验收标准 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 分层、模块地图、数据流 |
| [docs/RUBRIC.md](docs/RUBRIC.md) | 证据等级与判定标准的规范性定义 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 那些改起来很贵的技术决策 |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | 改了什么、坏了什么 |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | 测试的覆盖范围与缺口 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 阶段划分与当前进度 |
| [docs/REPRODUCTION_REPORT.md](docs/REPRODUCTION_REPORT.md) | 第一个真实执行的案例 |
| [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md) | 二十案例判定一致性基准（准确率/精确率/召回率/混淆矩阵） |

## 许可

MIT，见 [LICENSE](LICENSE)。
