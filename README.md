# PaperRepro

[![CI](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/liaooss/paperrepro-agent/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)

给定一篇论文和代码仓库，PaperRepro 自动准备环境、运行实验、比对数字，并生成一份可追溯的报告——每个数字都能对应到具体的命令和日志行。当前版本 **0.21.10**，455 个测试通过。

## 它能做什么

它提供两个命令，对应两个不同的问题：

- **`assess`（静态评估）**：只读论文和代码，不跑实验，秒级完成。回答"**值不值得动手复现**"，产出证据等级和 R0–R3 判定，适合动手前筛选或放进 CI。
- **`run`（真实执行）**：真正准备环境、跑实验、比对数字，耗时几分钟到几小时。回答"**到底复现了没有**"，产出实测值、差值、复现状态和评价报告。

通常先用 `assess` 筛选，再用 `run` 验证；也可以跳过第一步直接 `run`。两者都不需要 API key。

启动 = 运行上面其中一个命令。下面按这两种情况分别给出命令。

## 安装

需要 Python 3.10+，运行时仅依赖标准库。PDF 论文需额外装解析依赖。

```bash
git clone https://github.com/liaooss/paperrepro-agent
cd paperrepro-agent
pip install -e .
pip install -e '.[pdf]'   # 需要解析 PDF 时执行
```

## 启动静态评估

只想判断值不值得复现、不跑实验时，用 `assess`：

```bash
paperrepro assess 论文地址 --repo 代码地址 --smoke
```

`--smoke` 表示快速模式。在 CI 中可用 `--fail-on R1` 按判定等级设置退出码。产出写入 `reproduction-assessment/`（`report.md`、`scorecard.json`、`reproduction_plan.md`），**没有实测数字**，因为没跑实验。

## 启动真实执行

要真正复现论文时，用 `run`。`run` 需要知道数据集在哪，按数据集是否已下载二选一：

**没下载数据集**（让工具自动获取公开数据集）：

```bash
paperrepro run 论文地址 --repo 代码地址 --data no --auto
```

**下载了数据集**（把已有的数据集目录交给工具）：

```bash
paperrepro run 论文地址 --repo 代码地址 --data 数据集地址 --auto
```

`论文地址` 可以是 arXiv 链接或本地文件，`代码地址` 是仓库链接或本地目录，`数据集地址` 是已下载数据集的根目录。`--data no` 和 `--data <目录>` 只是 `run` 命令的数据参数选择，不是两种不同命令。加 `--plan-only` 可只看计划、不执行，先确认数据和命令识别正确。

典型输出：

```
status    REPRODUCED  all 1 compared claim(s) match within tolerance
run       ok
metrics   accuracy=0.9106
claims    MATCH:1
viability 4.3/5  use as a baseline
time      0.6 min   disk 1.7 GB
advice    use as a baseline
reading   status=reproduction verdict; advice=adoption guidance; viability is execution viability, not research value
```

结果写入 `runs/<名称>/`，核心文件：`run_report.md`（完整报告）、`results.json`（结构化结果）、`evaluation.md`（评价）、`plan.md`（命令计划）、`artifacts/*.log`（原始日志）。

## 常用选项

```bash
paperrepro run paper.pdf --repo ./code --plan-only              # 只看计划
paperrepro run paper.pdf --repo ./code --domain cv --backend docker
paperrepro run paper.pdf --repo ./code --limit-minutes 60       # 限制时长
```

`--backend` 支持 `local`（venv）、`conda`、`docker`。`--data <目录>` 会在该目录及浅层子目录匹配论文提到的数据集；缺失且有公开来源的会补下载并在报告中说明。数据集在报告中标为 `user-provided`（用户提供）、`public (cached)`（缓存复用）或 `non-public dataset`（需申请）。

## 复现状态与评价

五种状态：`REPRODUCED`（全部吻合）、`PARTIALLY_REPRODUCED`（部分吻合）、`NOT_REPRODUCED`（均不吻合）、`BLOCKED`（缺作者独有资源，如未发布权重）、`INSUFFICIENT_EVIDENCE`（无可比数据）。

状态与价值评分独立——"没跑起来"不等于"论文数值有误"。报告另将论文声明参数与代码配置逐项对照（学习率、batch size、epoch 等 10 类），并独立给出六维参考价值评分。失败原因分类记录（`ENV_CONFLICT`、`MISSING_WEIGHTS`、`DATA_UNAVAILABLE`、`PERMISSION_DENIED` 等），每类对应不同处理方式。

## 案例与基准

20 个完整执行的案例，覆盖 CV、NLP、时间序列、图学习、科学 ML，例如 DistilBERT/SST-2（论文 91.3，实测 91.06）、Fashion-MNIST MLP、DLinear/ETTh1、GCN/Cora；也包含诚实失败（MIMIC-III）和外部资源阻塞（SMB LTE）。基准评测机器判定与人工标签 **20/20 一致**（同一分析者标注，不构成泛化正确性证明）。案例清单见 [examples/cases/](examples/cases/)，评测见 [docs/benchmark/benchmark.md](docs/benchmark/benchmark.md)。

## 用 LLM 运行（可选）

默认走确定性逻辑、离线可用。要让 LLM 辅助规划，先配置任意 OpenAI 兼容接口。

**这些配置是环境变量，不写进任何文件**——工具只从环境变量读取，没有 `.env` 文件机制。在终端里执行下面对应系统的命令即可（每次开新终端都要重设）：

Windows PowerShell：

```powershell
$env:PAPERREPRO_BASE_URL = "https://api.deepseek.com/v1"
$env:PAPERREPRO_API_KEY  = "你的key"
$env:PAPERREPRO_MODEL    = "deepseek-chat"
```

Linux / macOS（bash）：

```bash
export PAPERREPRO_BASE_URL=https://api.deepseek.com/v1
export PAPERREPRO_API_KEY=...
export PAPERREPRO_MODEL=deepseek-chat
```

想永久生效，Windows 可在"系统属性 → 环境变量"里添加，或写入 PowerShell 配置文件（`$PROFILE`）；Linux/Mac 写入 `~/.bashrc` 或 `~/.zshrc`。

然后**去掉 `--auto`** 运行——`--auto` 会强制走确定性规划、不调用 LLM，这是最容易踩的坑：

```bash
paperrepro run 论文地址 --repo 代码地址 --data 数据集地址
```

要点：

- LLM 只辅助提出执行计划，命令和指标必须对得上仓库里真实存在的证据，否则丢弃并回退确定性规划；事实比对和复现状态始终由确定性流水线给出。
- 配了 key 但没设模型，或接口不可用时，自动回退确定性规划，不报错。
- 想强制必须 LLM、不许回退：设 `PAPERREPRO_AUTONOMY_LLM_REQUIRED=1`。
- 想完全不用 LLM：加 `--auto`（即前面启动命令的写法），或设 `PAPERREPRO_LLM=0`。
- 关闭自动规划、恢复人工审核闸门：设 `PAPERREPRO_AUTONOMY=0`。

## 文档

[架构](docs/ARCHITECTURE.md) · [判定标准](docs/RUBRIC.md) · [设计决策](docs/DECISIONS.md) · [测试报告](docs/TEST_REPORT.md) · [路线图](docs/ROADMAP.md) · [变更记录](CHANGELOG.md)

## 许可

MIT，详见 [LICENSE](LICENSE)。
