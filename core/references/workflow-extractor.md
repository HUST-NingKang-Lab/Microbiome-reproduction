# workflow-extractor


## 目录

- 职责
- 输入
- 输出
- 零、OCR 文本提取（所有论文的第一步，不可跳过）
- 一、阅读源选择（OCR 完成后执行）
- 二、Methods 完满度评估
- 三、步骤映射：AI 主导 + pool.yaml 约束
- 四、工具关系处理
- 五、Methods vs Results 不一致处理
- 六、推断规则：AI 灵活推断
- 七、step_details.yaml 完整 Schema
- 八、Biological Claims 提取
- 九、补充材料处理
- 十、Level 3 决策队列
- 十二、设计规范
- 配置文件参考
- extract_auto 返回协议

## 职责

从论文 PDF 中提取 canonical workflow 和 biological claims，生成可追溯的执行计划。这是复现流程的关键步骤；优先保证证据定位、参数准确和推断透明，同时按需读取材料，避免无关上下文。

两个 action：

- `extract`：交互模式（默认）。Level 3 问题询问用户，检测到补充材料引用提示用户，完整输出。
- `extract_auto`：自动模式（供 batch-surveyor 调用）。Level 3 问题 AI 自动选择推荐答案并记录为 `AUTO_RESOLVED`，补充材料未提供时标记 `SUPPLEMENTARY_UNAVAILABLE`，不弹窗、不停顿、不询问用户。返回精简 JSON 而非完整文件写入。

## 输入

- `pdf_path`：论文 PDF 绝对路径（通过 args 传入）
- `workdir`：工作目录绝对路径（通过 args 传入）
- 可选 `supplementary_pdf_path`：补充材料 PDF 路径

## 输出

```
01_interpretation/
├── claims.md                  # 论文 biological claims（CORE + SUPPORTING）
├── workflow_graph.md          # canonical workflow DAG（人类可读）
├── step_details.yaml          # 每步详情（工具、版本、参数、数据库、置信度）
├── level3_queue.md            # Level 3 决策问题队列
├── methods_completeness.md    # Methods 完满度评估（Gap 清单 + Specification Tier + Clarity 摘要）
└── writing_clarity.tsv        # Writing Clarity 机器可读数据（跨论文统计分析用）
```

同时写入 `paper_meta.yaml`（全局元数据）。

---

## 零、OCR 文本提取（所有论文的第一步，不可跳过）

### 0.1 执行时机

**在任何论文分析开始之前，必须首先执行 OCR 文本提取。** 这是 pipeline 的强制第一步。

### 0.2 执行流程

```
1. 尝试 Read PDF 全文（使用 Read 工具）
   → 如果 PDF 文本可提取 → 直接进入三遍阅读（跳过 OCR）
   → 如果 PDF 为扫描版（所有页面均显示 "[Unsupported Image]" 或文字无法提取）
      → 执行 OCR 流水线

2. OCR 流水线（扫描版 PDF）:
   Step 1: pdftoppm -png -r 300 <pdf_path> <workdir>/pages/page
   Step 2: for each page-*.png: conda run -n env_tesseract tesseract <png> <png_base> -l eng
   Step 3: cat page-*.txt > "<paper_title>.txt"
   → 将 OCR 生成的 txt 作为文本源，进入三遍阅读

3. OCR 输出质量验证:
   - 检查生成的 txt 行数 > 500 行（基本质量阈值）
   - 检查含有可识别的 Methods/Results 等章节标题
   - 如果 OCR 输出不足（<100 行或完全乱码） → UNPROCESSABLE

4. UNPROCESSABLE 处理:
   - 生成 paper_meta.yaml，status=UNPROCESSABLE
   - 记录失败原因
   - 通知用户提供可读版本的 PDF
```

### 0.3 所需环境

- **env_tesseract**：`conda create -n env_tesseract -c conda-forge tesseract -y`
- **pdftoppm**：系统工具（poppler-utils），需预装在系统中
- 两者在 pipeline 开始前由 env-manager 检测

### 0.4 输出文件

```
workdir/
├── pages/                   # PNG 页面（临时，OCR 后可删除）
│   ├── page-01.png
│   ├── page-01.txt
│   └── ...
└── <paper_title>.txt        # 合并后的完整 OCR 文本
```

---

## 一、阅读源选择（OCR 完成后执行）

### 1.0 源文件选择策略

**核心原则：PDF 是唯一权威来源。OCR 文本用作 AI 阅读理解的内容载体。**

```
1. PDF 文本可直接提取 → 直接使用 PDF（source=PDF_TEXT）
2. PDF 为扫描版 → 使用 0.2 OCR 流水线提取的 txt 文件（source=OCR_TXT）
3. OCR 失败 → UNPROCESSABLE
```

### 1.1 第一遍：结构扫描

**目的**：快速建立论文全局认知。

**输入**：PDF 全文（优先）或 TXT 文本（PDF 不可读时的备用方案）
**输出**：
- 论文类型（16S / SMG / multi_omics / metabolomics / other）
- 宿主/环境类型（human / mouse / rat / soil / marine / ...）
- 样本量、测序平台、单端/双端
- 章节结构（Methods 有哪些子章节，Results 有哪些子章节，是否有补充材料引用）
- BioProject / SRA / GEO / ENA accession（从 Data Availability 段提取）
- 初始 `paper_meta.yaml` 骨架

**执行方式**：
- 先读 Abstract 获取概况
- 扫描所有 section/subsection 标题
- 快速浏览每个 section 的开头段落
- 识别 Methods 中与数据分析相关的子章节
- 检查是否有 "Supplementary" / "Table S" / "Figure S" 等引用

### 1.2 第二遍：精准提取（Methods + Tables + Figure Legends）

**目的**：从 Methods 和相关材料中提取完整的分析工作流。

**输入**：Methods 全文、所有表格、图表注释
**输出**：
- `step_details.yaml` 初稿
- 工具列表（名称、版本、参数）
- 数据库列表（名称、版本、来源）
- `level3_queue.md` 初稿

**阅读重点**：

1. **Methods 全文精读**
   - "DNA extraction" / "Library preparation" → 判断测序策略（可略过纯湿实验步骤）
   - "Bioinformatics analysis" / "Computational analysis" / "Data processing" 等子章节 → 逐句分析
   - 提取每个分析步骤的：工具名、版本号、非默认参数、数据库
   - 关注 "as previously described [42]" → 用 AI 知识补充（不追踪原文）

2. **表格精读**
   - 查找包含 "software" / "tool" / "version" / "database" 等关键词的表格
   - 这些表格通常是工具和版本的权威来源
   - PDF 工具难以解析的表格结构，由 AI 直接分析原始文本

3. **Figure Legends 精读**
   - 图表标题和注释中常出现分析方法和统计量
   - 如："PCoA of Bray-Curtis distances (PERMANOVA, P=0.02)"

### 1.3 第三遍：交叉验证 + Claims 提取（Results）

**目的**：验证工作流完整性，提取 biological claims，发现 Methods/Results 不一致。

**输入**：Results 全文 + 前两遍输出
**输出**：
- `claims.md`
- Methods/Results 冲突列表
- 置信度调整
- `level3_queue.md` 更新

**核对清单**：

1. **工具交叉验证**
   - Methods 提到的每个工具 → 在 Results 中是否有使用痕迹？
   - Results 中出现的工具名 → Methods 里是否描述了？
   - 如果有不一致 → 按阶段分类处理（见第三节）

2. **Claims 提取**（详见第七节）
   - 每句有统计支持的发现 → 评估是否为 CORE 或 SUPPORTING claim
   - 负向结果（null result）同样是重要 claim

### 1.4 数据类型判定

在第一遍结构扫描后，必须确定 `data_type`，取值必须是以下之一：

| data_type | 含义 | 典型特征 |
|-----------|------|---------|
| `16S` | 16S rRNA 扩增子测序 | V3-V4/V4 区域，OTU/ASV, QIIME/mothur/DADA2 |
| `SMG` | 鸟枪法宏基因组/宏转录组 | 全基因组/全转录组测序, MetaPhlAn/Kraken2/HUMAnN, assembly |
| `multi_omics` | 多组学 | 微生物组 + 代谢组/蛋白质组/免疫/MRI 等多层数据 |
| `metabolomics` | 纯代谢组 | 仅有代谢物检测，无测序数据 |
| `other` | 非标准微生物组 | MR(Mendelian Randomization)/GWAS/遗传学/文献综述/纯计算 |

**重要**：
- 必须严格按照论文的实际方法分类。不要因为论文标题含有 "microbiome" 就默认为 SMG。
- **宏转录组（metatranscriptomics）归类为 SMG**：其分析 pipeline（QC→去宿主/去 rRNA→物种注释→多样性→差异分析→功能注释）与 SMG 高度一致，使用相同的工具链（MetaPhlAn/HUMAnN/vegan 等），从复现角度看无本质区别。

### 1.5 非微生物组论文处理

如果论文不包含微生物组测序数据（如纯 MR 研究、GWAS、遗传相关性分析）：

```
1. data_type 标记为 "other"
2. paper_meta.yaml 中 canonical_steps 仍然列出论文的分析步骤
3. 在 claims.md 中正常提取 claims
4. 在 level3_queue.md 中注明：
   "该论文不包含微生物组测序数据，属于 [MR/GWAS/遗传学] 研究。当前 skill 的核心管道无法复现此类分析。如需复现，请确认是否有可用的微生物组测序数据。"
5. 后续模块 (env-manager, template-generator) 会对 "other" 类型的步骤做特殊处理
```

### 1.6 步骤原因 (reason) 必须写论文具体内容

每个 canonical step 的 `reason` 字段**必须包含论文的具体信息**，禁止使用泛化模板。

```
✅ 好的 reason:
   "Trimmomatic v0.39 used for adapter trimming and quality filtering (Methods 2.3)"
   "MetaPhlAn 4.0 used for taxonomic profiling with default parameters"
   "Human gut metagenomics requires host DNA removal — paper did not describe this step (INFERRED)"

❌ 坏的 reason (泛化模板，禁止):
   "Raw sequencing data requires quality filtering"
   "Taxonomic profiling assigns microbial identities"
   "Alpha diversity measures within-sample microbial diversity"
```

### 1.7 Data Availability 提取：BioProject / SRA accession

**这是连接论文与原始数据的唯一桥梁。不可跳过。**

#### 1.7.1 提取策略

```
1. 定位正文 Data Availability / Data Accessibility / Data Deposition 段落
   → 查找 accession 模式:
     BioProject: PRJNA[0-9]+
     SRA:        SRP[0-9]+ / SRX[0-9]+ / SRR[0-9]+
     GEO:        GSE[0-9]+
     ENA:        PRJEB[0-9]+ / ERP[0-9]+
     DDBJ:       PRJDB[0-9]+
     CNGB:       CNP[0-9]+ / CNA[0-9]+

2. 正文找到 → 记录 accession → 写入 paper_meta.yaml → 结束

3. 正文未找到 → 检查用户是否提供了补充材料 PDF
   ├── 有补充材料 → 搜索补充材料中的 Data Availability 段
   │                → 找到 → 记录 → 写入 paper_meta.yaml → 结束
   │                → 没找到 → 继续步骤 4
   └── 无补充材料 → 继续步骤 4

4. 正文和补充材料都没找到 → paper_meta.yaml 中写:
   bioproject_accession: "NOT_FOUND"
   → data-validator 阶段会用 联网检索 兜底
```

#### 1.7.2 提取优先级

当多个 accession 同时出现时，优先采用：

| 优先级 | Accession 类型 | 原因 |
|--------|---------------|------|
| 1 | BioProject (PRJNA) | 一个 accession 覆盖所有 Run，SRA Run Selector 直接可用 |
| 2 | SRA Study (SRP) | 等同于 BioProject，可直接查询 |
| 3 | GEO (GSE) | 偏重基因表达，但部分微生物组研究用 GEO 存数据 |
| 4 | ENA (PRJEB) | 欧洲镜像，与 BioProject 等价 |
| 5 | 单个 SRR/SRX | 需反向查找所属 BioProject，多一步 |

#### 1.7.3 无 accession 时的处理

```
如果正文和补充材料都没有找到任何 accession:
  → paper_meta.yaml 写入 bioproject_accession: "NOT_FOUND"
  → data-validator 会触发 联网检索 兜底
  → 联网检索 也找不到 → NOT_FEASIBLE
```

#### 1.7.4 特殊说明

- **某些论文引用 GEO 但实际数据在 SRA**：GEO 用于表达矩阵，SRA 存原始测序数据。优先用 SRA/BioProject 下载 FASTQ。
- **多个 BioProject**：部分多队列研究可能分开存。全部记录，用 `;` 分隔。
- **需要申请/受限访问**：如 dbGaP (phs)、EGA (EGAS)。在 accession 后标注 `[RESTRICTED]`，data-validator 会判定 NOT_FEASIBLE。

---

## 二、Methods 完满度评估

### 2.0 设计理念

**这不是打分系统。** 不使用数字分数或百分比，因为：
- 两个 MINOR gap 的影响远小于一个 CRITICAL gap，不能相加减
- 步骤多的论文天然有更多"机会"产生 gap，计数不公平
- gap 的真实影响在运行前无法量化

替代方案：三级结构——**Gap 类型 × 严重级别 → Specification Tier**。直接告诉用户这篇论文的 Methods 写到什么程度，每个 gap 是什么性质。

评估结果写入 `01_interpretation/methods_completeness.md`，**不参与后续执行**，仅供用户参考。

### 2.1 Gap 类型

AI 在三遍阅读过程中，对每个 canonical step 检查以下 gap 类型：

| Gap 类型 | 含义 | 检测信号 |
|----------|------|---------|
| `MISSING_STEP` | Results/Figures 明显做了某步，Methods 完全没提 | Figure 有 PCoA 但 Methods 无 "beta diversity" 段落；Results 有 rarefaction curve 但 Methods 无 rarefy 描述 |
| `UNNAMED_TOOL` | 提到做了某步，没说用什么工具 | "we performed quality filtering" — 未指定 fastp/trimmomatic |
| `CUSTOM_CODE` | 使用了自研/内部脚本，无公开代码 | "custom Perl script"、"in-house pipeline"、"as previously described [42]" 且无法追踪 |
| `CONTRADICTORY` | Methods 内部或 Methods↔Results 矛盾 | Methods 说 "reads trimmed to 100bp"，Results 表格写 150bp；Methods 写 PE 但 Results 表头写 SE |
| `UNVERSIONED` | 工具名写了，缺版本号 | "we used fastp" — 未写 0.23.4 |
| `UNSPECIFIED_DB` | 提到参考数据库但无法确定版本 | "aligned to KEGG" — 未说明 KEGG release 版本 |
| `UNSPECIFIED_PARAM` | 工具和版本写了，关键参数缺失/模糊 | "trimmed reads" 但无 trim 长度/阈值；"default parameters were used" 但业内无统一默认值 |
| `BOUNDARY_UNCLEAR` | 分析边界模糊，上游依赖未明确 | "aligned to the 11.4M gene catalog from [ref]" — 该基因目录的构建方式未说明；是否需要复现基因目录本身？ |

**补充检查**（三遍阅读最后执行）：

```
1. 代码可用性检查（强制搜索）：
   → 联网检索 "<论文标题> github code"（即使正文未提及也搜）
   → Code Availability / Data Availability 段落是否提到了 GitHub repo？
   如果找到（正文声明或 联网检索 发现）:
     → 记录 repo URL
     → 浏览 README、脚本文件名、关键参数行
     → 将 repo 内容纳入 Clarity Assessment 的 4 要素检查
     → 即使正文没写版本号，如果 GitHub 脚本里有 conda install xxx=1.2.3 也算"有版本"
   如果声称 "available upon request" → 标记为 INFO gap
   如果什么都没找到 → 标记为 INFO gap

2. 补充材料引用检查：
   正文是否引用了补充表格/附录中有方法细节？
   如 "detailed parameters are provided in Supplementary Table S2"
   → 记录为潜在的信息源，提醒用户提供补充材料
```

### 2.2 严重级别判定

| 严重级别 | 判定条件 | 涵盖的 Gap 类型 |
|----------|---------|---------------|
| **CRITICAL** | 阻断工具选择或流程重建 | `MISSING_STEP`, `UNNAMED_TOOL`, `CUSTOM_CODE`, `CONTRADICTORY` |
| **MODERATE** | 工具已知但版本/数据库/参数缺失，可能影响精确复现 | `UNVERSIONED`, `UNSPECIFIED_DB`, `BOUNDARY_UNCLEAR` |
| **MINOR** | 小歧义，不影响主要复现 | `UNSPECIFIED_PARAM`（影响小的参数） |
| **INFO** | 不影响复现但值得注意的信息 | `CODE_AVAILABLE`（正面，有公开代码），GitHub 仓库空/不完整 |

### 2.3 Specification Tier

综合所有 gap 的严重级别和数量，判定论文 Methods 的完满度：

```
FULLY_SPECIFIED:
  - 零个 CRITICAL gap
  - 零个 MODERATE gap
  → 工具、版本、关键参数全部写明
  → 不需要 Level 3 决策，可直接生成脚本

MOSTLY_SPECIFIED:
  - 零个 CRITICAL gap
  - 1-3 个独立的 MODERATE gap
  → 工具都命名了，部分版本号或数据库版本缺失
  → 少量 Level 3 问题

PARTIALLY_SPECIFIED:
  - 1-3 个 CRITICAL gap，或 ≥4 个 MODERATE gap
  → 部分工具未命名，或版本大面积缺失
  → 需要较多 Level 3 决策

MINIMALLY_SPECIFIED:
  - ≥4 个 CRITICAL gap
  → 工作流中有多个步骤只有模糊描述，或无任何分析细节
  → 几乎无法自动复现
```

**注意**：MINOR 和 INFO 不参与 Tier 判定。一个 `UNSPECIFIED_PARAM` 即使有多个也不应该把 MOSTLY 降级到 PARTIALLY。

**代码仓库的升级效应**：如果论文提供了完整的公开代码仓库（且可通过 联网检索 确认存在并有内容），可以降低 Tier：
- 有代码仓库 + 原本 PARTIALLY_SPECIFIED → 升级为 MOSTLY_SPECIFIED（代码填补了工具/参数 gap）
- 声称有代码但仓库空 → 标记 `INFO` gap，不升级

### 2.4 输出文件：methods_completeness.md

```markdown
# Methods Completeness Assessment — <paper_title>

## Overall Specification Tier: MOSTLY_SPECIFIED

**Summary**: 论文 Methods 总体完整。所有分析步骤的工具名都明确给出，2 个工具缺版本号，1 个参数描述模糊。无 CRITICAL gap。

## Gap Inventory

### CRITICAL
*None*

### MODERATE

| ID | Step | Gap Type | Detail | Source | Resolution |
|----|------|----------|--------|--------|------------|
| G1 | quality_control | UNVERSIONED | 论文写 "we used fastp" 但未注明版本 | Methods 2.3 | → 触发 Level 3 Q1 |
| G2 | taxonomic_profiling | UNSPECIFIED_DB | "aligned to mOTU reference" 未说明 mOTU 版本 | Methods 2.5 | → 触发 Level 3 Q2 |

### MINOR

| ID | Step | Gap Type | Detail | Source |
|----|------|----------|--------|--------|
| G3 | alpha_diversity | UNSPECIFIED_PARAM | "Shannon index was calculated" — 未说明是否 rarefied | Methods 2.7 |

### INFO

| ID | Note |
|----|------|
| I1 | Code Availability: 论文声明 "code available at https://github.com/xxx" — repo 存在且有内容 |

## Gap Detection Map

Each gap was detected during one of the three reading passes:

| Pass | Gaps Detected |
|------|--------------|
| 1st (structure scan) | — |
| 2nd (Methods extraction) | G1, G2, G3 |
| 3rd (cross-validation) | — |

## Tier Justification

- CRITICAL gaps: 0 → OK
- MODERATE gaps: 2 (G1, G2) → within MOSTLY_SPECIFIED range (≤3)
- → **MOSTLY_SPECIFIED**

## Writing Clarity Assessment

### Per-Step Grades

| Step | Tool | Version | Parameters | DB | Grade | Key Gaps |
|------|:----:|:-------:|:----------:|:--:|:-----:|----------|
| quality_control | ✓ | ✓ | ✓ | N/A | **A** | — |
| host_decontamination | ✓ | ✓ | ✗ | ✗ | **B** | 参数+DB 未指定 |
| taxonomic_profiling | ✓ | ✗ | ✓ | ✗ | **C** | 版本+DB 未写 |
| differential_abundance | ✗ | ✗ | ✗ | ✗ | **D** | 工具未命名 |
| functional_prediction | — | — | — | — | **F** | Methods 未描述 |

### Distribution

```
A: 6/10   B: 1/10   C: 1/10   D: 1/10   F: 1/10
```

### Assessment

[AI 对整体写作质量的评语，聚焦在可操作性上]

### Data Sources

| Source | Contributed to Clarity |
|--------|----------------------|
| Paper Methods | 7 steps |
| GitHub repo | 2 steps (host_decontamination, machine_learning) |
| Supplementary tables | 0 (not provided) |

## Impact on Level 3

G1 and G2 trigger Level 3 questions for tool version and database version selection.
```

### 2.5 特殊场景处理

**没有分析细节的论文**：
```
如果 Methods 中完全没有生物信息学分析段落（如纯湿实验、纯临床统计）：
  → data_type = "other"
  → Specification Tier = MINIMALLY_SPECIFIED
  → Gap Inventory 中注明 "No bioinformatics analysis described"
  → 不阻止流程继续，但提醒用户
```

**所有步骤都是 NOT_IN_POOL 的论文**：
```
如果论文的分析步骤使用了 pool.yaml 中没有的工具/方法：
  → 仍然评估 Methods 完满度（评估维度不变）
  → 但在 Gap Inventory 中为每个 NOT_IN_POOL 步骤标记 "tool not in pool"
  → 这不是 Methods 的 gap，而是 pool 覆盖范围的 gap
  → 不参与 Tier 计算
```

---

### 2.6 Writing Clarity Assessment

#### 目标

评估论文 Methods 的**可操作性**——拿到这篇论文及作者公开的所有资料（正文、补充材料、GitHub），一个合格的生信人员能不能不联系作者就知道每一步怎么做。

**只评价作者的写作质量，不评价时间因素**：
- 属于此评估：工具名写了吗、版本号写了吗、参数写了吗、步骤完整吗
- 不属于此评估：数据库退役、软件版本不可获取（这些是 env-manager 发现的，时间因素）

#### 信息边界

信息源不限位置，只要作者提供的资料里有就算：

| 信息来源 | 纳入方式 |
|---------|---------|
| 论文正文 | 三遍阅读中提取 |
| STAR Methods / 方法表 | 三遍阅读中提取 |
| 补充材料 | 如果用户提供了 supplementary PDF |
| GitHub 仓库 | 补充检查时 联网检索 主动搜索（2.1 节已执行） |
| Data Availability 段落 | 三遍阅读中提取 |

**重要**：GitHub 仓库脚本里的 `conda install fastp=0.23.4` 算"工具+版本都写了"——信息出现在哪里不重要，有没有才重要。

#### 4 要素检查

对每个 canonical step，检查以下 4 个要素：

| # | 要素 | 含义 | 示例 |
|---|------|------|------|
| 1 | **工具身份** | 知道用的是什么工具/软件/包 | fastp / MetaPhlAn / vegan |
| 2 | **工具版本** | 知道工具的版本号 | fastp 0.23.4 / MetaPhlAn 4.0 |
| 3 | **关键参数** | 非默认参数是否描述 | min_quality=20, prevalence=10% |
| 4 | **参考数据库** | 数据库及版本是否说明（有数据库依赖时适用） | SILVA 138, KEGG Release 102 |

**要素检查规则**：
- 要素 4（数据库）仅在该步骤有数据库依赖时检查。无数据库依赖的步骤（如 alpha_diversity）跳过此项，标注 N/A
- 要素 3（关键参数）的阈值：非默认参数才需要写。如果论文说 "default parameters were used" → 视为写了（作者明确声明使用默认值）
- 如果工具本身没有版本号概念（如一些 R 包的函数如 `vegan::diversity`），版本要素标注 N/A
- **GitHub 脚本中的命令行参数和版本号等同于正文描述**——效果完全一样

#### Step 级判定

| 等级 | 含义 | 条件 |
|------|------|------|
| **A — 完全可操作** | 照着做就行，不需要猜测任何东西 | 适用要素全齐 |
| **B — 基本可操作** | 知道工具和版本，参数或数据库部分缺失 | 工具身份 + 版本 ✓，其他有缺失 |
| **C — 勉强可操作** | 知道用什么工具，不知道版本 | 工具身份 ✓，版本 ✗ |
| **D — 几乎不可操作** | 大概知道做了什么分析，不知道用什么工具 | 工具身份 ✗ |
| **F — 缺失** | Results/Figures 明显做了此分析，Methods 完全没提 | MISSING_STEP |

**N/A**：该步骤不需要此要素时标注不适用（如无数据库依赖 → 数据库要素 N/A）。

**判定示例**：

| Step | 工具身份 | 版本 | 参数 | 数据库 | 等级 |
|------|:---:|:---:|:---:|:---:|:---:|
| quality_control | fastp ✓ | 0.23.4 ✓ | --qualified_quality_phred 20 ✓ | N/A | **A** |
| taxonomic_profiling | MetaPhlAn ✓ | ✗ | "default parameters" ✓ | mpa_latest ✗ | **C** |
| host_decontamination | Bowtie2 ✓ | 2.5.4 ✓ | ✗ | GRCh38 ✗ | **B** |
| differential_abundance | ✗（只知道做了差异分析） | ✗ | ✗ | N/A | **D** |
| functional_prediction | — | — | — | — | **F** (MISSING_STEP) |

#### 论文级分布汇总

**不做加权总分**。每个步骤的等级由最差的那个要素决定（要素中有关键缺失就行），论文级别展示分布：

```
Writing Clarity Distribution:
  A: 5/10   B: 2/10   C: 2/10   D: 0/10   F: 1/10
```

这样的分布比一个抽象总分更有信息量：
- A 多 = 作者写得很清楚
- C+D+F 多 = 复现需要大量推测
- F 存在 = 有步骤 Methods 完全没提到

#### 与 Gap Inventory 和 Specification Tier 的关系

| 评估 | 用途 | 面向 |
|------|------|------|
| **Gap Inventory** | 驱动 Level 3 决策，标记具体缺失内容 | pipeline 内部 |
| **Specification Tier** | 判定 Methods 完满度，决定需要多少 Level 3 问题 | pipeline 内部 |
| **Writing Clarity** | 评价作者写作质量，积累后可跨论文/跨期刊对比 | 外部分析 |

三者共享相同数据源（Gap 检测结果），不同视角呈现。

#### 输出

1. **`methods_completeness.md`** — 包含 Writing Clarity 摘要章节
2. **`step_details.yaml`** — 每步 flags 增加 `clarity_grade` 字段
3. **`writing_clarity.tsv`** — 独立机器可读文件，用于跨论文统计分析

**`writing_clarity.tsv` 格式**（TSV，一步一行）：

```
journal	step	canonical_name	tool_identity	tool_version	parameters	database	grade	data_sources
Cell	quality_control	quality_control	TRUE	TRUE	TRUE	NA	A	paper
Cell	host_decontamination	host_decontamination	TRUE	TRUE	FALSE	FALSE	B	github
Cell	taxonomic_profiling_SMG	taxonomic_profiling	TRUE	FALSE	TRUE	FALSE	C	paper
Cell	differential_abundance	differential_abundance	FALSE	FALSE	FALSE	NA	D	paper
Cell	functional_prediction_16S	functional_prediction	FALSE	FALSE	FALSE	FALSE	F	
```

**字段说明**：

| 字段 | 说明 |
|------|------|
| `journal` | 期刊名称，从 `paper_meta.yaml` 或 PDF 元数据获取 |
| `step` | step_id（如 `quality_control`） |
| `canonical_name` | pool.yaml 中的 canonical step 名称 |
| `tool_identity` | TRUE = 写了工具名，FALSE = 没写 |
| `tool_version` | TRUE = 写了版本，FALSE = 没写，NA = 该工具无版本概念 |
| `parameters` | TRUE = 非默认参数写明了（或明确声明使用默认值），FALSE = 缺参数 |
| `database` | TRUE = 数据库+版本写明了，FALSE = 缺数据库信息，NA = 无数据库依赖 |
| `grade` | A / B / C / D / F |
| `data_sources` | 信息主要来源：`paper` / `github` / `supplementary` / 空（完全没找到信息） |

**journal 字段获取**：
- 优先从 PDF 的期刊元数据提取
- 如果没有期刊元数据 → 写 `unknown`
- 该字段在文件头（首列），每行一致

**statistical usage**：
```bash
# 按期刊统计 A/B/C/D/F 分布
cat */writing_clarity.tsv | awk '{print $1,$8}' | sort | uniq -c | ...

# 按 canonical step 统计
awk '{print $3,$8}' */writing_clarity.tsv | sort | uniq -c | ...
```

---

## 三、步骤映射：AI 主导 + pool.yaml 约束

**核心原则：AI 根据论文上下文语义理解判断每个分析步骤对应的 canonical step，但 canonical_name 必须从 pool.yaml 的 tools section 中选取。**

### 3.0 canonical_name 取值规则（强制）

```
canonical_name 必须等于 pool.yaml tools section 中存在的 key。

pool.yaml 中可用的 canonical step key:
  quality_control, host_decontamination,
  taxonomic_profiling_16S, taxonomic_profiling_SMG,
  functional_profiling, functional_prediction_16S,
  metagenomic_assembly, gene_prediction, gene_clustering, gene_annotation,
  alpha_diversity, beta_diversity,
  differential_abundance, machine_learning,
  batch_correction, strain_profiling,
  network_analysis, multi_omics_integration,
  functional_enrichment

如果论文步骤无法匹配任何 pool key:
  → canonical_name 设为 NOT_IN_POOL
  → 在 reason 中说明该步骤的用途
  → 后续模块 会对 NOT_IN_POOL 做跳过处理

如果论文步骤可匹配多个 pool key (如既可能是 taxonomic_profiling_16S 又可能是 taxonomic_profiling_SMG):
  → 根据 data_type 选择正确的变体
  → 16S 数据 → taxonomic_profiling_16S
  → SMG 数据 → taxonomic_profiling_SMG
```

### 3.1 步骤归类原则：按数据变换，不按工具名

**核心原则：一个步骤 = 对数据的一次独立变换。** 判断标准不是"用了什么工具"，而是"数据从什么变成了什么"。

```
原始reads →(QC)→ 干净reads →(ASV推断/OTU聚类)→ feature表 →(物种注释)→ 物种丰度表 →(多样性)→ 多样性指数 →(差异分析)→ 显著taxa
```

**具体规则：**

1. **ASV/OTU 推断 ≠ 物种注释**：
   - DADA2, deblur, UNOISE, UPARSE 等做的是"序列去噪/去嵌合体/聚类"，数据从 reads 变成 ASV/OTU 表
   - QIIME2 feature-classifier, RDP Classifier, Kraken2, MetaPhlAn 做的是"给序列/ASV 分配分类标签"，数据从 ASV 表变成带物种注释的丰度表
   - 即使 DADA2 通过 QIIME2 插件调用，它仍然是 ASV 推断步骤，不是 Taxonomy 步骤
   - SILVA/GreenGenes 等数据库只服务于物种注释步骤，与 ASV 推断步骤无关

2. **平台工具按功能展开**：
   - QIIME2 / mothur 是平台，内部包含多个独立的数据变换
   - 论文描述 QIIME2 做了 DADA2 去噪 → 计为 ASV 推断步骤
   - 同一论文描述 QIIME2 做了物种分类 → 计为独立的 Taxonomy 步骤
   - 两个步骤的输入输出不同，要分开计数

3. **内部依赖不独立成步**：
   - 工具 A 内部调用工具 B 作为引擎 → B 不独立成步
   - MetaPhlAn 内部调用 Bowtie2 → Bowtie2 不单独计数
   - 判断信号：论文只说"用 MetaPhlAn"而没有单独描述 Bowtie2 的参数和输入输出

4. **通用判别流程**（适用于任何未知工具组合）：
   ```
   问自己三个问题:
     Q1: 这个工具对数据做了什么变换？（输入是什么，输出变成了什么？）
     Q2: 这个变换和上一步的变换是同一类操作还是不同类操作？
     Q3: 如果不同类，是否有独立的输入、独立的参数、独立的输出？
   
   如果 Q3 三个都是"是" → 独立成步
   如果 Q2 是"同一类" → 可以合并（如 FastQC+MultiQC 都是质量评估）
   如果该工具只是另一工具的内部引擎 → 不独立成步
   ```

### 3.3 工具名称仅作辅助

论文中使用的工具名称是映射的起点，但同一个工具可能对应不同用途：

```
"we used Bowtie2 to align reads to the human genome"       → host_decontamination
"MetaPhlAn uses Bowtie2 internally for marker alignment"   → 不单独列 step（内部依赖）
```

AI 需要区分**独立分析步骤**和**工具内部依赖**。

---

## 四、工具关系处理

### 4.1 分析阶段 vs 数据处理阶段

| 阶段类型 | 包含步骤 | 多工具策略 | 冲突策略 |
|----------|---------|-----------|---------|
| **数据处理** | quality_control, host_decontamination, taxonomic_profiling, functional_profiling, assembly, gene_prediction, gene_clustering, gene_annotation | **严格一对一**：每个 step 只选一个 primary tool | 出现多个工具 → Level 3 询问，AI 推荐 |
| **数据分析** | alpha_diversity, beta_diversity, differential_abundance, machine_learning, batch_correction, strain_profiling, multi_omics_integration | **可并行**：允许多个工具并列 | Methods/Results 不一致 → 都做，报告对比呈现 |

**原因**：数据处理阶段的输出是下游输入，不可分割；分析阶段消耗低（token 和时间），并行运行成本可控。

### 4.2 一工具对多步

同一个工具在不同上下文中承担不同 canonical step：

- Bowtie2 → host_decontamination（独立移除宿主 reads）或内部依赖（MetaPhlAn 调用）
- QIIME2 → 平台级工具，需展开为 quality_control + taxonomic_profiling_16S + alpha_diversity + beta_diversity
- MEGAHIT → 只能是 assembly，不会是其他

AI 根据**论文描述的上下文**和**pool.yaml 中的 tool_metadata**综合判断。

#### 4.2.1 平台级工具展开规则

平台级工具（如 QIIME2, mothur, metaWRAP）需要通过 AI 判断其内部功能对应哪些 canonical step，然后展开为多个独立 step。

```yaml
# pool.yaml 中 tool_metadata 示例
QIIME2:
  type: platform
  expands_to:
    - quality_control        # DADA2 / deblur
    - taxonomic_profiling_16S  # feature-classifier
    - alpha_diversity        # diversity plugin
    - beta_diversity         # diversity plugin

metaWRAP:
  type: platform
  internal_tools: [CheckM, MEGAHIT, CONCOCT, MaxBin2, MetaBAT2]
  note: "内部工具不在 canonical workflow 中单独列 step"
```

### 4.3 内部依赖不单独列 step

如果一个工具在论文里的角色是另一个工具的**内部依赖**，则不单独列 step：

- MetaPhlAn 内部调用 Bowtie2 → 不是独立 host_decontamination step
- metaWRAP 内部调用 CheckM → 不是独立 step
- HUMAnN 内部调用 DIAMOND → 不是独立 gene_annotation step

AI 需要判断：这个工具是被用户显式调用作为分析步骤，还是被动地被另一个工具调用？

---

## 五、Methods vs Results 不一致处理

### 5.1 检测方式

在第三遍阅读时，AI 显式对比：
1. Methods 中出现的所有工具名
2. Results + Figure Legends 中出现的所有工具名
3. 做 diff，标记不一致

### 5.2 按阶段分类处理

**数据处理阶段不一致 → Level 3 询问，AI 推荐：**

```markdown
## ⚠️ Conflict: taxonomic_profiling tool mismatch

| Source | Tool |
|--------|------|
| Methods (Section 2.4) | MetaPhlAn 4.0 |
| Results (Figure 2A) | Kraken2/Bracken |

**AI Recommendation**: Use MetaPhlAn 4.0 (Methods)
**Reasoning**: MetaPhlAn is the primary tool described in Methods and figure legends
may use "Kraken2" loosely. MetaPhlAn is the more likely intended tool for species-level
profiling in this context.

**Select**: [ ] MetaPhlAn 4.0 (AI recommended) / [ ] Kraken2 / [ ] Both
```

**数据分析阶段不一致 → 都做，报告对比：**

生成脚本时两个工具都生成，execution-engine 串行运行所有变体，report-analyzer 对比呈现两种结果。

### 5.3 Results 有但 Methods 没提的分析

如果 Results 中有明显的分析方法痕迹（如 LEfSe 图、随机森林 ROC），但 Methods 完全没描述：
- **数据分析阶段** → 直接加入，标记为 `source: INFERRED`，参数用默认值
- **数据处理阶段** → Level 3 询问用户是否加入

---

## 六、推断规则：AI 灵活推断

**核心原则：AI 根据论文的样本类型、实验设计、数据来源和核心 claims，灵活推断哪些步骤虽然论文没提但必须做。不依赖硬编码规则表。**

### 6.1 推断维度

AI 在做推断时需要考虑以下维度：

| 维度 | 示例 | 影响 |
|------|------|------|
| 样本类型 | 粪便 / 皮肤 / 口腔 / 血液 / 组织 / 土壤 / 海洋 | 宿主 DNA 占比差异巨大，影响 host_decontamination 推断 |
| 宿主类型 | human / mouse / rat / pig / primate / livestock / none | 是否有宿主 DNA 需要去除 |
| 数据类型 | 16S / SMG / multi_omics / metabolomics | 决定可选的分析步骤集合 |
| 实验设计 | case-control / longitudinal / cross-sectional / multi-cohort | 影响差异分析和多样性分析的推断 |
| 核心 claims | 论文主要发现了什么 | 推断哪些分析是必要的支撑步骤 |

### 6.2 推断示例（非穷举，AI 自行判断）

- `quality_control`：原始测序数据一律推断为必须
- `host_decontamination`：根据宿主+样本类型+数据类型综合判断（粪便 SMG 宿主 DNA<1% 但社区惯例仍做；皮肤 SMG 宿主 DNA>90% 强制做；16S 引物特异原则上不做；土壤/海洋不做）
- `taxonomic_profiling`：微生物组研究核心步骤，有测序数据就推断
- `alpha_diversity` / `beta_diversity`：根据论文核心 claims 判断是否需要。如果 claims 完全不涉及多样性，可以不推断
- `differential_abundance`：有分组比较设计 → 推断
- `functional_profiling`：SMG 数据 + 论文讨论了功能相关发现 → 推断
- `gene_prediction`：有 assembly → 推断
- `functional_enrichment`：有 functional_profiling + 有组间差异 → 推断

### 6.3 来源标记

每个推断步骤必须标记：
- `source: INFERRED` — 论文未提及，但数据处理逻辑强制要求
- `source: EXPLICIT` — 论文 Methods 中明确描述
- `source: NOT_MENTIONED_OPTIONAL` — 论文未提及也非必须，生成脚本但不运行（用户可选开启）

---

## 七、step_details.yaml 完整 Schema

### 8.1 字段说明

```yaml
steps:
  - step_id: quality_control             # canonical step ID (对应 pool.yaml)
    canonical_name: quality_control
    source: EXPLICIT                     # EXPLICIT | INFERRED | NOT_MENTIONED_OPTIONAL
    confidence: HIGH                     # HIGH | MEDIUM | LOW
    phase: data_processing               # data_processing | data_analysis

    # --- 工具信息 ---
    tools:
      primary:
        name: fastp
        version: "0.23.4"
        version_source: EXPLICIT         # EXPLICIT | INFERRED | NOT_SPECIFIED
      parallel: []                       # 分析阶段可并行的工具列表

    # --- 参数信息 (仅提取论文明确写的非默认参数) ---
    parameters:
      - name: "--qualified_quality_phred"
        value: "20"
        type: integer
        source: EXPLICIT
        citation_context: "bases with a quality score below 20 were trimmed"

      - name: "--length_required"
        value: "75"
        type: integer
        source: EXPLICIT
        citation_context: "reads shorter than 75 bp were discarded"

    # 如果论文说 "using default parameters" → parameters: [] 留空

    # --- 数据库依赖 ---
    databases:
      - name: human_GRCh38               # 对应 databases.yaml 中的 key
        version_source: NOT_SPECIFIED    # EXPLICIT | DEFAULT | NOT_SPECIFIED
        version_used: null               # 论文指定版本，null = 用 databases.yaml 默认
        citation_context: "reads were aligned to the human reference genome (GRCh38)"

    # --- 输入输出 ---
    inputs:
      - from_step: null                  # null = raw_data, 否则填 step_id
        expected_files: "*.fastq.gz"
        mode: PE                         # PE | SE | either
    outputs:
      - file_pattern: "{sample}_fastp_R1.fastq.gz"
        content_type: "quality-filtered paired-end reads"
      - file_pattern: "{sample}_fastp_R2.fastq.gz"
        content_type: "quality-filtered paired-end reads"

    # --- 执行元数据 ---
    execution:
      estimated_cpu: 4
      estimated_memory_gb: 8
      estimated_runtime_per_sample_min: 10
      requires_gpu: false
      parallelizable: true               # 多样本可并行
      stage: data_processing             # data_processing | data_analysis

    # --- 论文引用上下文 ---
    paper_context:
      methods_quote: "Raw reads were quality filtered using fastp v0.23.4 with default parameters"
      methods_section: "2.3 Quality control and host decontamination"
      results_mentions: []
      confidence: HIGH

    # --- 问题标记 ---
    flags:
      has_methods_results_conflict: false
      missing_version: false
      triggered_level3: false
      is_parallel_analysis: false
      is_nested_tool: false              # true = 这个工具是另一工具的依赖，不独立列 step
      clarity_grade: A                   # Writing Clarity Assessment: A/B/C/D/F
```

### 8.2 置信度判定

| 置信度 | 条件 | 处理 |
|--------|------|------|
| **HIGH** | 论文明确写了工具名+版本+参数 | 直接采纳，不询问 |
| **MEDIUM** | 论文提了工具名但版本/参数模糊，或 AI 推断 | 正常采纳，记录 warning |
| **LOW** | 论文描述模糊，或 Methods/Results 冲突无法解决，或工具只靠 AI 知识补充 | **触发 Level 3 确认** |

置信度阈值设置宽松：只有真正不确定时才触发 Level 3。大部分推断步骤即使没有版本号也属于 MEDIUM，不需要询问。

---

## 八、Biological Claims 提取

### 8.1 两级分类

| 级别 | 含义 | 判定 |
|------|------|------|
| **CORE** | 核心主张，与论文标题/摘要直接相关，有统计支持。如果被推翻则论文结论动摇。 | 必须验证 |
| **SUPPORTING** | 支持性观察，描述性/探索性发现。偏差可以有合理解释。 | 尽量验证 |

BACKGROUND（领域常识，如 "SCFAs are produced by gut bacteria"）不提取。

### 8.2 判定维度

| 维度 | CORE | SUPPORTING |
|------|:----:|:----------:|
| 与论文标题/摘要直接相关 | ✅ | 间接相关 |
| 有统计检验（P/FDR/效应量） | ✅ 通常 | 可能有 |
| 有效应方向（增减/正负） | ✅ | ✅ |
| 可被数据量化验证 | ✅ | ✅ |
| 出现在 Results 核心部分 | ✅ | ✅ |
| 出现在 Introduction/Discussion | 罕见 | 偶尔 |

### 8.3 负向结果同样重要

论文中的 null result 必须作为 claim 提取：

> "No significant difference was observed in genus-level beta diversity between groups"

复现时如果跑出来显著差异 → 重要的不一致信号，报告时标红。

### 8.4 提取格式

```markdown
## CORE CLAIMS

### CC1: [简短标题]
- **Statement**: [论文原句或精炼概括]
- **Type**: CORE
- **Statistical evidence**: [统计方法、P 值、效应量]
- **Direction**: [效应方向]
- **Related figures**: [Figure X, Table Y]
- **Verification dimensions**: [需要验证的 canonical step(s)]

## SUPPORTING OBSERVATIONS

### SO1: [简短标题]
- **Statement**: [论文原句或精炼概括]
- **Type**: SUPPORTING
- **Statistical evidence**: [统计方法]
- **Direction**: [效应方向]
- **Related figures**: [Figure X]
- **Verification dimensions**: [需要验证的 step(s)]
```

### 8.5 数量

不设上限。有多少 claim 就提取多少。一篇典型的微生物组论文通常有 5-15 个 CORE claims 和若干 SUPPORTING observations。

---

## 九、补充材料处理

### 9.1 默认行为

跳过补充材料。但在第一遍结构扫描时检测正文中的补充材料引用（如 "Supplementary Table S1"、"Figure S3"），并在输出中提醒用户：

```markdown
## Supplementary Materials Detected

The paper references the following supplementary content:
- Supplementary Table S1: Sample metadata
- Supplementary Table S3: Full differential abundance results
- Figure S1-S5: Additional analyses

If any of these contain workflow-relevant information (tool parameters, 
database versions, analysis methods), consider providing the supplementary 
PDF for a more complete extraction.
```

### 9.2 用户提供补充材料后

- **无冲突的参数补充**（如正文没提的某个参数在补充材料中出现）→ 直接合并，不询问
- **有冲突的关键步骤**（如正文说 MetaPhlAn 4，补充材料说 Kraken2）→ AI 推荐 + 用户确认
- **补充材料引入新步骤**（如正文没提的功能分析在补充材料中做了）→ 直接加入工作流

---

## 十、Level 3 决策队列

从提取过程中收集需要人工决策的问题，输出到 `level3_queue.md`。

### 10.1 触发条件

- 置信度为 LOW 的 step
- Methods/Results 工具冲突（数据处理阶段）
- 多工具选择无法判断
- 补充材料与正文冲突
- 数据处理阶段工具缺失（论文提了但 AI 不确定对应哪个工具）

### 10.2 输出格式

遵循 `level3-decisions.md` 的交互格式。每个问题必须有 AI 推荐答案。

---

## 十二、设计规范

- module-protocol.md — 模块 数据协议、workdir schema、返回格式
- level3-decisions.md — Level 3 决策交互格式

## 配置文件参考

- pool.yaml — 工具版本池、canonical step 定义、tool_metadata
- databases.yaml — 参考数据库路径配置

---

## extract_auto 返回协议

仅当 `action=extract_auto` 时返回此精简 JSON（供 batch-surveyor 解析）。`action=extract` 返回标准 SUB_SKILL_PROTOCOL.md 格式。

```json
{
  "paper_meta": {
    "paper_id": "smith_2023", "pmid": "PMC12345678",
    "title": "Gut microbiome alterations in MDD",
    "doi": "10.1038/s41586-023-xxxxx", "year": 2023, "journal": "Nature",
    "host": "human", "data_type": "SMG", "sample_count_reported": 180,
    "sequencing_platform": "Illumina NovaSeq 6000", "paired_end": true,
    "bioproject_accession": "PRJNA123456", "accession_type": "BioProject",
    "accession_url": "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA123456"
  },
  "workflow": {
    "total_steps": 7,
    "summary": "QC(fastp)→Taxonomy(MetaPhlAn4)→Alpha→Beta→Diff(MaAsLin2)",
    "has_diff_abundance": true, "has_ml": false, "has_functional": true
  },
  "assessment": {
    "specification_tier": "MOSTLY_SPECIFIED",
    "gap_profile": "C:0 M:2(host_removal tool unnamed,MetaPhlAn unversioned) m:1(filtering params missing) / 7 steps",
    "tools_profile": "total:7 versioned:4 unversioned:3",
    "databases_profile": "total:2 versioned:1 unversioned:1",
    "clarity_profile": "A:2 B:3 C:1 D:1 F:0 / 7 steps",
    "tier_justification": "0 critical + 2 moderate → MOSTLY_SPECIFIED"
  },
  "data": {
    "summary": "PRJNA123456 | BioProject | 180 runs Illumina NovaSeq PE150",
    "github_found": false, "github_url": ""
  },
  "claims": {
    "summary": "7 claims (2 CORE + 5 SUPPORTING)"
  },
  "level3": {
    "profile": "tool_choice:0 version:2 params:1 / 7 steps",
    "questions_summary": "Q1: fastp version not specified | Q2: mOTU DB version not specified"
  },
  "reproducibility_verdict": "Data (PRJNA) and tools mostly complete, 2 missing versions, full reproduction feasible",
  "status": "ok", "error": null
}
```

字段说明：

| 字段 | 来源 | 说明 |
|------|------|------|
| `paper_meta.*` | 正文提取 + 文件名 | host 从 Methods 样本描述提取；accession_type 用 NONE 不用 NOT_FOUND |
| `workflow.*` | step_details.yaml | 文本化的分析 pipeline 摘要 |
| `assessment.*` | methods_completeness.md | 所有计数改为密度/描述，带总步数分母 |
| `data.*` | Data Availability 段 | 数据可获取性一句话 |
| `claims.*` | claims.md | claim 统计文字 |
| `level3.*` | level3_queue.md | Level 3 密度描述 |
| `reproducibility_verdict` | AI synthesis | One English sentence summarizing reproducibility |
| `status` / `error` | 整体 | ok 或 error + 错误类型 |
