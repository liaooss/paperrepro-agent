# PaperRepro

[![CI](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

PaperRepro 是一个科研复现工具。给定一篇论文及其代码仓库，它会自动完成环境准备、实验执行、结果比对和参考价值评价，并生成一份可追溯的报告。报告中的每个数字都能对应到具体的执行命令和日志行，而不是一个无法核查的结论。

```bash
paperrepro run https://arxiv.org/abs/2010.01412 \
  --repo https://github.com/google-research/sam
```

当前版本 **0.17.0**，394 个测试通过，CI 正常。

---

## 主要功能

- **端到端自动化**：给出论文和代码地址即可自动完成规划、环境配置、执行、比对与评价，无需预先编写 recipe 或手动确认；数据集可由用户通过 `--data` 提供，也可交给工具自动获取。支持通过 `--plan-only` 预览计划。
- **可追溯的证据链**：从论文结论、代码位置、执行命令、日志行到实测值和差值，每个环节都保留在报告中，可逐项核查。
- **论文与代码一致性审计**：将论文声明的参数与代码配置逐项对照，附带双方出处，覆盖 10 类常见参数。
- **多领域适配**：内置 CV、NLP、时间序列、图学习和科学机器学习适配器，从已有文本与结果文件中提取证据，不生成或编造数值。
- **综合评价**：独立给出六维科研参考价值评分和四类建议，将"实验是否可复现"与"论文是否值得参考"分开判断。
- **多种接入方式**：命令行、MCP Server 和 Web 界面共用一套引擎与后台任务队列。
- **有界自动修复**：针对依赖失效、目录缺失、API 变更、模块缺失和执行超时等环境问题进行有限次数的记录式修复；不修改模型、损失函数或训练参数。

## 两种工作方式

PaperRepro 有两个主命令，分别对应两种不同的问题。它们不是"用不用大模型"的区别，而是"要不要真的跑实验"的区别。

### 静态评估：`paperrepro assess`

回答"**这件事值不值得动手复现**"。只读论文和代码，不执行任何实验，几秒到几十秒完成。

它抽取论文的结论台账，跑 17 条风险规则，为每条结论标注证据等级（E1/E2/E3/X），最后给出 R0–R3 判定。适合在投入计算资源之前先筛一遍，也适合放进 CI 做门禁。

```bash
paperrepro assess paper.md --repo ./code --smoke --fail-on R1
```

产出在 `reproduction-assessment/`：`report.md`、`scorecard.json`、`reproduction_plan.md`。**没有实测数字**，因为没跑实验。

### 真实执行：`paperrepro run`

回答"**到底复现了没有**"。会真正准备环境、执行命令、解析指标、与论文比对，最后给出五态复现状态和评价报告。耗时从几分钟到几小时，取决于实验规模。

```bash
paperrepro run paper.md --repo ./code
```

产出在 `runs/<名称>/`，包含实测数字、原始日志、命令记录、审计结果和评价。

### 两者的关系

| | `assess`（静态评估） | `run`（真实执行） |
|---|---|---|
| 是否执行实验 | 否 | 是 |
| 核心问题 | 值不值得做 | 做没做成 |
| 主要产出 | 证据等级、R0–R3 判定、复现计划 | 实测值、差值、复现状态、评价报告 |
| 耗时 | 秒级 | 分钟到小时级 |
| 是否需要 API key | 不需要 | 不需要 |
| 典型用途 | 批量筛选、CI 门禁、动手前的判断 | 真正验证一篇论文 |

实际使用中通常是：**先 `assess` 筛选，再对值得做的用 `run` 验证**。也可以跳过第一步直接 `run`。

### 大模型（LLM）是什么角色

**LLM 不是第三种工作方式，也不是启动某个命令的前提。** 它是可选增强，叠加在上面两个命令之上：

- **不配置 API key**：两个命令都走确定性逻辑——`assess` 用规则打分，`run` 从 README、入口点和依赖清单推断命令。功能完整，不需要任何额外参数，离线可用。
- **配置了 API key**：`assess` 会用 LLM 润色摘要、给缺少数据集的结论提建议（建议必须引用它看过的证据，否则丢弃）；`run` 会用 LLM 提出执行计划（命令和指标必须对得上仓库里真实存在的证据，否则回退到确定性规划）。

也就是说，**用不用大模型不改命令，只改配置**。是否配置 API key 的唯一作用是决定这两个命令内部是否调用模型；事实判断、数值比对和复现状态始终由确定性流水线给出，LLM 不决定结论。

相关配置和开关见下方 [配置](#配置) 与 [控制执行计划](#控制执行计划)。

## 安装

需要 Python 3.10 及以上版本。运行时仅依赖标准库。

```bash
git clone https://github.com/liaooss/paperrepro-agent
cd paperrepro-agent
pip install -e .
```

## 快速开始

### 启动方式（二选一）

根据数据集是否已经下载好，选择下面其中一条命令执行：

**没下载数据集**（让工具自动获取公开数据集）：

```bash
paperrepro run 论文地址 --repo 代码地址 --data no --auto
```

**下载了数据集**（把已有的数据集目录交给工具）：

```bash
paperrepro run 论文地址 --repo 代码地址 --data 数据集地址 --auto
```

其中 `论文地址` 可以是 arXiv 链接或本地论文文件，`代码地址` 可以是 GitHub 仓库链接或本地目录，`数据集地址` 是你已下载数据集的根目录。

典型输出：

```
status    REPRODUCED  all 1 compared claim(s) match within tolerance
run       ok
metrics   accuracy=0.9106
claims    MATCH:1
viability 4.3/5  use as a baseline
time      0.6 min   disk 1.7 GB
advice    use as a baseline
```

结果默认写入 `runs/<名称>/`：

| 文件 | 说明 |
|---|---|
| `run_report.md` | 完整报告：状态、结论比对、审计结果、命令日志与建议 |
| `results.json` | 同一内容的结构化表示（`paperrepro/run/v1`），包含领域画像与综合评价 |
| `evaluation.md` | 六维评价、建议、不确定性与证据 |
| `plan.md` | 本次执行的命令计划及其来源 |
| `artifacts/*.log` | 每条命令的原始输出，含退出码和耗时 |
| `commands.jsonl` | 命令逐行记录，便于比较两次运行 |

## 使用方式

### 控制执行计划

```bash
# 预览计划而不执行
paperrepro run paper.tex --repo ./code --plan-only

# 强制确定性规划，不调用 LLM（未配置模型时默认如此）
paperrepro run paper.pdf --repo ./code --auto

# 使用人工审核的 recipe，恢复确认闸门
paperrepro run paper.tex --repo ./code --recipe recipe.json --manual

# 指定领域与隔离后端
paperrepro run paper.pdf --repo ./code --domain cv --backend docker

# 通过状态机执行，记录每一步并支持重试
paperrepro run paper.pdf --repo ./code --orchestrated --task-store .paperrepro-tasks
```

`--backend` 支持 `local`（venv）、`conda` 和 `docker`。`--limit-minutes N` 限制单次执行时长，`--gpu` 将 GPU 传递给 Docker 后端。

### 数据来源

启动命令见上方 [启动方式（二选一）](#启动方式二选一)：`--data no` 让工具按论文/代码中的证据下载公开数据集，`--data <目录>` 把你已有的数据集根目录交给工具。

`--data <目录>` 会在该目录及浅层子目录中匹配论文和代码提到的数据集。若只提供了一部分，缺失且有公开来源的数据集仍会下载，并在计划备注和报告的 Datasets 表中说明。已有 `MANIFEST` 且文件齐全的缓存会被复用，报告中标为 `public (cached)`；用户提供的数据标为 `user-provided`；需申请或登录的数据集标为 `non-public dataset`。

自动规划由 LLM 提出基于仓库证据的计划。若命令或指标无法在仓库中找到依据，或包含 shell 元字符，则该提议被丢弃并回退到确定性规划器。计划的来源、依据与警告记录在 `results.json` 的 `plan_provenance` 字段中。如需全局关闭自动规划，可设置 `PAPERREPRO_AUTONOMY=0`。

### 静态评估

`paperrepro assess` 的定位、产出和与 `run` 的区别见 [两种工作方式](#两种工作方式)。基本用法：

```bash
paperrepro assess examples/demo/paper.md --repo examples/demo/code --smoke
```

在 CI 中可按判定等级设置退出码（低于 R1 时退出 2）：

```bash
paperrepro assess paper.md --repo ./code --smoke --fail-on R1
```

### 后台任务与批量执行

```bash
# 提交后台任务；recipe 可省略，省略时自动规划
paperrepro queue --root runs/.queue submit paper.pdf --repo ./code
paperrepro queue --root runs/.queue list
paperrepro queue --root runs/.queue status JOB_ID --logs
paperrepro queue --root runs/.queue cancel JOB_ID

# 批量执行多组论文与代码
paperrepro batch examples/batch.json --orchestrated

# 查看编排任务与可用适配器
paperrepro tasks
paperrepro task TASK_ID --events
paperrepro adapters
```

提交后立即返回 job id，后台 worker 以固定参数启动复现，日志逐行落盘，状态可查询、任务可取消。

### 命令行、MCP 与 Web

三种入口共用同一套引擎和队列。

```bash
# MCP Server：基于 stdio 的 JSON-RPC 2.0
paperrepro mcp

# Web 界面：默认监听 127.0.0.1:8765
paperrepro web --runs runs/
```

MCP 默认提供只读工具：`assess_paper`、`list_runs`、`get_run`、`get_report`、`get_evaluation`、`get_plan`、`list_tasks`、`get_task`、`get_task_events`、`list_adapters`、`get_run_status`、`get_run_logs`、`list_queue`。设置 `PAPERREPRO_MCP_ALLOW_EXECUTE=1` 后额外开放 `start_run` 和 `cancel_run`。执行类工具不要求 `confirm=true`，recipe 可省略，但拒绝接收任意命令字符串。

Web 界面的 `/api/queue` 同样支持省略 recipe 的提交，仅绑定本地回环地址。

## 复现状态

| 状态 | 含义 |
|---|---|
| **REPRODUCED** | 所有参与比对的结论均在容差内吻合 |
| **PARTIALLY_REPRODUCED** | 部分结论吻合，部分不吻合 |
| **NOT_REPRODUCED** | 没有结论吻合 |
| **BLOCKED** | 缺少只有作者能够提供的资源，如未发布的权重或需申请的数据 |
| **INSUFFICIENT_EVIDENCE** | 本次运行未产生可比的测量值 |

复现状态与基线可行性评分相互独立。后者综合可执行性、数值一致性、成本、协议可比性和开放程度，给出"可用作基线 / 有条件可用 / 不建议使用"的判断。"未能运行"不等于"论文数值有误"。

## 一致性审计

报告将论文声明的参数与代码中的配置逐项列出，并附双方出处：

| 参数 | 论文 | 代码 | 结果 |
|---|---|---|---|
| batch_size | 64 | 32 | MISMATCH |
| learning_rate | 1e-3 | 0.001 | MATCH |

当前覆盖 10 类参数：学习率、batch size、epoch 数、weight decay、dropout、优化器、输入尺寸、F1 平均方式（macro/micro）、数据划分、逐通道归一化均值。不一致并不直接指向论文错误，也可能是文档过期或对应同一仓库中的另一组实验。

失败原因同样分类记录：`ENV_CONFLICT`、`MISSING_WEIGHTS`、`DATA_UNAVAILABLE`、`PERMISSION_DENIED`、`OOM`、`NETWORK`、`TIMEOUT`、`NO_METRIC_PARSED`、`COMMAND_FAILED`、`BACKEND_UNAVAILABLE`。每类对应不同的处理方式，报告会引用支持该判断的日志行。其中 `PERMISSION_DENIED`（本地文件/目录只读或被占用）与 `DATA_UNAVAILABLE`（数据确实缺失或被作者限制）分开：前者是可修复的环境问题，不会被误判为 `BLOCKED`。

## 案例

仓库包含 20 个经过完整执行的案例，每个案例都提供论文出处、原始日志与完整报告。以下选取其中四类结果。

**成功复现。** DistilBERT / SST-2（NLP）：论文 91.3（Table 2），实测 **91.06**，差 −0.24 点，状态 REPRODUCED，基线评分 4.3/5。同一 recipe 在 venv 和 Docker 下的结果在三位小数上一致；三个种子的标准差为 0.0000。

| 案例 | 领域 | 论文目标 | 实测 |
|---|---|---|---|
| Fashion-MNIST MLP | CV | accuracy 0.871（arXiv:1708.07747） | **0.8793** |
| DLinear / ETTh1 | 时间序列 | MSE 0.375（arXiv:2205.13504） | **0.3841** |
| GCN / Cora | 图学习 | accuracy 81.5%（arXiv:1609.02907） | **82.9** |
| 钙钛矿 τ | 科学 ML | accuracy 92%（arXiv:1801.07700） | **0.9167** |
| Superconductor Tc | 科学 ML | R² 0.92（arXiv:1803.10260） | **0.9224** |

以上案例均为 REPRODUCED。各案例 README 说明了对齐协议与潜在偏差，例如 Fashion-MNIST 的论文值为五次 shuffle 平均而此处使用单种子，DLinear 需采用 look-back 336，pygcn 在 CPU 上跨种子存在波动，钙钛矿案例的目标值来自图注而非编号表格。

**诚实失败。** MIMIC-III benchmarks：静态判定 R1（数据需申请授权），执行判定 INSUFFICIENT_EVIDENCE（`tensorflow==1.15.0` 无可用 wheel）。自动修复移除了失效的版本钉后安装成功，但代码依赖旧版 Keras，导入仍失败；报告如实记录修复无效，保留补丁并还原 checkout。

**外部资源阻塞。** SMB LTE benchmarks：论文（arXiv:2609.04802）声称 45.3% SMB LTE STR，但官方明确说明 600 条金标与评测代码未发布。实际抓取返回 HTTP 404，归类为 DATA_UNAVAILABLE，最终状态 BLOCKED。此类阻塞只能由作者解决，工具不生成替代数值。

**表格与科学 ML 重训。** 另有 12 个案例均为 REPRODUCED、MATCH，人工参考标签为 CAUTIOUS：

| 案例 | 论文目标 | 实测 |
|---|---|---|
| WDBC SVM | 0.98（arXiv:1807.01334） | **0.9825** |
| Pima DNN | 0.8021（arXiv:1707.08386） | **0.8052** |
| UCI Wine OvR | 0.9815（arXiv:2510.14449） | **0.9815** |
| Wine Quality MID | MAE 0.46216（arXiv:1810.08914） | **0.46758** |
| Concrete RF | R² 0.903（arXiv:2611.01447） | **0.9031** |
| Concrete SVR | R² 0.643（arXiv:2611.01447） | **0.6429** |
| Energy cooling RF | R² 0.969（arXiv:2611.01447） | **0.9687** |
| Energy heating GP | R² 0.998（arXiv:2611.01447） | **0.9982** |
| Adult income GB | 0.8816（arXiv:1810.10076） | **0.8746** |
| Iris MLP | 0.956（arXiv:2305.00987） | **0.9556** |
| WDBC MLP | 0.9472（arXiv:2305.00987） | **0.9649** |
| Wine from-scratch GD | 0.9259（arXiv:2510.14449） | **0.9259** |

案例详情：[distilbert-sst2](examples/cases/distilbert-sst2/README.md) · [mimic3-benchmarks](examples/cases/mimic3-benchmarks/README.md) · [fashion-mnist-mlp](examples/cases/fashion-mnist-mlp/README.md) · [dlinear-etth1](examples/cases/dlinear-etth1/README.md) · [gcn-cora](examples/cases/gcn-cora/README.md) · [perovskite-tau](examples/cases/perovskite-tau/README.md) · [superconductor-tc](examples/cases/superconductor-tc/README.md) · [smb-lte-blocked](examples/cases/smb-lte-blocked/README.md) · [ua-breast-cancer](examples/cases/ua-breast-cancer/README.md) · [ua-pima-diabetes](examples/cases/ua-pima-diabetes/README.md) · [ua-uci-wine](examples/cases/ua-uci-wine/README.md) · [ua-wine-quality](examples/cases/ua-wine-quality/README.md) · [ub-concrete-rf](examples/cases/ub-concrete-rf/README.md) · [ub-concrete-svr](examples/cases/ub-concrete-svr/README.md) · [ub-energy-cooling-rf](examples/cases/ub-energy-cooling-rf/README.md) · [ub-energy-heating-gp](examples/cases/ub-energy-heating-gp/README.md) · [uc-adult-income](examples/cases/uc-adult-income/README.md) · [uc-iris-mlp](examples/cases/uc-iris-mlp/README.md) · [uc-wdbc-mlp](examples/cases/uc-wdbc-mlp/README.md) · [uc-wine-gd](examples/cases/uc-wine-gd/README.md)

## 基准评测

对全部 20 个案例进行了判定一致性评测：将各案例 `results.json` 中的机器判定与人工标签对照，统计一致率、各类精确率与召回率，并生成混淆矩阵。结果为 **20/20 判定一致、推荐一致性 20/20**，其中 18 个 REPRODUCED、1 个 BLOCKED、1 个 INSUFFICIENT_EVIDENCE。

评测只读取已提交的产物，不重跑实验。人工标签基于对证据日志的独立阅读，不从机器判定复制。重新生成报告：

```bash
python -m paperrepro benchmark --manifest docs/benchmark/manifest.json --out docs/benchmark
```

结果见 [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md)。需要注意，样本规模有限且由同一组分析人员标注，该一致率不构成工具普遍正确性的证明。

## 配置

LLM 规划为可选功能。配置后由模型提出基于证据的计划；未配置时使用确定性规划器。任何 OpenAI 兼容接口均可：

```bash
export PAPERREPRO_BASE_URL=https://api.deepseek.com/v1
export PAPERREPRO_API_KEY=...
export PAPERREPRO_MODEL=deepseek-chat
```

| 变量 | 说明 |
|---|---|
| `PAPERREPRO_API_KEY`、`PAPERREPRO_MODEL` | 启用 LLM 规划；未设置则使用确定性规划器 |
| `PAPERREPRO_BASE_URL` | API 地址，默认 `https://api.openai.com/v1` |
| `PAPERREPRO_CACHE_DIR` | LLM 结果缓存目录 |
| `PAPERREPRO_AUTONOMY=0` | 关闭自动规划，恢复人工审核 |
| `PAPERREPRO_AUTONOMY_LLM_REQUIRED=1` | 强制要求 LLM，否则终止而非降级 |
| `PAPERREPRO_AUTONOMY_MAX_REPAIRS=N` | 自适应修复次数上限，默认 3 |
| `PAPERREPRO_MCP_ALLOW_EXECUTE=1` | MCP Server 开放执行类工具 |
| `PAPERREPRO_QUEUE_DIR` | 队列根目录，由 CLI、MCP 和 Web 共用 |

## 局限

- 目前面向单机、单种子执行；结果吻合是证据，不是充分证明。
- 数据划分与预处理的一致性不由工具自动验证，报告中的"可比性"维度会明确提示这一点。
- 不评价科研创新性；复现本身无法回答方法是否有价值。
- 缺失权重或受限数据会导致 BLOCKED 终态；工具不会绕过此类限制，也不生成替代数值。
- 对于没有明确可执行入口的大型代码库，工具会终止并提示编写 recipe，而不会随意选取脚本执行。

## 文档

详细文档目前为英文，如需中文版本可提出，将逐篇翻译。

| 文件 | 内容 |
|---|---|
| [docs/PROJECT_PLAN.md](docs/PROJECT_PLAN.md) | 目标、约束与各阶段验收标准 |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | 系统分层、模块地图与数据流 |
| [docs/RUBRIC.md](docs/RUBRIC.md) | 证据等级与判定标准的正式定义 |
| [docs/DECISIONS.md](docs/DECISIONS.md) | 关键架构决策及其代价 |
| [docs/DEVELOPMENT_LOG.md](docs/DEVELOPMENT_LOG.md) | 变更记录与问题处理 |
| [docs/TEST_REPORT.md](docs/TEST_REPORT.md) | 测试覆盖范围与未覆盖项 |
| [docs/ROADMAP.md](docs/ROADMAP.md) | 阶段划分与当前进度 |
| [docs/REPRODUCTION_REPORT.md](docs/REPRODUCTION_REPORT.md) | 首个完整执行案例 |
| [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md) | 20 案例判定一致性基准 |

## 许可

MIT，详见 [LICENSE](LICENSE)。
