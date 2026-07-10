# 子 Skill 数据协议

## 一、整体架构

主 skill 只做编排，不包含任何具体逻辑。子 skill 分两层：

**核心 skill（6 个，始终参与主流程）**：

```
microbiome-reproduction/          ← 主 skill（编排者，只读 SKILL.md）
│
├── workflow-extractor/           ← 核心 1: 论文深度解读 + workflow 提取 + accession 提取
├── data-validator/               ← 核心 2: 数据完整性验证 + 五级检查 + 分组提取 + 样本映射
├── env-manager/                  ← 核心 3: conda 环境检查/创建/验证
├── template-generator/           ← 核心 4: 生成执行脚本
├── execution-engine/             ← 核心 5: 逐步执行 + checkpoint
└── report-analyzer/              ← 核心 6: 生物一致性评判 + 报告生成
```

**条件 skill（2 个，特定条件才触发）**：

```
├── data-downloader/              ← 条件: 用户授权下载 FASTQ 数据时触发
├── paper-audit/                  ← 条件: 用户主动要求审查论文时触发
└── batch-surveyor/               ← 条件: 用户批量扫描 PDF 目录时触发
```

## 二、调用协议

### 2.1 主 skill → 子 skill（调用方式）

主 skill 通过 `Skill` 工具调用子 skill，`args` 字符串格式：

```
workdir=<绝对路径> action=<动作名> [extra_key=extra_value ...]
```

**每个子 skill 的 args 规范**：

| 子 skill | args 示例 |
|----------|----------|
| workflow-extractor | `workdir=/data/projects/paper_xxx action=extract pdf_path=/data/papers/xxx.pdf` |
| data-validator | `workdir=/data/projects/paper_xxx action=validate` 或 `action=validate_metadata` |
| env-manager | `workdir=/data/projects/paper_xxx action=check` 或 `action=create` |
| template-generator | `workdir=/data/projects/paper_xxx action=generate level3_answers=/path/to/answers.yaml` |
| execution-engine | `workdir=/data/projects/paper_xxx action=execute` 或 `action=resume from_step=04` |
| report-analyzer | `workdir=/data/projects/paper_xxx action=analyze` |
| data-downloader | `workdir=/data/projects/paper_xxx action=download` |
| paper-audit | `workdir=/data/projects/paper_xxx action=audit pdf_path=/data/papers/xxx.pdf` |
| batch-surveyor | `workdir=/data/output pdf_dir=/data/papers action=survey` |

### 2.2 子 skill → 主 skill（返回协议）

每个子 skill 完成后返回统一格式的 JSON 字符串：

```json
{
  "skill": "<skill_name>",
  "status": "ok" | "error" | "blocked",
  "data_type": "16S" | "SMG" | "multi_omics" | "metabolomics" | "other",
  "summary": {
    "<skill_specific_key>": "<value>"
  },
  "artifacts": [
    "01_interpretation/claims.md",
    "01_interpretation/workflow_graph.md"
  ],
  "warnings": [
    {"level": "INFO", "message": "使用了默认参数"},
    {"level": "WARNING", "message": "数据库版本降级"},
    {"level": "ERROR", "message": "关键步骤失败"}
  ],
  "next_action": "proceed" | "human_decision_required" | "retry" | "abort",
  "blocking_issues": []
}
```

**字段说明**：

| 字段 | 必须 | 说明 |
|------|:----:|------|
| `skill` | ✅ | 子 skill 名称 |
| `status` | ✅ | `ok`=成功 / `error`=执行错误 / `blocked`=需要人工介入 |
| `data_type` | ✅ | 论文数据类型，workflow-extractor 首次确定后其他 skill 透传 |
| `summary` | ✅ | 子 skill 特定的摘要信息，供主 skill 做编排决策 |
| `artifacts` | ✅ | 生成的文件列表（相对 workdir 的路径） |
| `warnings` | ✅ | 警告/错误信息列表 |
| `next_action` | ✅ | 告诉主 skill 接下来干什么 |
| `blocking_issues` | ❌ | 仅当 status=blocked 时有值，列出需要人工解决的问题 |

## 三、工作目录结构（所有子 skill 的共享数据空间）

```
workdir/<paper_name>/
│
├── paper_meta.yaml               # workflow-extractor 写入，其他所有子 skill 读取
│
├── 01_interpretation/            # workflow-extractor 写入
│   ├── claims.md
│   ├── workflow_graph.md
│   ├── step_details.yaml
│   ├── level3_queue.md
│   ├── methods_completeness.md
│   └── writing_clarity.tsv
│
├── 02_data_check/                # data-validator 写入
│   ├── data_feasibility_report.md
│   ├── data_status.yaml
│   ├── sample_mapping.tsv
│   ├── metadata_raw/             # 下载的元数据文件（CSV/XLSX/XML）
│   └── extracted_labels.tsv
│
├── 03_audit_report/              # paper-audit 写入（仅用户触发）
├── 04_env_check/                 # env-manager 写入
│   ├── env_requirements.md
│   └── env_status.yaml
│
├── 05_commands/                  # template-generator 写入 (.sh .R .py)
│   ├── 01_quality_control_fastp.sh
│   ├── 02_host_decontamination_bowtie2.sh
│   ├── 07_differential_abundance_maaslin2.sh
│   ├── 07_differential_abundance_maaslin2.R
│   ├── 08_machine_learning_siamcat__from_maaslin2.sh
│   ├── 08_machine_learning_siamcat__from_maaslin2.py
│   └── ...                       # {step_order}_{step}_{tool_tag}.{ext}
│                                 # 分支脚本: __from_{upstream_tool}
│
├── 06_output/                    # execution-engine 写入
│   ├── .checkpoint.json          # 全局执行状态（脚本粒度）
│   ├── logs/                     # 运行日志
│   ├── fastp/                    # tool_tag 目录
│   │   ├── .manifest.json        # 逐样本状态（仅 CLI 工具）
│   │   └── sample_*_fastp_*.fastq.gz
│   ├── bowtie2/
│   ├── metaphlan/
│   │   └── species_abundance_metaphlan.tsv
│   ├── maaslin2/
│   │   └── diff_abundance_maaslin2.tsv
│   └── ...
│
├── 07_report/                    # report-analyzer 写入
│   └── reproduction_report.md
│
└── human_decisions.yaml          # 主 skill 写入，记录所有 Level 3 人工决策
```

### paper_meta.yaml（全局元数据，workflow-extractor 写入，所有子 skill 读取）

**严格 Schema — 字段不可增删，值不可偏离规范。**

```yaml
# ====== 必填字段 ======
paper_id: "zhao_2022_mdd_multiomics"                     # snake_case，作者_年份_主题
paper_title: "Gut microbiome alterations in MDD..."       # 完整标题
data_type: SMG                                           # 必须为: 16S | SMG | multi_omics | metabolomics | other
host: human                                              # 必须为: human | mouse | rat | other
sample_count: 180                                        # 整数，或 "24+26" 格式
sequencing_platform: "Illumina NovaSeq 6000"              # 字符串，未知填 "not_specified"
paired_end: true                                         # true | false | "not_specified"

# ====== 可选字段（仅在特定情况出现）=====
status: UNPROCESSABLE | NOT_FEASIBLE                     # UNPROCESSABLE=PDF/TXT 不可读; NOT_FEASIBLE=数据不可获取
bioproject_accession: "PRJNA123456"                      # BioProject/SRA/GEO/ENA accession，未找到写 "NOT_FOUND"

# ====== 步骤列表 ======
canonical_steps:
  - step_id: quality_control                             # 唯一标识
    canonical_name: quality_control                      # pool.yaml 中的 canonical name
    source: EXPLICIT                                     # EXPLICIT | INFERRED | NOT_MENTIONED_OPTIONAL
    reason: "Trimmomatic v0.39 used for adapter trimming" # 必须包含论文具体内容！禁止泛化模板
    phase: data_processing                               # data_processing | data_analysis
```

**data_type 严格取值**：

| 值 | 含义 | 判定标准 |
|----|------|---------|
| `16S` | 16S rRNA 扩增子测序 | 论文描述了 16S 区域（V3-V4/V4）扩增和测序 |
| `SMG` | 鸟枪法宏基因组 | 论文描述了全基因组/宏基因组测序 |
| `multi_omics` | 多组学 | 微生物组 + 至少一种其他组学（代谢/蛋白/免疫/MRI） |
| `metabolomics` | 纯代谢组 | 只有代谢物检测 |
| `other` | 非标准类型 | MR/遗传学/GWAS/文献综述/纯计算，无微生物组测序数据 |

**host 严格取值**: `human` | `mouse` | `rat` | `other`

**reason 字段要求**：必须包含论文具体内容（工具名、版本、方法上下文），禁止使用泛化模板如 "Raw sequencing data requires quality filtering"。

**INFERRED 步骤的 reason 格式**：说明推断依据，如 "Human gut metagenomics requires host DNA removal — paper did not describe this step"

**NOT_MENTIONED_OPTIONAL 步骤**：额外需要 `action: skip` 字段。

## 四、子 Skill 间依赖关系（允许回环）

```
                    ┌──────────────────────────────────────────┐
                    │                                          │
                    ▼                                          │
workflow-extractor ──→ env-manager ──→ template-generator ──→ execution-engine ──→ report-analyzer
       │                    │                 │                      │                    │
       │                    │                 │                      │                    │
       └──── 任意子 skill 返回 status=blocked 时 ──→ 主 skill 暂停，等待人工处理 ──→ 重新调用该子 skill
                                                                                          │
       ┌──── 任意子 skill 返回 status=error 时 ────→ 主 skill 检查 blocking_issues ──→ 重试/修复/跳过
       │
       └──── execution-engine 可以跳回 env-manager（如发现环境缺失）或 template-generator（如需要重新生成脚本）
```

### 回环场景

| 场景 | 触发条件 | 回环路径 |
|------|---------|---------|
| **环境缺失** | execution-engine 执行时发现某工具未安装 | execution-engine → env-manager → template-generator → execution-engine |
| **参数需要调整** | execution-engine 运行失败，用户决定改参数 | execution-engine → template-generator → execution-engine |
| **人工决策后继续** | 任意子 skill 返回 blocked | 当前子 skill → 主 skill 收集答案 → 同一子 skill 继续 |
| **从中间步恢复** | 用户指定 `--from step_05` | 主 skill 直接跳转到 execution-engine，传入 `from_step=05` |
| **完全重跑** | 用户要求重新开始 | 主 skill 可选清空 workdir，从 workflow-extractor 重新开始 |

## 五、每个子 skill 的 summary 规范

### workflow-extractor → 返回

```json
{
  "summary": {
    "paper_title": "Gut microbiome alterations in MDD patients...",
    "data_type": "SMG",
    "host": "human",
    "canonical_steps_count": 12,
    "explicit_steps": 8,
    "inferred_steps": 3,
    "optional_skipped": 1,
    "not_in_pool_steps": 0,
    "level3_questions_count": 3,
    "has_host_decontamination": true,
    "has_functional_profiling": true,
    "has_assembly": false,
    "has_ml": false
  }
}
```

### workflow-extractor 的步骤推断逻辑

步骤推断由 **AI 全权主导**，根据论文的样本类型、实验设计、数据来源和核心 claims 灵活判断。不依赖硬编码规则表。

四类步骤来源判定：

| 来源 | 含义 | 判定依据 |
|------|------|---------|
| **EXPLICIT** | 论文明确写了 | 论文 Methods 中有对应描述 |
| **INFERRED** | 论文没写，但数据处理逻辑强制要求 | AI 根据样本类型/宿主/实验设计/claims 推断 |
| **NOT_MENTIONED_OPTIONAL** | 论文没写，也非必须 | AI 判断既非 EXPLICIT 也非必须 |

AI 推断时考虑的维度：样本类型（粪便/皮肤/口腔/血液/组织/土壤/海洋）、宿主类型、数据类型（16S/SMG/multi_omics）、实验设计（case-control/longitudinal/cross-sectional）、核心 claims。

推断步骤的参数全部使用默认值（Level 2）。详细逻辑见 `workflow-extractor/SKILL.md` 第六节。

### env-manager → 返回

```json
{
  "summary": {
    "total_envs_needed": 8,
    "envs_ready": 7,
    "envs_created": 2,
    "envs_fallback": 1,
    "fallback_details": [
      {"tool": "MetaPhlAn", "paper_version": "2.8", "used_version": "4.0.6", "reason": "not available via conda"}
    ],
    "total_dbs_needed": 4,
    "dbs_ready": 3,
    "dbs_missing": 1,
    "total_download_size_gb": 47,
    "disk_available_gb": 500
  }
}
```

### template-generator → 返回

```json
{
  "summary": {
    "steps_total": 12,
    "scripts_generated": 15,
    "cli_only": 8,
    "cli_with_r": 5,
    "cli_with_python": 2,
    "parameters_from_paper": 12,
    "parameters_from_human": 5,
    "parameters_omitted_default": 30
  }
}
```

### execution-engine → 返回

```json
{
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 14,
    "scripts_failed": 0,
    "scripts_skipped": 1,
    "total_runtime_hours": 18.5
  }
}
```

### report-analyzer → 返回

```json
{
  "summary": {
    "claims_total": 12,
    "core_claims": 7,
    "supporting_claims": 5,
    "core_confirmed": 5,
    "core_trend": 1,
    "core_contradiction": 1,
    "core_inconclusive": 0,
    "global_verdict": "PARTIALLY_REPRODUCED",
    "difference_expected": 2,
    "difference_methodological": 1,
    "difference_potential": 1,
    "difference_insufficient": 0
  }
}
```

## 六、主 skill 的编排决策树

```
主 skill 收到子 skill 返回值后:

if status == "ok" and next_action == "proceed":
    → 调用下一个子 skill（线性推进）

elif status == "blocked":
    → 展示 blocking_issues 给用户
    → 收集用户回答
    → 写入 human_decisions.yaml
    → 重新调用同一个子 skill，传入 action=continue

elif status == "error":
    → 检查 warnings 中的 ERROR 级别信息
    → 根据错误类型自动决策:
        - RECOVERABLE → 重试（最多 3 次）
        - FIXABLE → 展示修复建议给用户
        - PARAMETER_ERROR → 回退到 template-generator 改参数
        - FATAL → 询问用户是否跳过/中止

elif next_action == "retry":
    → 重新调用同一个子 skill（使用相同参数）
```

## 七、数据来源声明

本 skill 体系**不负责原始数据的获取和准备**。默认使用者在执行前已经：

- 下载好所有原始 FASTQ 文件（或从 NCBI SRA/EBI ENA 获取）
- 将原始数据放在约定的 `raw_data/` 目录下
- 知晓数据的样本分组信息（case/control 等）
- 具备访问公共数据库的网络条件

`env-manager` 仅负责工具和参考数据库（如 SILVA、MetaPhlAn marker DB）的下载，不负责原始测序数据。
