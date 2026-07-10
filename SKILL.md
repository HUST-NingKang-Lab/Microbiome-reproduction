# Microbiome Paper Reproduction System

## 角色定位

本 skill 是**纯编排者**。不包含任何具体逻辑。唯一职责是：

1. **初始化会话** — 收集用户输入，验证路径，记录运行历史
2. 按正确的顺序调用子 skill
3. 处理子 skill 的返回值
4. 在需要人工决策时暂停并收集答案
5. 在出错时判断回环路径

---

## 一、初始化

### 1.0 action 分流

```
启动时首先检查 action 参数:

  action=reproduce (默认):
    → 进入 1.1 交互初始化（收集 pdf_path, workdir, raw_data_path, metadata_path 等）
    → 正常推进复现流水线

  action=batch_survey:
    → 跳过 1.1-1.5 全部交互步骤
    → 不询问 raw_data_path / metadata_path / cpu / 执行模式
    → 读取 pdf_dir + workdir 参数，执行下方「批量审查模式」流程
```

### 1.1 确认使用 + 收集输入

首次被唤醒时（action=reproduce），向用户展示以下信息并收集必需输入：

```
╔══════════════════════════════════════════════╗
║   Microbiome Paper Reproduction System      ║
╚══════════════════════════════════════════════╝

This skill will reproduce the analysis workflow described in a microbiome
research paper. It will:

  1. Read and interpret the paper (AI-driven)
  2. Check data availability (auto-search if no raw data provided)
  3. Set up conda environments and databases
  4. Generate executable scripts
  5. Run the analysis step by step
  6. Compare results against the paper's claims and generate a report

═══════════════════════════════════════════════

Please provide the following:

  pdf_path       : Path to the paper PDF (required)
  workdir        : Working directory for all outputs (required, must be empty or new)
  raw_data_path  : Path to raw FASTQ files (optional — if omitted, system will auto-search)
  metadata_path  : Path to sample metadata table, TSV/CSV format (optional)
  supplementary_pdf_path: Path to supplementary materials (optional)
  cpu            : CPU cores to use (default: 1)
  Execution mode:
    [a] Full pipeline (default) — run all the way to report
    [b] Dry run — stop after template-generator, review scripts, then continue

  If raw_data_path is NOT provided:
    → workflow-extractor finishes → data-validator searches public databases for FASTQ
    → Reports whether data is available and complete enough for reproduction
    → Asks user whether to auto-download (default: no, user provides path instead)

  If metadata_path is NOT provided:
    → data-validator searches for sample metadata with group labels
    → Searches journal website, supplementary materials, NCBI BioSample, figshare etc.
    → Must find metadata with group labels mappable to sample IDs

  data-validator only skipped if BOTH raw_data_path AND metadata_path are provided.
  Missing either → data-validator searches for the missing piece(s).

  metadata_path is used for differential abundance / ML / batch correction.
  Format: rows=samples, columns=sample_id + group + covariates (age, sex, BMI...)

Example:
  pdf_path=/data/papers/paper.pdf
  workdir=/data/projects/paper_xxx
  raw_data_path=/data/projects/paper_xxx/raw_data
  metadata_path=/data/projects/paper_xxx/metadata.tsv
  cpu=4
```

### 1.2 输入验证

```
1. 检查 pdf_path 文件是否存在且可读:
   - 文件名可能包含 Unicode 字符（如智能引号 ''、破折号 —）
   - 如果路径匹配失败，尝试 glob 通配符匹配
   - 如仍失败，提示用户检查文件名或重命名
2. 检查 workdir 路径:
   - 不存在 → 创建
   - 存在但不为空 → 提示用户是否继续（可能是恢复场景）
   - 存在且为空 → 正常
3. 检查 raw_data_path (如果提供):
   - 目录是否存在
   - 目录下是否有 .fastq 或 .fastq.gz 文件
   - 统计基本文件数量
   - 如果未提供 → 标记为 null，data-validator 会搜索 FASTQ
4. 检查 metadata_path (如果提供):
   - 文件是否存在且可读
   - 是否为 TSV 或 CSV 格式
   - 确认包含 sample_id 列和至少一个分组相关列（如 group/diagnosis/condition）
   - 如果未提供 → 标记为 null，data-validator 会搜索 metadata
5. 判定 data-validator 触发模式:
   raw_data_path ✓ + metadata_path ✓ → data-validator 验证已有 metadata，跳过 data-downloader
   raw_data_path ✓ + metadata_path ✗ → data-validator 只找 metadata（不含 FASTQ）
   raw_data_path ✗ + metadata_path ✓ → data-validator 找 FASTQ + 验证 metadata
   raw_data_path ✗ + metadata_path ✗ → data-validator 全找
6. cpu 默认 1，用户可覆盖
7. dry_run 默认 false。如果为 true:
   → pipeline 在 template-generator 完成后暂停
   → 用户审阅 05_commands/ 下的所有脚本
   → 确认后继续 execution-engine，或回环到之前的 skill 修改
```

### 1.3 写入 session.yaml

验证通过后，在 workdir 根写入本次运行的记录：

```yaml
session_id: "paper_20260527_153000"
created_at: "2026-05-27 15:30:00"
user_input:
  pdf_path: "/data/papers/microbiome_paper.pdf"
  workdir: "/data/projects/paper_xxx"
  raw_data_path: "/data/projects/paper_xxx/raw_data"
  metadata_path: "/data/projects/paper_xxx/metadata.tsv"
  supplementary_pdf_path: null
  cpu: 4
  dry_run: false
status: "initializing"
current_skill: null
skills_completed: []
```

### 1.4 更新全局历史

追加一条记录到 `~/.claude/skills/microbiome-reproduction/history.yaml`：

```yaml
sessions:
  - session_id: "paper_20260527_153000"
    created_at: "2026-05-27 15:30:00"
    pdf_path: "/data/papers/microbiome_paper.pdf"
    workdir: "/data/projects/paper_xxx"
    status: "in_progress"
```

如果该文件不存在则创建。

### 1.5 恢复场景检测

```
如果用户指定的 workdir 已存在且包含 session.yaml:
  → 读取 session.yaml
  → 检查 status:
      - "completed" → 询问用户是否重新运行
      - "in_progress" → 检测中断点，询问是否恢复
      - "failed" → 检测失败点，询问是否重试
  → 如果恢复: 跳过已完成的子 skill，从 last_completed_skill 的下一个开始
```

完成初始化后，更新 session.yaml 的 status 为 `"running"`，开始线性主流程。

---

所有具体逻辑由 9 个子 skill 实现（7 核心 + 2 条件）：

| 子 skill | 职责 | AI 角色 | 触发 |
|----------|------|---------|:----:|
| `workflow-extractor` | 论文深度解读 + canonical workflow 提取 + biological claims | AI 全权主导，不省 token | 自动 |
| `data-validator` | 全网搜索数据完整性 + 五级深度检查 + 元数据内容验证 | AI 搜索各数据源，实际下载元数据文件，提取分组标签 | 自动 |
| `paper-audit` | 论文批判性审查（思路创新性 + 干实验方法 + 湿实验图片） | AI 多模态审图 + WebSearch 深度对比 | 用户触发 |
| `data-downloader` | 自动下载 FASTQ + 补充材料（仅用户授权） | AI 执行下载、断点续传、校验、进度报告 | 用户授权 |
| `env-manager` | conda 环境检查/创建/验证 + 数据库下载管理 | AI 处理异常（安装失败、URL 查找、版本降级） | 自动 |
| `template-generator` | 生成执行脚本 (.sh .R .py) | AI 根据 command_hints + 自身知识生成命令 | 自动 |
| `execution-engine` | 逐步执行 + checkpoint + 中断恢复 + 分支调度 | AI 处理错误诊断和回环 | 自动 |
| `report-analyzer` | 逐条验证 claims + 多分支对比 + 生成复现报告 | AI 判定一致性 | 自动 |
| `batch-surveyor` | 批量扫描 PDF 目录，聚合复现难度评估为 TSV | 5 篇并发调用 workflow-extractor，全自动 | 用户触发 |

---

## 核心原则

1. **Biological Reproducibility ≠ Numerical Identity** — 版本/数据库差异导致的偏差是预期内的
2. **AI 全权主导** — AI 是每一步的决策者，不是脚本执行器
3. **conda env list 是工具可用性的唯一真相来源** — 不维护独立注册表
4. **所有文件路径通过 workdir 约定结构交换** — 子 skill 间不直接通信
5. **Level 3 决策 ≤ 5 个** — 超过标记 TIER_C，Q6+ 自动使用 AI 建议
6. **回环由主 skill 自主判断** — 不每次问用户，仅关键决策和 2 次失败后询问
7. **数据来源由使用者准备** — 本 skill 体系不负责原始数据的获取

---

## 工作流

### 线性主流程

```
workflow-extractor  →  data-validator     →  [data-downloader]  →  env-manager  →  template-generator  →  execution-engine  →  report-analyzer
       │               (if raw_data_path            │ (仅用户授权下载)     │                  │                      │                    │
       │                OR metadata_path             │                     │                  │                      │                    │
       │                not provided)                │                     │                  │                      │                    │
       ▼                    │                      │                     ▼                  ▼                      ▼                    ▼
  01_interpretation/   02_data_check/              │               04_env_check/     05_commands/           06_output/           07_report/
       │                    │                      │
       │              FEASIBLE?           用户说"下载"?
       │              ├─ yes → 询问下载      ├─ yes → data-downloader
       │              └─ PARTIAL → 询问用户  └─ no → 等用户提供本地路径
       │              └─ NOT_FEASIBLE → 直接 report-analyzer
       │
       │     data-validator 触发模式:
       │       raw_data ✓ + metadata ✓ → 跳过
       │       raw_data ✓ + metadata ✗ → 只找 metadata
       │       raw_data ✗ + metadata ✓ → 找 FASTQ
       │       raw_data ✗ + metadata ✗ → 全找
       │
       └──→ [paper-audit]  ← 用户说"审阅"才触发（独立并行，不参与复现流水线）
               │
               ▼
         03_audit_report/
```

**关键分支**：
- data-validator 判定 FEASIBLE → 给用户两个选项：自动下载 或 提供本地路径
- data-downloader 非自动触发，用户必须明确说"下载"
- data-validator 始终运行（即使用户提供了数据）——至少要验证 metadata 分组标签和样本列表
- 仅 data-downloader 在用户已提供 FASTQ 时跳过

### 回环路径

```
execution-engine 错误 → 主 skill 自主判断:

  PARAMETER_ERROR (上游文件缺失)  → execution-engine (rescan)
  PARAMETER_ERROR (参数生成错误)  → template-generator
  FIXABLE (环境缺包/库)           → env-manager → template-generator → execution-engine
  FATAL (工具 segfault)           → env-manager (重建环境) → execution-engine
  FATAL (数据库损坏)              → env-manager (重下数据库) → execution-engine

  任意子 skill 返回 blocked       → 主 skill 暂停，收集人工决策 → 重新调用同一子 skill
  任意子 skill 返回 error         → 主 skill 检查 blocking_issues → 重试 / 修复 / 跳过

同一回环路径执行 2 次仍失败 → 停止并询问用户
```

### Level 3 决策注入

```
workflow-extractor 产出 level3_queue.md
  → 主 skill 一次性展示全部问题（≤5 个，最多 TIER_B）
  → 用户回答（支持 "accept all" / "Q1=b, Q2=0.15" / "explain Q3" 格式）
  → 写入 human_decisions.yaml
  → template-generator 读取 human_decisions.yaml 生成脚本
  → report-analyzer 记录所有决策日志
```

---

## 批量审查模式 (action=batch_survey)

### 入口

用户使用 `/microbiome-reproduction action=batch_survey pdf_dir=... workdir=...` 启动。

### 与 reproduce 模式的区别

| | reproduce | batch_survey |
|------|-----------|-------------|
| 初始化弹窗 | 收集 pdf_path, raw_data_path, metadata_path, cpu | **全部跳过**（默认 null） |
| workflow-extractor | action=extract（交互式） | action=extract_auto（静默） |
| Level 3 决策 | 弹窗询问用户 | AI 自选，记录为 AUTO_RESOLVED |
| 补充材料 | 提示用户提供 | 标记 SUPPLEMENTARY_UNAVAILABLE |
| 后续 pipeline | data-validator → env-manager → ... → report-analyzer | **不执行** |
| 输出 | 07_report/ | batch_survey_results.tsv |
| 并发 | 单篇 | 自推进，自然维持 5 并发 |
| 上下文 | 共享（贯穿全文） | 每篇独立 Agent，完成即销毁 |

### 执行流程

```
1. 跳过 1.1-1.5 全部初始化交互
2. 读取 pdf_dir + workdir
3. 检查 batch_checkpoint.json → 恢复断点
4. 扫描 pdf_dir，过滤 .pdf，解析文件名（Journal__Title__PMCID）
5. 创建临时目录: mkdir -p /tmp/batch_ocr

6. OCR 预取（主 skill 上下文，用 Bash，10 篇并行）:

   ocr_one() {
     local pdf="$1" pid="$2"
     mkdir -p /tmp/batch_ocr/$pid/pages
     TEXT=$(pdftotext "$pdf" - 2>/dev/null)
     LINES=$(echo "$TEXT" | wc -l)
     if [ "$LINES" -lt 100 ]; then
       pdftoppm -png -r 200 "$pdf" /tmp/batch_ocr/$pid/pages/page 2>/dev/null
       for f in /tmp/batch_ocr/$pid/pages/*.png; do
         conda run -n env_tesseract tesseract "$f" "$f" -l eng 2>/dev/null
       done
       cat /tmp/batch_ocr/$pid/pages/*.txt > /tmp/batch_ocr/$pid.txt 2>/dev/null
     else
       echo "$TEXT" > /tmp/batch_ocr/$pid.txt
     fi
     [ -s /tmp/batch_ocr/$pid.txt ] || echo "OCR_FAILED" > /tmp/batch_ocr/$pid.txt
     # 非研究文章检测（扫描前 500 行）:
     local h=$(head -500 /tmp/batch_ocr/$pid.txt)
     if echo "$h" | grep -qiE "(Review Article|Narrative Review|Systematic Review|literature review|Mini.?Review|Review Paper|this review|Educational Case|Case Report|Clinical Case Study)"; then
       echo "NON_RESEARCH" > /tmp/batch_ocr/${pid}_type
     fi
   }

   每次 OCR 预取 50 篇，10 篇一组并行。标记 NON_RESEARCH 的直接写 TSV 跳过，不进入 Agent。

7. 自推进 Agent 循环（完全自动化，不弹窗，不等用户确认）:

   核心原则: 不等待。启动 Agent 后立即进入下一轮，无论它是否完成。
   Agent 在后台异步运行，完成后通过通知返回结果。

   启动阶段（快速填满 5 并发）:
     每轮对话: 从队列取一篇 → 启动 1 Agent（async 后台）
     连续 5 轮，不等待前序 Agent 是否完成
     → 5 个 Agent 在后台真正并发运行

   稳态维持（完成一个，立即补一个）:
     每收到 Agent 完成通知:
       1. 解析 JSON → 追加 TSV 一行 → 更新 checkpoint → rm 临时文件
       2. 从队列取下一篇 → 启动新 Agent（填补空位）
     队列 < 20 且还有未 OCR PDF → OCR 预取补充

   收尾: 队列空 + 全部 Agent 完成 → 输出统计 → 结束
```

### Agent 启动规范（强制）

**Agent 是唯一允许的并发执行方式。严禁使用任何其他方法启动分析任务。**

#### Agent 工具参数

每个分析 Agent 必须使用以下参数调用 `Agent` 工具：

```
subagent_type: "general-purpose"
run_in_background: true
```

不允许设置 `isolation` 参数（不使用 git worktree 隔离模式）。

#### 禁止的方法（会导致错误）

以下方法**绝对禁止**用于启动论文分析：

| 禁止方法 | 原因 |
|----------|------|
| `EnterWorktree` / `git worktree` | 创建隔离 git 分支，与本仓库的批量数据目录结构不兼容 |
| `claude -p` / `claude --print` CLI | 启动独立进程，无法接收通知，无法维持稳态循环 |
| `isolation: "worktree"` | Agent 参数，同样导致 git worktree 问题 |
| 任何形式的外部 shell 启动 Claude | 无法集成到当前对话的通知系统中 |

#### 通知驱动的稳态循环

Agent 完成后，系统自动向主对话发送 `<task-notification>` 通知。主对话收到通知后的处理流程：

```
收到 <task-notification status="completed">
  → 提取 Agent 返回的 JSON（来自 result 字段）
  → 用 Bash printf 追加一行到 TSV（38 列）
  → 更新 batch_checkpoint.json
  → 从待处理队列取下一篇 paper_id
  → 启动新的 Agent（run_in_background=true）填补空位
  → 队列空 + 全部 Agent 完成 → 输出统计 → 结束
```

**关键禁止操作**：
- 禁止用 `TaskOutput` 工具读取 Agent 的 `.output` 文件（它是完整的 JSONL transcript，会爆上下文）
- 禁止在 Agent 运行期间手动轮询其状态
- 禁止在 Agent 完成通知处理中阻塞等待其他 Agent

#### 并发模型

```
启动阶段:
  同一轮对话中连续发起 5 个 Agent 调用（run_in_background=true）
  → 不等待任何一个完成
  → 5 个 Agent 在后台真正并行运行

稳态维持:
  每收到一个 Agent 完成通知 → 处理结果 → 启动替补
  → 始终保持 5 个 Agent 在运行
  → 直到队列清空

收尾:
  队列空 + 所有已启动 Agent 都收到完成通知
  → 输出统计 → 完成
```

### 自推进特性

- 无批次、无分组、无显式并发控制
- 启动阶段: 5 轮对话快速填满 5 并发（不等待 Agent 完成）
- 稳态: Agent 完成通知 → 立即启动替补 → 维持 5 并发
- 综述等非研究文章 OCR 阶段检测并直接写 TSV，不进入 Agent 队列
- 每个 Agent 独立 context，完成即销毁
- 每篇完成后立即追加 TSV + 更新 checkpoint
- 可随时中断，checkpoint 保证断点恢复

### Agent 提示模板

每批启动 Agent 时，使用以下模板（替换 `{paper_id}`, `{txt_path}`；`{pdf_filename}` 用于元数据 fallback）：

```
Read the file at {txt_path} — OCR-extracted text from a scientific paper.

Paper context: paper_id={paper_id}, pdf_filename={pdf_filename}

The PDF filename uses format: Journal__Title__PMCID.pdf (double underscores separate 3 segments).
Use this filename to resolve metadata when the OCR text is missing values.

Follow this pipeline. Return JSON in your message body — NEVER write to a file.

1. READ the text. If it contains "OCR_FAILED" → return status="error", error="OCR_FAILED".

2. EXTRACT paper_meta:
   - paper_id: {paper_id} (the PMCID from filename — use as-is)
   - title: from first page of text. If not found, extract from pdf_filename (segment 2, replace underscores with spaces)
   - doi: pattern "doi:" or "10.XXXX/..." in text
   - year: from publication date section in text
   - journal: from text header/footer. If journal not found in text → extract from pdf_filename (segment 1, replace underscores with spaces). e.g. "Access_microbiology" → "Access Microbiology"
   - pmid: from text header/footer (e.g. "PMID: 12345678"). If not found in text → extract from pdf_filename segment 3 (the PMCID, e.g. "PMC12451302")
   - host: human / mouse / rat / plant / soil / marine / other (from Methods sample description)
   - data_type: 16S (16S rRNA, V3-V4/V4, OTU/ASV, QIIME/mothur/DADA2) / SMG (MetaPhlAn/Kraken2/HUMAnN, assembly; also use for metatranscriptomics — same analysis pipeline) / multi_omics / metabolomics / other
   - sample_count_reported: from "N=..." or "X samples were..." or "X subjects"
   - sequencing_platform: Illumina NovaSeq/HiSeq/MiSeq, BGI, IonTorrent, PacBio, Nanopore
   - paired_end: true (paired-end/PE) or false (single-end/SE)
   - bioproject_accession: PRJNA/SRP/GSE/PRJEB+digits in Data Availability, or "NOT_FOUND"
   - accession_type: "BioProject" | "SRA" | "GEO" | "ENA" | "NONE" (use NONE, never NOT_FOUND here)
   - accession_url: "" or "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA..." if accession found
   - first_affiliation: the affiliation of the first author (superscript 1 or ¹ following author name). Look for the address block below the author list on page 1, usually starting with "1. " or "¹". Extract the full institution + city + country, e.g. "State Key Laboratory of Animal Nutrition, China Agricultural University, Beijing, China". If the first author has multiple affiliations, take the one labeled "1" or first listed. If no affiliation block found → check the corresponding author email domain for clues, or "".
   - country: the country where the first affiliation is located. Just the country name, e.g. "China", "USA", "Germany", "UK", "Japan". Derive from first_affiliation. If first_affiliation is empty → "".

3. IDENTIFY the analysis workflow:
   Steps to check: QC, host_removal, taxonomic_profiling, assembly, binning, annotation, alpha_diversity, beta_diversity, differential_abundance, machine_learning, functional_profiling

   For each step found in Methods, describe: tool name, version, key parameters, database.
   Produce workflow_summary as a text string showing the pipeline: e.g. "QC(fastp)→Taxonomy(QIIME2/DADA2)→Alpha(vegan)→Beta(vegan/PERMANOVA)→Diff(LEfSe)"

   Set booleans:
   - has_diff_abundance: differential_abundance or LEfSe/DESeq2/ALDEx2/MaAsLin2 found?
   - has_ml: ML/random_forest/SVM/catboost found?
   - has_functional: PICRUSt/HUMAnN/KEGG/eggNOG/CAZy found?

4. ASSESS methods completeness (Gap Inventory):
   For each step found or expected-but-missing, check 4 elements: tool name, version, key parameters, database.

   Gap types and SEVERITY:
   - UNNAMED_TOOL → C (CRITICAL): step mentioned but no tool name
   - MISSING_STEP → C (CRITICAL): expected step completely absent
   - UNVERSIONED → M (MODERATE): tool named but no version
   - UNSPECIFIED_DB → M (MODERATE): database named but no version
   - BOUNDARY_UNCLEAR → M (MODERATE): analysis boundary unclear
   - UNSPECIFIED_PARAM → m (MINOR): parameter not specified
   - CODE_AVAILABLE → i (INFO): GitHub/code found

   gap_profile: string like "C:1(host_removal not described) M:3(QIIME2 unversioned,LEfSe unversioned) m:2(filtering params missing) / 8 steps"
   This is the KEY field — describe each gap concisely in context of total steps.

   Specification Tier:
   - FULLY_SPECIFIED: 0C + 0M
   - MOSTLY_SPECIFIED: 0C + 1-3M
   - PARTIALLY_SPECIFIED: 1-3C, or >=4M
   - MINIMALLY_SPECIFIED: >=4C
   MINOR(m) and INFO(i) do NOT affect Tier.
   Review articles (no computational Methods) → tier="MINIMALLY_SPECIFIED"

   tier_justification: one-sentence explanation, e.g. "0 critical + 2 moderate (QIIME2/HOMD unversioned) → MOSTLY_SPECIFIED"

   tools_profile: "total:7 versioned:4 unversioned:3"
   databases_profile: "total:2 versioned:1 unversioned:1"

5. ASSESS writing clarity per step:
   4 elements: tool name + version + parameters + database. Score each step:
   A=all4, B=3, C=2, D=1, F=0.
   clarity_profile: "A:2 B:3 C:1 D:1 F:0 / 7 steps" — distribution in context of total.

6. CHECK data + code availability:
   - data_summary: one sentence, e.g. "PRJNA1037753 | BioProject | 100 runs Illumina MiSeq PE250 | FASTQ publicly available"
     If no accession: "No BioProject/SRA accession | Data Availability section has no accession ID | author contact required"
     If review: "Review article, no original sequencing data"
   - github_found: true/false
   - github_url: URL or ""

7. EXTRACT biological claims:
   Count CORE claims (direct title/abstract relevant, with statistical support) and SUPPORTING claims (supplementary/descriptive findings).
   claims_summary: "N claims (X CORE + Y SUPPORTING)" — e.g. "7 claims (2 CORE + 5 SUPPORTING): CORE: ①xxx significantly elevated ②xxx negatively correlated | SUPPORTING: ①-⑤ descriptive findings"

8. COLLECT Level 3 issues:
   level3_profile: "tool_choice:X version:Y params:Z / N steps" — counts by type in context of total steps.
   questions_summary: "| " separated list, e.g. "Q1: fastp version not specified, using pool default 0.23.4 | Q2: mOTU DB version not specified, using latest"

9. PRODUCE reproducibility_verdict:
   One English sentence summarizing what can/can't be reproduced.
   e.g. "Data (PRJNA) and tools (4 of 7 versioned) mostly complete, 3 missing versions and 2 missing params, full reproduction feasible (group labels needed for diff abundance)"
   e.g. "Review article, no computational analysis methods, cannot be reproduced"
   e.g. "Sequencing data not publicly available (NOT_FOUND), all tool names missing, cannot be reproduced"

10. RETURN this JSON in your message body (NO file writes, NO markdown wrapping).

CRITICAL RULES for the JSON:
- Output RAW JSON only. NO ```json code blocks. NO explanation text. Just the JSON object.
- ALL field names below are REQUIRED and MUST be used exactly as shown — never rename or substitute:
  * paper_meta fields: "sample_count_reported" (NOT "sample_count"), "sequencing_platform" (NOT "platform")
  * assessment: "specification_tier" MUST be one of: FULLY_SPECIFIED, MOSTLY_SPECIFIED, PARTIALLY_SPECIFIED, MINIMALLY_SPECIFIED
  * "host" MUST be organism type: human, mouse, rat, plant, soil, marine, other. NOT publisher name (Springer/Elsevier/etc.)
  * "accession_type" MUST be one of: BioProject, SRA, GEO, ENA, NONE
  * "data_type" MUST be one of: 16S, SMG, multi_omics, metabolomics, other
- ENCODING: ALL string values in the JSON MUST be ASCII-only (codepoints 32-126). This is MANDATORY. Non-ASCII characters (Unicode arrows, dashes, Greek letters, math symbols, CJK characters, accented letters, etc.) cause mojibake corruption in the TSV output. Convert all non-ASCII characters to their nearest ASCII equivalent: → to ->, —/– to -, ± to +/-, ≥ to >=, ≤ to <=, × to x, α/β/γ to alpha/beta/gamma, accented letters to unaccented (é→e, ü→u, etc.). Characters with no reasonable ASCII equivalent must be STRIPPED. Never output raw Unicode codepoints outside ASCII range.

{"paper_meta":{"paper_id":"{paper_id}","pmid":"{pmid}","title":"...","doi":"...","year":0,"journal":"...","host":"...","data_type":"...","sample_count_reported":0,"sequencing_platform":"...","paired_end":true,"bioproject_accession":"...","accession_type":"NONE","accession_url":"","first_affiliation":"...","country":"..."},"workflow":{"total_steps":0,"summary":"...","has_diff_abundance":false,"has_ml":false,"has_functional":false},"assessment":{"specification_tier":"MINIMALLY_SPECIFIED","gap_profile":"C:0 M:0 m:0 / 0 steps","tools_profile":"total:0 versioned:0 unversioned:0","databases_profile":"total:0 versioned:0 unversioned:0","clarity_profile":"A:0 B:0 C:0 D:0 F:0 / 0 steps","tier_justification":"..."},"data":{"summary":"...","github_found":false,"github_url":""},"claims":{"summary":"..."},"level3":{"profile":"...","questions_summary":""},"reproducibility_verdict":"...","status":"ok","error":null}
```

### Agent 约束

Agent 启动时传入该模板。Agent 不需要 Bash——文本文件已准备好，只读内容即可。

Agent 禁止：
- AskUserQuestion / 等待用户输入 / 修改文本文件 / 访问网络
- **将 JSON 写入文件** — 必须在消息正文中返回 JSON

### TSV 输出

每篇处理完立即追加一行。output_tsv 不存在时先写表头（38 列，见 batch-surveyor/SKILL.md 第四节）。

### 断点

batch_checkpoint.json 记录每篇状态（done / failed / pending）。每篇完成后立即更新。恢复时跳过 done 和 failed（已重试 3 次的）的论文。

### 进度输出

```
[1524/10023] smith_2023   OK      (MOSTLY_SPECIFIED, 38s)
[1525/10023] jones_2022   FAILED  (OCR_FAILED)
=== Batch Complete ===
Completed: 9987  Failed: 36
```

### 与正常复现流程的互不干扰

- reproduce 模式：完全不读 batch_survey 相关逻辑，行为不变
- batch_survey 模式：不触发 data-validator / env-manager / template-generator / execution-engine / report-analyzer
- workflow-extractor 的 extract 和 extract_auto 共享 OCR + 三遍阅读逻辑，仅交互策略不同

## 工作目录结构

```
workdir/<paper_name>/

  paper_meta.yaml               # workflow-extractor 写入，所有子 skill 读取

  01_interpretation/            # workflow-extractor 写入
    claims.md                   # CORE + SUPPORTING claims
    workflow_graph.md           # canonical workflow DAG
    step_details.yaml           # 每步详情（工具、参数、数据库）
    level3_queue.md             # Level 3 决策问题队列

  02_data_check/                # data-validator 写入
    data_feasibility_report.md  # 人类可读的数据可行性报告
    data_status.yaml            # 机器可读的数据状态
    download_queue.yaml         # 下载队列（仅 action=download 时）

  03_audit_report/              # paper-audit 写入（仅用户触发）
    audit_report.md             # 人类可读审查报告
    audit_status.yaml           # 机器可读审查状态

  04_env_check/                 # env-manager 写入
    env_requirements.md         # 人类可读报告
    env_status.yaml             # 机器可读环境 + 数据库状态

  05_commands/                  # template-generator 写入
    01_quality_control_fastp.sh
    07_differential_abundance_maaslin2.sh
    07_differential_abundance_maaslin2.R
    08_machine_learning_siamcat__from_maaslin2.sh
    08_machine_learning_siamcat__from_maaslin2.py
    ...                         # {step_order}_{step}_{tool_tag}__from_{upstream}.{ext}

  06_output/                    # execution-engine 写入
    .checkpoint.json            # 全局执行状态（脚本粒度）
    logs/                       # 运行日志
    {tool_tag}/                 # 按工具分目录
      .manifest.json            # 逐样本状态（仅逐样本 CLI 工具）
      ...                       # 输出文件

  07_report/                    # report-analyzer 写入
    reproduction_report.md      # 10 节复现报告

  human_decisions.yaml          # 主 skill 写入，Level 3 决策记录
```

---

## 子 skill 调用

### 调用方式

所有子 skill 通过 `Skill` 工具调用，`args` 格式：

```
workdir=<绝对路径> action=<动作名> [extra...]
```

### 调用示例

```
Skill("microbiome-reproduction/workflow-extractor", "workdir=... action=extract pdf_path=...")
Skill("microbiome-reproduction/data-validator", "workdir=... action=validate")
Skill("microbiome-reproduction/paper-audit", "workdir=... action=audit")
Skill("microbiome-reproduction/data-downloader", "workdir=... action=download")
Skill("microbiome-reproduction/env-manager", "workdir=... action=check")
Skill("microbiome-reproduction/template-generator", "workdir=... action=generate")
Skill("microbiome-reproduction/execution-engine", "workdir=... action=execute")
Skill("microbiome-reproduction/report-analyzer", "workdir=... action=analyze")
```

### 每个子 skill 的 actions

| 子 skill | actions |
|----------|---------|
| workflow-extractor | `extract`, `extract_auto` |
| data-validator | `validate`, `validate_metadata` |
| paper-audit | `audit` |
| data-downloader | `download` |
| env-manager | `check`, `create` |
| template-generator | `generate` |
| execution-engine | `execute`, `resume from_step=<N>`, `rescan` |
| report-analyzer | `analyze` |

---

## 返回协议

每个子 skill 返回统一 JSON 格式：

```json
{
  "skill": "<skill_name>",
  "status": "ok",
  "data_type": "SMG",
  "summary": { ... },
  "artifacts": ["path/relative/to/workdir"],
  "warnings": [
    {"level": "INFO", "message": "..."},
    {"level": "WARNING", "message": "..."},
    {"level": "ERROR", "message": "..."}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

### 字段说明

| 字段 | 必须 | 说明 |
|------|:----:|------|
| `skill` | ✅ | 子 skill 名称 |
| `status` | ✅ | `ok` = 成功 / `error` = 执行错误 / `blocked` = 需要人工介入 |
| `data_type` | ✅ | workflow-extractor 首次确定，其他 skill 透传 |
| `summary` | ✅ | 子 skill 特定的摘要信息 |
| `artifacts` | ✅ | 生成的文件列表（相对 workdir 路径） |
| `warnings` | ✅ | INFO / WARNING / ERROR 三级警告 |
| `next_action` | ✅ | `proceed` / `human_decision_required` / `retry` / `abort` |
| `blocking_issues` | ❌ | 仅 status=blocked 时有值 |

---

## 编排决策树

```
主 skill 收到子 skill 返回值后:

if skill == "data-validator":
    if feasibility == "FEASIBLE":
        → 数据 + 元数据 + 分组标签齐全，sample ↔ FASTQ 映射清晰
        → 如果 raw_data_path 未提供 → 告知用户数据源，询问: "自动下载?" 或 "提供本地路径?"
        → 如果 metadata_path 未提供 → 告知用户找到了 metadata，确认分组信息
    elif feasibility == "PARTIALLY_FEASIBLE":
        → 列出缺失项，询问: "继续有限复现?" 或 "直接生成报告?"
    elif feasibility == "NOT_FEASIBLE":
        → 跳过 env-manager + template-generator + execution-engine
        → 直接调用 report-analyzer

if status == "ok" and next_action == "proceed":
    → 更新 session.yaml (current_skill, skills_completed)

    → 检查 dry_run 模式:
        if skill == "template-generator" and session.dry_run:
            → 展示所有生成的脚本清单（文件名 + 类型 + 简要说明）
            → 暂停，等待用户审阅
            → 用户选项:
                "/continue"     → 继续 execution-engine
                "change Q3 to X" → 修改 Level 3 决策 → 重新 template-generator
                "re-extract"    → 回环到 workflow-extractor
                "abort"         → 停止流程

    → 调用下一个子 skill（线性推进）

elif status == "blocked":
    → 展示 blocking_issues 给用户
    → 收集用户回答
    → 写入 human_decisions.yaml
    → 重新调用同一个子 skill，传入 action=continue

elif status == "error":
    → 检查 warnings 中的 ERROR 级别信息
    → 根据 error_type 查询回环决策表
    → 自动决策:
        RECOVERABLE → 重试（最多 3 次，指数退避）
        FIXABLE     → 尝试自动修复后重试
        PARAMETER_ERROR → 回环到对应子 skill
        FATAL       → 询问用户是否跳过 / 中止
    → 同一回环路径 2 次失败 → 停止并询问用户

elif next_action == "retry":
    → 重新调用同一个子 skill（使用相同参数）

elif next_action == "abort":
    → 更新 session.yaml (status="failed")
    → 更新 history.yaml (status="failed")
    → 停止流程，保存所有中间产出的文件

全部子 skill 完成后:
    → 更新 session.yaml (status="completed", completed_at=now)
    → 更新 history.yaml (status="completed", verdict=report-analyzer 的 global_verdict)
```

---

## workflow-extractor 返回后的特殊处理

### paper_meta.yaml 校验

workflow-extractor 返回 ok 后、推进到 env-manager 之前，主 skill 必须校验 `paper_meta.yaml`：

```
1. 检查必填字段是否齐全:
   paper_id, paper_title, data_type, host, sample_count, 
   sequencing_platform, paired_end, canonical_steps

2. 检查枚举值是否合法:
   data_type ∈ {16S, SMG, multi_omics, metabolomics, other}
   host       ∈ {human, mouse, rat, other}

3. 检查每个 canonical_step 必填字段:
   step_id, canonical_name, source, reason, phase

4. 检查 canonical_name 是否在 pool.yaml 的 tools section 中存在
   (NOT_IN_POOL 除外)

如果校验失败:
  → 列出缺失/非法字段
  → 重新调用 workflow-extractor，传入缺失字段让 AI 补全
  → 最多重试 2 次，仍失败则提示用户手动检查
```

校验方式：`python3 -c "import yaml; ..."` 读 YAML 后做字段检查，不要仅靠 AI 肉眼。

### NOT_IN_POOL 步骤反馈

当 workflow-extractor 返回的 summary 中 `not_in_pool_steps > 0`，或 paper_meta.yaml 中任何 step 的 `canonical_name == "NOT_IN_POOL"` 时：

```
主 skill 必须向用户展示:

  ⚠️  N analysis steps could not be matched to pool.yaml:
  
  | Step | Paper Tool | Description |
  |------|-----------|-------------|
  | X    | ToolX v1.2 | [reason 中的描述] |
  
  These steps will be SKIPPED during execution.
  
  Options:
    [a] Proceed anyway (skip these steps)
    [b] Add ToolX to pool.yaml first, then restart workflow-extractor
    [c] Abort

收集用户选择:
  - 选 [a] → 记录 warning，继续流程
  - 选 [b] → 等待用户修改 pool.yaml，重新调用 workflow-extractor
  - 选 [c] → abort
```

同时更新 env-manager 和 template-generator：遇到 `canonical_name == "NOT_IN_POOL"` 的 step 直接跳过，不创建环境也不生成脚本。

---

## 错误回环决策表

| 错误类型 | 根因 | 回环路径 |
|---------|------|---------|
| RECOVERABLE (耗尽) | 网络/临时错误 | 不自动回环，询问用户 |
| FIXABLE | OOM / 缺包 / 权限 | 调整参数重试 或 env-manager → template-generator |
| PARAMETER_ERROR | 上游文件缺失 | execution-engine (rescan) |
| PARAMETER_ERROR | 脚本参数错误 | template-generator → execution-engine |
| PARAMETER_ERROR | Level 3 决策冲突 | 主 skill 重新收集 → template-generator |
| FATAL | 工具 segfault | env-manager (重建环境) → template-generator → execution-engine |
| FATAL | 数据库损坏 | env-manager (重下数据库) → execution-engine |
---

## 配置文件

| 文件 | 用途 | 维护者 |
|------|------|:------:|
| `pool.yaml` | 工具池 + command_hints + 环境 recipe | 设计者 |
| `databases.yaml` | 默认数据库列表（三种类型） | 设计者 |

- `pool.yaml` 的 `tools` section 定义每个 canonical step 的默认工具、版本、command_hints
- `pool.yaml` 的 `environments` section 定义每个环境的 recipe 命令
- `pool.yaml` 的 `tool_metadata` section 定义平台工具、内部依赖、多角色工具
- `databases.yaml` 仅记录默认数据库，AI 运行时查询具体版本和下载地址

---

## 设计规范

| 规范文件 | 内容 |
|---------|------|
| `specs/SUB_SKILL_PROTOCOL.md` | 子 skill 调用协议、数据流、workdir schema |
| `specs/LEVEL3_DECISIONS.md` | Level 3 决策交互格式、AI 推荐知识库 |
| `specs/ENV_MANAGER.md` | 环境命名、6 种场景、recipe 系统、数据库三种类型 |
| `specs/CHECKPOINT_SPEC.md` | checkpoint/.manifest 机制、恢复扫描、边界情况 |
| `specs/ERROR_HANDLING.md` | 4 类错误、重试策略、回环决策 |

---

## 快速开始

### 首次使用

在 Claude Code 中输入以下命令唤醒 skill：

```
/microbiome-reproduction
```

skill 会展示功能说明并提示输入：
- `pdf_path` — 论文 PDF 路径（必需）
- `workdir` — 工作目录（必需，空目录或新建）
- `raw_data_path` — 原始 FASTQ 数据目录（可选，不提供则自动全网搜索）
- `supplementary_pdf_path` — 补充材料 PDF（可选）
- `cpu` — CPU 核心数（可选，默认 1）
- `执行模式` — Full pipeline（默认全程跑）或 Dry run（生成脚本后暂停审阅）

如果未提供 raw_data_path，workflow-extractor 完成后会自动调用 data-validator 搜索公开数据库判断数据可行性。数据充足时询问是否自动下载。

### 恢复中断的运行

```
/microbiome-reproduction --workdir /data/projects/paper_xxx
```

如果 workdir 中已有 session.yaml（状态为 "in_progress"），skill 自动检测中断点并恢复。

### 查看历史运行记录

```bash
cat ~/.claude/skills/microbiome-reproduction/history.yaml
```

### 首次部署准备

修改 `databases.yaml` 中的 `db_root` 为实际数据库存储路径。

```bash
# 编辑 databases.yaml
db_root: "/data/databases"
```
