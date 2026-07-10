# data-validator


## 目录

- 职责
- 输入
- 输出
- 一、触发条件与搜索模式（编排器 逻辑）
- 二、action=validate：五级递进检查
- 三、可行性判定
- 四、完整搜索链路
- 五、输出文件
- 七、返回协议

## 职责

在计算资源投入之前判断数据是否满足复现要求。不只是"数据存在吗？"，而是**实际下载元数据文件，解析内容，验证能否提取出分组标签**。

核心教训来自 Lubomski 2022：SRA 有 FASTQ（✅），Run Table 有列（✅），但深入解析后发现没有一个字段能区分 PD vs HC（❌），且作者上传了全部 184 人的数据但论文只用了 74 对（❌ 子集不可识别）。

两个 action：
- `validate`：搜索 FASTQ + 下载元数据 + 提取分组 + 判定可行性（**默认触发**，两者都不提供时）
- `validate_metadata`：仅搜索 metadata + 分组标签（用户提供了 FASTQ 但没给 metadata 时触发）

下载 FASTQ 由 `data-downloader` 独立负责。

---

## 输入

- `workdir` — 读取 `paper_meta.yaml`、`01_interpretation/step_details.yaml`、`01_interpretation/claims.md`

## 输出

```
02_data_check/
├── data_feasibility_report.md   # 人类可读报告
├── data_status.yaml             # 机器可读状态
├── sample_mapping.tsv           # 样本 ID 映射表（SRR ↔ sample_name）
├── metadata_raw/                # 下载的元数据文件（CSV/XLSX/XML，不含 FASTQ）
│   ├── SraRunTable.csv
│   ├── biosample_batch.xml
│   └── supplementary_*.xlsx
└── extracted_labels.tsv         # 如果能提取分组的话
```

---

## 一、触发条件与搜索模式（编排器 逻辑）

```
初始化时根据用户输入决定触发哪个 action:

  1. raw_data_path ✓ + metadata_path ✓
     → action=validate
     → 仅搜索已有 metadata (Level 3)，不搜 FASTQ，不搜外部元数据
     → 从用户提供的 metadata 中提取分组标签 + 样本列表
     → 分组提取成功 + 可映射 → FEASIBLE
     → 分组提取失败 → 至少 PARTIALLY_FEASIBLE（无法做差异丰度/ML/网络）
     → 跳过 data-downloader

  2. raw_data_path ✓ + metadata_path ✗
     → action=validate_metadata
     → 只搜索 metadata + 分组标签，不搜 FASTQ
     → 确定能否使用 SRA 通路:
         ├── 先查 paper_meta.yaml 的 bioproject_accession
         ├── bioproject_accession 存在且不是 NOT_FOUND → 直接用，可走 SRA Run Table + BioSample
         ├── bioproject_accession = NOT_FOUND → 检查 FASTQ 文件名是否含 SRR
         │     ├── 含 SRR → 反向查 BioProject → 可用 SRA 通路
         │     └── 不含 SRR → 跳过 SRA/BioSample，从期刊补充材料开始
     → 元数据双重目的:
         ① 分组标签（group labels）— 差异丰度/ML/网络的必要条件
         ② 样本名称映射（sample_name ↔ FASTQ 文件名）— 后续步骤的样本 ID 来源
     → 找到 + 可映射 → FEASIBLE
     → 找到但映射不上 → NOT_FEASIBLE（元数据无法挂到样本上，无意义）
     → 找不到 → NOT_FEASIBLE

  3. raw_data_path ✗ + metadata_path ✓
     → action=validate
     → 搜索 FASTQ (Level 1)，验证已有 metadata (Level 3)
     → FASTQ 找到 + metadata 可映射 → FEASIBLE
     → FASTQ 找不到 → NOT_FEASIBLE

  4. raw_data_path ✗ + metadata_path ✗
     → action=validate
     → 阶段 A: 从 paper_meta.yaml 读取 bioproject_accession
              NOT_FOUND → 联网检索 兜底 → 仍找不到 → NOT_FEASIBLE
     → 阶段 B: 并行搜索 FASTQ (Level 1) + metadata (Level 2-3)
     → 两者都找到且可映射 → FEASIBLE
     → 缺一 → NOT_FEASIBLE

完成后的反馈:

  FEASIBLE:
    → 如果 FASTQ 未提供 → 告知用户数据源，询问"自动下载？"
    → 如果 metadata 未提供 → 告知用户找到了 metadata，展示分组信息
  PARTIALLY_FEASIBLE → 列出可做/不可做的步骤，询问"继续 or 报告？"
  NOT_FEASIBLE → 跳过 env-manager / template-generator / execution-engine
                → 直接 report-analyzer
```

---

## 二、action=validate：五级递进检查

```
Level 1: 测序数据存在吗？          → 不存在 → NOT_FEASIBLE，停止
Level 2: 元数据文件在哪？          → 列出所有候选
Level 3: 下载元数据，提取分组标签   → 核心步骤！
Level 4: 数据量与论文匹配吗？      → 作者过度上传？能识别子集吗？
Level 5: 样本 ↔ FASTQ 能映射吗？  → run_accession 一致吗？
```

---

### Level 1：测序数据存在性

**目标**：FASTQ 文件可公开获取。

**步骤**：
```
1. 从 paper_meta.yaml 读取 bioproject_accession
2. 如果 NOT_FOUND → 联网检索 "<论文标题> SRA PRJNA raw data accession"
3. 联网检索 也找不到 → NOT_FEASIBLE，停止
4. 验证 accession 可访问：
   - E-utilities esearch: db=sra&term=<accession>
   - 或 SRA Run Selector URL 检查
5. 统计 Run 数量、测序平台、单端/双端、读长
```

**判定**：
- FASTQ 可访问 + 平台/读长匹配论文 → 继续 Level 2
- FASTQ 不可访问（需要申请、未公开）→ **NOT_FEASIBLE**

---

### Level 2：元数据文件发现

**目标**：找到所有可能包含分组信息的元数据候选文件。

#### 2.1 入口分支：能否使用 SRA 通路？

```
检查是否可用 SRA 通路:
  ├── 已知 BioProject accession（从 paper_meta.yaml 或 Level 1 获得）
  │     → 搜索清单从优先级 1 开始（完整清单）
  │
  ├── 已知 SRR accession（从用户 FASTQ 文件名提取，但无 BioProject）
  │     → 反向查询 BioProject: esearch db=sra&term=<SRR>
  │     → 成功 → 从优先级 1 开始
  │     → 失败 → 从优先级 3 开始
  │
  └── 无任何 SRA accession（用户 FASTQ 文件名不含 SRR）
        → 无法使用 SRA Run Table / BioSample / ENA
        → 搜索清单从优先级 3 开始（期刊补充材料）
```

#### 2.2 搜索清单（按优先级）

| 优先级 | 来源 | 获取方式 | 需要 accession? |
|--------|------|---------|:---:|
| 1 | SRA Run Table | SRA Run Selector → "Download Metadata" → CSV（<2MB） | 是 |
| 2 | NCBI BioSample | 抽取 20-30 个样本，efetch XML 查看 Attributes | 是 |
| 3 | 期刊补充材料 | 尝试直接 URL 下载 DataSheet.xlsx / .csv | 否 |
| 4 | ENA 元数据 | ENA Browser API | 是 |
| 5 | figshare / zenodo / dryad | 联网检索 "<论文标题> supplementary data" | 否 |
| 6 | GitHub | 联网检索 "<BioProject or 论文标题> metadata" | 否 |
| 7 | 通用搜索引擎 | 联网检索 "<论文标题> clinical metadata sample table" | 否 |

**对每个候选项记录**：URL、格式（CSV/TSV/XLSX/PDF/XML）、大小、是否可机读。PDF 格式的表格标记为低可靠性（需要 OCR）。

---

### Level 3：下载元数据 + 提取分组标签（核心）

**这是整个 data-validator 的灵魂。必须实际下载、解析、提取分组信息。**

#### 3.1 下载

对 Level 2 中找到的每个可机读文件：
- **SRA Run Table** → `curl -o 02_data_check/metadata_raw/SraRunTable.csv` （< 2MB）
- **BioSample XML** → `curl "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=biosample&id=..."` （抽样 20-30 个）
- **补充 XLSX** → `curl -o 02_data_check/metadata_raw/supplementary.xlsx`
- **figshare CSV** → `curl -o 02_data_check/metadata_raw/figshare.csv`

#### 3.2 解析每个文件，查找分组信息

对每个下载的文件，回答以下问题：

```
□ 文件能否正常解析？（CSV reader / Excel reader / XML parser）
□ 有哪些列？                            ← 列出所有列名
□ 是否存在分组相关列？                   ← 搜索列名关键词（大小写不敏感）
    必查关键词:
      "diagnosis", "disease", "group", "condition", "case", "control",
      "health", "status", "phenotype", "cohort", "category", "class",
      "outcome", "treatment", "arm", "donor_status", "disease_state",
      "host_disease", "host_health_state", "host_phenotype",
      "subject_status", "clinical_group", "patient_type"
□ 如果 BioSample <Title> 有线索 → 记录（如 "DBS", "Duodopa"）
□ 如果 Library Name / Sample Name 有编码 → 尝试解码
□ 如果 Sample Title / Description 有线索 → 提取
□ 分组列存在 → 列出唯一值及每组的样本数
□ 分组列不存在 → 是否有列可用作代理？（需要人工确认）
```

#### 3.3 分组提取策略（自动尝试）

```
策略 A — 标准 BioSample 属性:
  host_disease / host_health_state — 来自 MIMARKS 包
  如果存在且值明确（如 "Parkinson's disease", "healthy", "control"）→ 采纳

策略 B — BioSample Title 字段:
  如 Lubomski 2022: Title="DBS" → DAT; Title="Longitudinal" → 不详
  部分可识别比完全未知好

策略 C — 自定义属性模式匹配:
  查看 BioSample <Attributes> 中的所有 attribute_name
  寻找 disease/health/condition/status 等关键词

策略 D — 补充材料表:
  读取下载的 XLSX/CSV
  查找 sample-level 分组列
  尝试与 Run Table 通过 Sample Name / Run accession join

策略 E — 联网检索:
  搜索 "<BioProject accession> host disease metadata"
  搜索 "<论文标题> supplementary table 1 patient characteristics"

策略 F — 论文 Methods 段落:
  检查 Methods > Subject recruitment 中对样本命名的描述
  有时能从 "PD patients were labeled as..." 中获得线索
```

#### 3.4 提取结果

| 结果 | 判定 |
|------|------|
| 成功提取全部样本分组 | ✅ 生成 `extracted_labels.tsv`，字段: sample_id + run_accession + group + covariates... |
| 部分提取（如只有 DAT 组明确） | ⚠️ 标记已提取和未提取的样本数 |
| 完全无法提取 | ❌ 标记 `group_labels_missing`，记录尝试过的所有策略 |

---

### Level 4：数据量与论文匹配度

**常见陷阱：作者上传了全队列数据，但论文只用了其子集。**

```
检查 1 — 样本数量比对:
  SRA 样本数: ____
  论文声称样本数: ____
  偏差: ____%
  
  偏差 ≤ 20% → OK
  偏差 20-50% → WARNING
  偏差 > 50% → SEVERE

检查 2 — 子集识别（当 SRA 有额外数据时）:
  □ 元数据中是否有字段可筛选出论文使用的子集？
     - time 列是否包含了论文描述的时点？
     - Library Name 中是否有 cohort 标识？
     - Sample Name 是否有纳入/排除标记？
  □ 如果无法找到筛选字段 → 标记 "AUTHOR_OVER_UPLOAD"
     → 即使有分组标签也无法确定哪些样本属于论文
     → 判定至少为 PARTIALLY_FEASIBLE

检查 3 — 技术参数比对:
  测序平台: 论文 ____ vs SRA ____
  读长:     论文 ____ vs SRA ____
  区域 (16S): 论文 V3-V4 vs 实际 ____
  单/双端:   论文 PE vs 实际 ____
```

---

### Level 5：样本可映射性 + sample_mapping.tsv 生成

```
核心问题：metadata 中的样本名 ↔ FASTQ 文件名能否一一对应？

必须写出 sample_mapping.tsv，格式：

  run_accession    sample_name      group
  SRR18063824      PD_patient_01    PD
  SRR18063825      PD_patient_02    PD
  SRR18063826      HC_control_01    HC

映射优先级：
  1. SRR 号同时出现在 FASTQ 文件名和 metadata 中 → 直接用 SRR 号
  2. Metadata 有 run_accession 列 → 用 run_accession 作为 bridge
  3. Metadata 的 sample_id 和 FASTQ 文件名前缀一致 → 直接用 sample_id
  4. 需要 SraRunTable 做 bridge（Run → Sample Name 映射）→ 写映射表

映射验证：
  □ 每个 metadata 中的样本能找到对应的 FASTQ 文件吗？
  □ 每个 FASTQ 文件能找到 metadata 中的样本吗？
  □ 映射率: ____%（应 > 90%）
  □ 未映射的样本: [列出]

如果映射率 < 90% → 标记映射失败原因，判定 PARTIALLY_FEASIBLE

sample_mapping.tsv 是后续 pipeline 的入口文件，template-generator 用它生成 samples.txt。
```

---

## 三、可行性判定

```
FEASIBLE:
  ✅ FASTQ 可获取（或用户已提供）
  ✅ 分组标签已提取并验证
  ✅ 数据量与论文匹配，或可通过元数据筛选子集
  ✅ 样本可映射（sample_mapping.tsv 生成成功）
  ✅ sample_mapping.tsv 已写入 02_data_check/

PARTIALLY_FEASIBLE:
  ✅ FASTQ 可获取
  ❌ 分组标签无法提取
  或 ⚠️ 作者过度上传 + 无法识别子集
  或 ⚠️ 部分样本无法映射（映射率 < 90%）
  → 可执行: QC, 分类注释, α/β 多样性, 功能预测
  → 不可执行: 差异丰度, ML, 网络（需要分组标签）
  → 如用户提供本地元数据 → 可升级为 FEASIBLE

NOT_FEASIBLE:
  ❌ FASTQ 完全不可获取（且用户未提供）
  或 ❌ Level 3 全策略失败 + Level 4 子集不可识别
  → 直接跳 report-analyzer
```

---

## 四、完整搜索链路

### 4.0 总体流程

```
┌─────────────────────────────────────────────────────────────────┐
│  阶段 A: 获取 accession（连接论文与数据的唯一桥梁）                │
│    paper_meta.yaml → NOT_FOUND? → 联网检索 → 仍无 → NOT_FEASIBLE │
├─────────────────────────────────────────────────────────────────┤
│  阶段 B: 并行搜索（accession 在手后同时进行）                      │
│                                                                   │
│  数据侧 ─────────────────────── 元数据侧                          │
│  B1: E-utilities 验证 FASTQ     B4: 下载 SRA Run Table (CSV)     │
│  B2: 确认平台/读长/单双端       B5: 抽样 BioSample XML           │
│  B3: 记录下载参数               B6: 期刊补充材料 / figshare      │
│       ↓                              ↓                           │
│  产出: FASTQ 可用 + 下载URL     B7: 解析提取分组标签              │
│       ↓                              ↓                           │
│       └────→ 问用户授权下载 ──→ 产出: sample_mapping.tsv          │
│                 ↓                              ↓                  │
│          data-downloader 下载          template-generator 使用    │
└─────────────────────────────────────────────────────────────────┘
```

### 4.1 阶段 A：定位 accession

```
输入: paper_meta.yaml 中的 bioproject_accession 字段

路径 1 — 已知 BioProject:
  bioproject_accession = "PRJNA123456"
  → 直接进入阶段 B

路径 2 — 已知 SRR 但无 BioProject:
  从用户 FASTQ 文件名提取 SRR accession（如 SRR18063824）
  → esearch db=sra&term=SRR18063824 → 反向查找 BioProject
  → 成功 → 补充 paper_meta.yaml → 进入阶段 B
  → 失败 → 降级为"无 accession"路径

路径 3 — NOT_FOUND:
  联网检索 1: "<论文标题> SRA BioProject PRJNA accession raw data"
  联网检索 2: "<论文标题> data availability sequencing data repository"
  联网检索 3: "<DOI> supplementary information data accession"
  → 找到 → 补充 paper_meta.yaml → 进入阶段 B
  → 全部找不到 → NOT_FEASIBLE（没有 accession 什么都做不了）
```

### 4.2 阶段 B：并行搜索

#### 4.2.1 数据侧（→ data-downloader）

```
1. E-utilities esearch db=sra&term=<BioProject>
   → 确认 Run 数量、库布局（SE/PE）、测序平台、读长
2. 检查 FASTQ 是否可公开下载:
   - SRA: prefetch + fastq-dump
   - ENA: FTP 直接下载（更快）
   - 需要申请/受限 → NOT_FEASIBLE
3. 记录下载参数到 data_status.yaml:
   - accession, run_count, platform, layout, read_length
   - 推荐下载方式（ENA FTP 优先 > SRA prefetch）
   → 移交给 data-downloader 执行实际下载
```

#### 4.2.2 元数据侧（→ template-generator）

按 Level 2.2 优先级表逐个搜索（唯一权威来源，此处仅概述流程）。每个候选找到后立即进入 Level 3 解析提取。SRA 通路可用时从优先级 1 开始，不可用时从优先级 3 开始。非 SRA 通路找到的补充材料需要在 Level 5 额外验证 sample_id 能否映射到用户 FASTQ 文件名。

### 4.3 与 data-downloader 的衔接

```
data-validator 产出:
  ├── data_status.yaml (含 accession + run 列表 + 平台/布局基本信息)
  └── sample_mapping.tsv (分组标签 + 样本名称映射)

data-downloader 读取:
  ├── data_status.yaml → 知道要下载哪个 BioProject、多少个 Run、PE/SE
  └── 自己处理下载方式（SRA Toolkit / ENA FTP / 直接 URL）
     — 包括环境创建、格式转换、断点续传等操作细节

用户授权流程:
  FEASIBLE + FASTQ 未本地存在 → "发现 N 个 Run 在 [SRA/ENA]，是否下载？"
  用户确认 → 编排器 调用 data-downloader
  用户拒绝 → 跳过下载，用户自行提供数据
```

---

## 五、输出文件

### data_feasibility_report.md

必须包含：五级检查结果、元数据文件列表及内容摘要、分组提取尝试及结果、逐步骤可行性、推荐行动。

### data_status.yaml

机器可读版本，关键字段：
- `action`: validate / validate_metadata
- `feasibility`: FEASIBLE / PARTIALLY_FEASIBLE / NOT_FEASIBLE
- `fastq_provided_by_user`: true/false
- `metadata_provided_by_user`: true/false
- `level_3_group_extraction.success`: true/false
- `level_3_group_extraction.extracted_groups`: {group_name: count}
- `level_4_volume_match.author_over_upload`: true/false
- `level_4_volume_match.subset_identifiable`: true/false
- `level_5_sample_mapping.mapping_rate`: 0-100
- `level_5_sample_mapping.unmapped_samples`: [...]
- `verdict.feasible_steps`: [...]
- `verdict.blocked_steps`: [...]
- `verdict.missing_critical`: [...]

# data-downloader 使用的下载基本信息（FEASIBLE 时必填）
- `accession`: BioProject / SRA accession（如 PRJNA123456）
- `run_count`: Run 总数
- `platform`: 测序平台（如 Illumina NovaSeq 6000）
- `layout`: SE / PE
- `read_length`: 读长（bp）
- `run_accessions`: [SRR18063824, SRR18063825, ...]

### sample_mapping.tsv

机器可读 TSV，template-generator 的直接输入：

```
run_accession	sample_name	group	[optional_covariates...]
```

- `run_accession`：SRR 号或 FASTQ 文件名前缀，用于定位 FASTQ 文件
- `sample_name`：论文中的样本命名，作为 pipeline 内部使用的样本 ID
- 如果两者相同（如都是用 SRR 号），两列值一致
- 如果有 covariates（age, sex, BMI），追加在后面列

---

## 七、返回协议

```json
{
  "skill": "data-validator",
  "action": "validate_metadata",
  "feasibility": "PARTIALLY_FEASIBLE",
  "fastq_provided": true,
  "metadata_provided": false,
  "fastq_available": true,
  "group_labels_extracted": false,
  "group_extraction_detail": "BioSample Title identifies 10 DAT patients; no PD/HC distinction in 458 existing-therapy samples",
  "author_over_upload": true,
  "subset_identifiable": false,
  "sample_mapping_rate": 100,
  "sample_mapping_unmapped": [],
  "feasible_steps": ["quality_control","taxonomic_profiling_16S","alpha_diversity","beta_diversity","functional_prediction_16S"],
  "blocked_steps": ["differential_abundance","machine_learning","network_analysis"],
  "missing_critical": ["PD_vs_HC_diagnosis_labels"],
  "strategies_tried": ["host_disease_attribute","biosample_title_pattern","sample_name_pattern","supplementary_table"],
  "next_action": "human_decision_required",
  "options": [
    "Contact authors for clinical metadata",
    "Run limited analysis (QC + diversity + PICRUSt2 only)",
    "Abandon and generate INCONCLUSIVE report"
  ]
}
```
