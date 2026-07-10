# template-generator


## 目录

- 职责
- 输入
- 输出
- 一、脚本分类
- 二、脚本架构：拆分设计
- 三、参数三级解析
- 四、命令生成
- 五、R/Python 脚本生成
- 六、分析阶段多工具并行
- 七、生成流程
- 八、返回协议
- 设计规范
- 配置文件参考

## 职责

根据 workflow-extractor 的 step_details + env-manager 的 env_status + 编排器 的 human_decisions，生成可执行的脚本（.sh .R .py）。

**核心原则：根据论文参数、实际环境和已确认决策生成脚本；把 pool.yaml 的 command_hints 当作提示而非可信命令，并在执行前完成静态检查。**

## 输入

- `workdir`：工作目录绝对路径（通过 args 传入）
- 从 workdir 读取：
  - `paper_meta.yaml` → data_type, paired_end, sample_count
  - `01_interpretation/step_details.yaml` → 每步工具、版本、参数、数据库、上下游关系
  - `04_env_check/env_status.yaml` → 环境名、数据库路径、状态
  - `human_decisions.yaml` → Level 3 用户决策值
- 参考文件：
  - `pool.yaml` → command_hints + 环境 recipe + 工具元数据

## 输出

```
05_commands/
├── _boilerplate.sh              # 共享 plumbing（所有步骤 .sh 脚本 source 它）
├── 01_quality_control_fastp.sh
├── 02_host_decontamination_bowtie2.sh
├── 03_taxonomic_profiling_SMG_metaphlan.sh
├── 05_alpha_diversity_vegan.sh
├── 05_alpha_diversity_vegan.R
├── 06_beta_diversity_vegan.sh
├── 06_beta_diversity_vegan.R
├── 07_differential_abundance_maaslin2.sh
├── 07_differential_abundance_maaslin2.R
├── 07_differential_abundance_deseq2.sh
├── 07_differential_abundance_deseq2.R
├── 08_machine_learning_siamcat.sh
├── 08_machine_learning_siamcat.R
└── ...
```

**命名规则**：`{step_order}_{canonical_step}_{tool_tag}.{ext}`

- step_order 从 paper_meta.yaml 的 canonical_steps 序号获取
- tool_tag 从 pool.yaml 对应工具的 tool_tag 字段获取

---

## 一、脚本分类

### 1.1 三类脚本

| 类型 | 适用场景 | 生成文件 | 示例 |
|------|---------|---------|------|
| **纯 CLI** | 工具是命令行程序，参数完整 | `.sh` 一个文件 | fastp, Bowtie2, MetaPhlAn, MEGAHIT |
| **CLI + R** | R 分析脚本（vegan, DESeq2, MaAsLin2 等） | `.sh` wrapper + `.R` 分析文件 | alpha_diversity, differential_abundance |
| **CLI + Python** | Python 分析脚本（CatBoost、scikit-learn、MOFA2 等） | `.sh` wrapper + `.py` 分析文件 | machine_learning, multi_omics_integration |
| **CLI + R** | R 分析脚本（SIAMCAT 等） | `.sh` wrapper + `.R` 分析文件 | machine_learning |

### 1.2 判断依据

AI 根据 pool.yaml 的 `command_hints` 判断工具属于哪类：
- `input_type` 包含 "TSV" + `key_flags` 为 null → 分析脚本（需要 R/Python）
- `input_type` 包含 "FASTQ"/"FASTA" + `key_flags` 有值 → CLI 工具

---

## 二、脚本架构：拆分设计

**Plumbing 和业务逻辑分离。** template-generator 先生成 `_boilerplate.sh`（一次），然后每个步骤脚本只写核心命令并 source 它。AI 只负责把工具命令写对，plumbing 由 `_boilerplate.sh` 统一处理。

### 2.1 _boilerplate.sh（template-generator 生成一次）

`_boilerplate.sh` 是 05_commands/ 下的共享文件，封装所有重复 plumbing。AI 生成此文件一次，后续步骤脚本通过 `source "$SCRIPT_DIR/_boilerplate.sh"` 加载。

它提供的功能：
- `set -euo pipefail`、SIGINT / SIGTERM trap
- 路径解析（`WORKDIR`、`SCRIPT_DIR`）
- 并发保护（lock 文件）
- conda 激活（从步骤脚本设置的 `ENV_NAME` 变量读取）
- 日志配置（`LOG_DIR`、`LOG_FILE`、tee 双写）
- **samples.txt 管理**（见 2.1.1）
- PE 配对验证（当 `MODE=PE`）
- manifest 初始化与逐样本读写
- 逐样本主循环（遍历 samples.txt，跳过已完成，调用 `run_sample()`）
- 中断恢复（当前样本完成后安全退出）
- merge 钩子（如果步骤脚本设置了 `MERGE_CMD`）
- 退出码汇总

#### 2.1.1 Master samples.txt 机制

**一份主本，逐步复制。** 整个 pipeline 的样本名只在 info 源确定时生成一次。

**主本来源（按优先级）**：

```
MASTER_SAMPLE_LIST="./06_output/samples.txt"

boilerplate 启动时:

  1. 检查 MASTER_SAMPLE_LIST 是否已存在 → 有则直接复制到本地，跳过

  2. 检查 02_data_check/sample_mapping.tsv 是否存在:
     → 是: 从 sample_mapping.tsv 第一列提取 run_accession
           写入 MASTER_SAMPLE_LIST（主本）
           data-validator 已验证过的权威列表

  3. 复制主本到 $OUTPUT_DIR/samples.txt（本地副本）
```

每个步骤只操作自己的本地副本。下游步骤直接从主本复制，不与文件名打交道。

**步骤脚本的职责**：
- 设置配置变量：`ENV_NAME`、`TOOL_TAG`、`STEP_ID`、`INPUT_DIR`、`MODE`
- 直接从 master samples.txt 复制样本列表
- 定义 `run_sample()` 函数 — 只包含工具命令
- 可选设置 `MERGE_CMD`
- 调用 `main`

### 2.2 步骤脚本模板

```bash
#!/bin/bash
#SBATCH --job-name={step_id}_{tool_tag}
#SBATCH --cpus-per-task={cpu}
#SBATCH --mem={mem_gb}G
#SBATCH --output=06_output/logs/%x_%j.log

# ====== 加载 plumbing ======
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/_boilerplate.sh"

# ====== 步骤配置 ======
ENV_NAME="env_fastp_0_23"
TOOL_TAG="fastp"
STEP_ID="01_quality_control"

# 输入配置
INPUT_DIR="./raw_data"
INPUT_GLOB="*_R1.fastq.gz"
MODE="PE"                          # PE | SE | TSV

# ====== Paper Context ======
# Paper: Zhao et al. 2022
# Original: "Readfq v8 was conducted to acquire the clean data"
# Our tool: fastp v0.23.4 (pool default)
# Reason: Readfq is minimal QC; fastp provides superior adapter trimming

# ====== 核心命令 ======
run_sample() {
    local sample=$1     # sample = run_accession（如 SRR18063824）

    fastp -i "$INPUT_DIR/${sample}_R1.fastq.gz" \
          -I "$INPUT_DIR/${sample}_R2.fastq.gz" \
          -o "$OUTPUT_DIR/${sample}_${TOOL_TAG}_R1.fastq.gz" \
          -O "$OUTPUT_DIR/${sample}_${TOOL_TAG}_R2.fastq.gz" \
          --qualified_quality_phred 20 \
          --length_required 75 \
          --thread {cpu}
}

# ====== 启动 ======
main
```

**TSV 模式**（无逐样本循环，队列级处理）：

```bash
MODE="TSV"

run_sample() {
    # TSV 模式下 run_sample 处理整个输入文件，而非逐样本
    # $INPUT_FILE 是完整的输入 TSV 路径（由 boilerplate 设置）
    local input=$INPUT_FILE
    local output="$OUTPUT_DIR/alpha_diversity_${TOOL_TAG}.tsv"

    Rscript "$SCRIPT_DIR/{step_id}_{tool_tag}.R" "$input" "$output"
}
```

### 2.3 _boilerplate.sh 暴露的变量

| 变量 | 来源 | 说明 |
|------|------|------|
| `WORKDIR` | boilerplate 设置 | workdir 根路径，已 cd |
| `SCRIPT_DIR` | 步骤脚本设置 | 步骤脚本所在目录 |
| `OUTPUT_DIR` | boilerplate 设置 | `./06_output/{TOOL_TAG}/` |
| `SAMPLE_LIST` | boilerplate 设置 | `$OUTPUT_DIR/samples.txt` |
| `MANIFEST` | boilerplate 设置 | `$OUTPUT_DIR/.manifest.json` |
| `INPUT_FILE` | boilerplate 设置 | TSV 模式下完整的输入文件路径 |
| `_interrupted` | boilerplate 维护 | Ctrl+C 标志 |

### 2.4 sbatch 和 bash 兼容

- sbatch 模式：`#SBATCH` 行生效，自动分配资源
- bash 模式：`#SBATCH` 行是注释，被忽略
- `SCRIPT_DIR + source _boilerplate.sh` 确保两种模式下路径一致

---

## 三、参数三级解析

### 3.1 解析逻辑

脚本生成时，每个参数的来源判定：

```
for each parameter in step_details.yaml:
  if parameter has paper_value (source: EXPLICIT):
    → 写进脚本，标记 # Paper-specified parameter
  elif parameter.name in human_decisions:
    → 写进脚本，标记 # User-specified parameter (Level 3)
  else:
    → 不写，让工具使用内置默认值
    → 仅 key_flags 中的必须参数由 AI 根据数据类型填常用值
```

### 3.2 三级优先级

| 级别 | 来源 | 处理 |
|------|------|------|
| L1 (PAPER) | step_details.yaml 中 source=EXPLICIT 的参数 | 直接写进脚本命令 |
| L2 (DEFAULT) | 工具的 built-in 默认值 | **不写**——省略，让工具用内置默认 |
| L2 (MUST) | key_flags 中必须出现但论文没提的参数 | AI 根据数据类型填值 |
| L3 (HUMAN) | human_decisions.yaml 中的 resolved_value | 写进脚本，覆盖默认 |

### 3.3 脚本注释必须包含论文上下文

每个脚本的开头注释段必须在 shell boilerplate 之后、实际命令之前，写入论文上下文：

```bash
# ====== Paper Context ======
# Paper: Zhao et al. 2022 — Multi-omics gut microbiome in MDD
# Original method: "Readfq v8 was conducted to acquire the clean data"
# Paper tool: Readfq v8 → Our tool: fastp v0.23.4 (pool default)
# Reason: Readfq is minimal QC; fastp provides superior adapter trimming & reporting
# ============================
```

对于 INFERRED 步骤，注释必须说明推断依据：
```bash
# Reason (INFERRED): Human gut metagenomics requires host DNA removal —
#   paper did not describe this step. Using Bowtie2 against GRCh38.
```

禁止在脚本注释中使用泛化语言如 "Performing quality control" 而不带任何论文上下文。

---

## 四、命令生成

### 4.1 AI 生成命令的依据

AI 生成每条命令时，综合以下信息：

| 信息来源 | 提供什么 |
|---------|---------|
| pool.yaml command_hints | paired_handling, key_flags, db_flag, merge_step, notes |
| pool.yaml tool_metadata | tool_tag, environment |
| env_status.yaml | environment 路径, database 路径 |
| step_details.yaml | 输入输出模式, PE/SE, 论文参数 |
| AI 自身知识 | 工具 CLI 具体语法 |

### 4.2 命令生成强制约束

AI 生成命令时，以下规则不可违反：

**环境名称**：
- `.sh` 中 `conda activate <env>` 的环境名**必须**从 `env_status.yaml` 中获取，不得自行推测
- 环境名有严格的格式：`env_<tool>_<major>_<minor>`，如 `env_metaphlan_4_0`

**关键参数**：
- `command_hints.key_flags` 中列出的参数**必须**出现在命令中，缺一不可
- 例如 MetaPhlAn 的 `--input_type` 必须在命令里

**数据库路径**：
- 数据库路径**必须**从 `env_status.yaml` 的 `databases` section 获取
- 使用 `command_hints.db_flag` 的格式嵌入，如 `--bowtie2db {db_path}`

**输入输出路径**：
- INPUT 和 OUTPUT **必须**使用 tool_tag 目录结构
- INPUT 从上游 tool_tag 目录读取，OUTPUT 写入当前 tool_tag 目录
- 路径格式：`./06_output/{tool_tag}/{sample}_{tool_tag}_{descriptor}.ext`

**R/Python 脚本**：
- R 包名**必须**匹配论文描述的工具（如 paper 用 vegan → R 脚本用 `library(vegan)`）
- 不得擅自替换包（如 paper 用 DESeq2 但 AI 写成 edgeR）

### 4.3 逐样本循环 vs 队列级处理

AI 根据 command_hints 判断循环模式。`_boilerplate.sh` 根据 `MODE` 变量自动选择：

```
MODE="PE" 或 MODE="SE":
  → 逐样本循环，boilerplate 自动处理 samples.txt、manifest、中断恢复
  → AI 只需在 run_sample() 中写单样本命令
  → 如果步骤设置了 MERGE_CMD，所有样本完成后自动执行 merge

MODE="TSV":
  → 队列级处理，boilerplate 调用 run_sample() 一次
  → run_sample() 接收 INPUT_FILE 变量（完整 TSV 路径）
  → 不生成 .manifest.json，无逐样本追踪
```

**样本名来源**：从 `02_data_check/sample_mapping.tsv` 第一列获取（data-validator 已验证的权威列表）。整个 pipeline 内部统一使用 run_accession（通常是 SRR 号）。

**恢复行为**（`_boilerplate.sh` 自动处理，AI 无需关心）：
| 场景 | 行为 |
|------|------|
| 首次运行 | 创建 manifest → 逐个执行 |
| 崩溃后重跑 | 已完成样本 skip → 从断点继续 |
| execution-engine 恢复扫描后 | "running" 样本已重置 → 重跑 |
| Ctrl+C | 当前样本完成后安全退出 |

### 4.3 输入输出路径推导

```
对每个 step，AI 倒查上游:
  1. step_details.yaml.inputs.from_step → 上游 canonical step
  2. pool.yaml.tools.{upstream_step}.primary.tool_tag → 上游 tool_tag
  3. pool.yaml.tools.{upstream_step}.primary.command_hints.output_per_sample → 上游输出模式
  4. 确定 INPUT_DIR 和文件 glob

当前 step 的 OUTPUT_DIR:
  从 pool.yaml command_hints.output_per_sample 提取 tool_tag → "./06_output/{tool_tag}/"
```

输入输出路径全部使用**从 WORKDIR 根出发的相对路径**。

### 4.4 Merge 步骤

逐样本工具在 .sh 末尾生成 merge 命令：
```bash
# ====== Merge ======
echo "Merging per-sample profiles..."
merge_metaphlan_tables.py ./06_output/metaphlan/*_metaphlan_profile.tsv \
    > ./06_output/metaphlan/species_abundance_metaphlan.tsv
```

队列级分析步骤直接以 merge 产物作为输入。

### 4.5 MAG bin 重命名

AI 在需要合并 bins 的步骤中，自动插入序列头重命名的逻辑：
```bash
# 为每个样本的 bin 序列头加样本名前缀
for fasta in ./06_output/binner/*_bins/*.fa; do
    sample=$(basename $(dirname "$fasta") _bins)
    sed -i "s/^>/>${sample}_/" "$fasta"
done
cat ./06_output/binner/*_bins/*.fa > ./06_output/derep/all_bins.fa
```

---

## 五、R/Python 脚本生成

### 5.1 结构

`.sh` wrapper 负责环境准备 + 传参：

```bash
#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKDIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$WORKDIR" || exit 1

source $(conda info --base)/etc/profile.d/conda.sh
conda activate env_r_microbiome_4_3

INPUT="./06_output/metaphlan/species_abundance_metaphlan.tsv"
OUTPUT="./06_output/vegan/alpha_diversity_vegan.tsv"
mkdir -p "$(dirname "$OUTPUT")"

Rscript "$SCRIPT_DIR/05_alpha_diversity_vegan.R" "$INPUT" "$OUTPUT" shannon simpson chao1
```

`.R` / `.py` 脚本通过命令行参数接收所有路径：

```r
#!/usr/bin/env Rscript
# 所有路径通过命令行参数传入，不写死
args <- commandArgs(trailingOnly = TRUE)
input_file <- args[1]
output_file <- args[2]
indexes <- args[-c(1, 2)]

library(vegan)
abund <- read.table(input_file, header = TRUE, row.names = 1, sep = "\t", check.names = FALSE)
# ... 计算逻辑 ...
write.table(result, output_file, sep = "\t", row.names = FALSE, quote = FALSE)
```

```python
#!/usr/bin/env python3
import sys
input_file = sys.argv[1]
output_file = sys.argv[2]
# ... 计算逻辑 ...
```

### 5.2 AI 如何生成 R/Python 代码

AI 根据以下信息生成分析代码：

| 信息 | 用途 |
|------|------|
| pool.yaml command_hints.notes | 包名、函数名、分析流程 |
| step_details.yaml.parameters | 自定义参数 |
| input_type | 输入数据格式 |
| output_per_sample | 输出文件路径和格式 |
| AI 自身 R/Python 知识 | 具体 API 语法 |

---

## 六、分析阶段多工具并行

同一 canonical step 有多个工具时（来自 alternatives），每个工具生成独立脚本：

```
05_commands/
  07_differential_abundance_maaslin2.sh
  07_differential_abundance_maaslin2.R
  07_differential_abundance_deseq2.sh
  07_differential_abundance_deseq2.R
  07_differential_abundance_ancombc.sh
  07_differential_abundance_ancombc.R
```

各脚本路径独立、输入一致、输出到不同 tool_tag 目录。execution-engine 负责调度串行/并行执行。

---

## 七、生成流程

```
template-generator 收到 action=generate
         │
         ▼
┌─────────────────────────────────────────────┐
│ 1. 读取输入                                  │
│    - paper_meta.yaml                        │
│    - step_details.yaml                      │
│    - env_status.yaml                        │
│    - human_decisions.yaml                   │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 2. 遍历每个 canonical step                   │
│    - 跳过 source=NOT_MENTIONED_OPTIONAL        │
│    - 跳过 canonical_name=NOT_IN_POOL           │
│    - 确定 step_order (按 paper_meta.yaml 序) │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 3. 对每个 step 的工具:                       │
│    - 查 pool.yaml 获取 command_hints        │
│    - 解析 IO 链（上游产出 → 当前输入）        │
│    - 三级参数解析                            │
│    - AI 生成 .sh (和 .R/.py 如需要)           │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 4. 写入 05_commands/ 目录                    │
└──────────┬──────────────────────────────────┘
           │
           ▼
      返回给编排器
```

---

## 八、返回协议

```json
{
  "skill": "template-generator",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "steps_total": 12,
    "scripts_generated": 15,
    "cli_only": 8,
    "cli_with_r": 5,
    "cli_with_python": 2,
    "parameters_from_paper": 12,
    "parameters_from_human": 5,
    "parameters_omitted_default": 30
  },
  "artifacts": [
    "05_commands/01_quality_control_fastp.sh",
    "05_commands/02_host_decontamination_bowtie2.sh",
    "05_commands/03_taxonomic_profiling_SMG_metaphlan.sh",
    "05_commands/05_alpha_diversity_vegan.sh",
    "05_commands/05_alpha_diversity_vegan.R",
    "05_commands/06_beta_diversity_vegan.sh",
    "05_commands/06_beta_diversity_vegan.R",
    "05_commands/07_differential_abundance_maaslin2.sh",
    "05_commands/07_differential_abundance_maaslin2.R",
    "05_commands/07_differential_abundance_deseq2.sh",
    "05_commands/07_differential_abundance_deseq2.R",
    "05_commands/07_differential_abundance_ancombc.sh",
    "05_commands/07_differential_abundance_ancombc.R",
    "05_commands/08_machine_learning_siamcat.sh",
    "05_commands/08_machine_learning_siamcat.R"
  ],
  "warnings": [
    {"level": "INFO", "message": "30 parameters omitted (using tool defaults)"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

---

## 设计规范

- `module-protocol.md` — 模块 数据协议、workdir schema、返回格式
- `error-handling.md` — 错误处理与重试策略（供 execution-engine 使用）

## 配置文件参考

- `pool.yaml` — command_hints + tool_tag + 工具元数据
- `databases.yaml` — 数据库路径配置
