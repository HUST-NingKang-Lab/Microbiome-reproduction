# batch-surveyor

## 职责

批量扫描 PDF 目录，对每篇调用 workflow-extractor（`extract_auto`），聚合结果为 TSV。

**不含任何论文分析逻辑。分析全部由 workflow-extractor 完成。** 本 skill 只做：遍历目录 → 调 workflow-extractor → 读产出文件 → 写 TSV 行。

---

## 输入

- `pdf_dir`：PDF 目录路径
- `workdir`：输出目录

---

## 输出

```
workdir/batch_survey_results.tsv
workdir/batch_checkpoint.json
```

---

## 一、启动流程

```
1. 不询问 raw_data_path / metadata_path / cpu（批量模式，全部默认 null）

2. 检查 batch_checkpoint.json 是否存在 → 恢复断点

3. 扫描 pdf_dir，过滤 .pdf，解析文件名

4. 分批（每批 5 篇），并行处理

5. 每篇处理完 → 追加 TSV → 更新 checkpoint

6. 全部完成 → 输出统计
```

---

## 二、非研究文章预过滤

此逻辑由**主 skill 在 OCR 阶段执行**（主 skill 有 Bash 权限，batch-surveyor 无执行能力）。详见主 SKILL.md 批量审查模式 > 执行流程 > ocr_one()。

综述、教育案例等文章在 OCR 后通过关键词匹配检测，命中后直接写入 TSV（`data_type=other, tier=MINIMALLY_SPECIFIED`），不进入 Agent 队列。实测约 35% 的论文被过滤。

---

## 三、单篇处理流程

对每篇 PDF（非综述），通过 Agent 执行 workflow-extractor `extract_auto` 逻辑：

```
Agent 调用:
  输入: PDF 路径 + PMCID（从文件名解析）
  
  Agent 必须执行（不可跳过）:
    步骤 0: pdftotext 提取文本（用 Bash）
            → 文本行数 < 100 → pdftoppm + tesseract OCR
            → OCR 也失败 → 返回 PDF_UNREADABLE
    
    步骤 1-3: 三遍阅读（同 workflow-extractor）
            → 提取 data_type, journal, doi, year, accession
            → 评估 Specification Tier + Gap Inventory
            → 评估 Writing Clarity (A/B/C/D/F)
            → 收集 Level 3 问题（自动选答案，记录为 AUTO_RESOLVED）
    
    步骤 4: 返回 extract_auto JSON
  
  关键约束:
    - 禁止弹窗询问用户（AskUserQuestion 禁用）
    - 禁止等待用户输入
    - Level 3 问题: AI 自选推荐答案 + 记录问题文字
    - 补充材料引用: 标记 SUPPLEMENTARY_UNAVAILABLE，继续
    - 超时: 不限时
```

## 四、Agent 返回格式

Agent 完成后返回 JSON（在消息体内，不写文件）：

```json
{
  "paper_meta": {
    "paper_id": "...", "pmid": "...", "title": "...", "doi": "...",
    "year": 2025, "journal": "...", "host": "human",
    "data_type": "16S", "sample_count_reported": 180,
    "sequencing_platform": "Illumina MiSeq", "paired_end": true,
    "bioproject_accession": "PRJNA1037753", "accession_type": "BioProject",
    "accession_url": "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA1037753",
    "first_affiliation": "State Key Laboratory of Animal Nutrition, China Agricultural University, Beijing, China",
    "country": "China"
  },
  "workflow": {
    "total_steps": 7,
    "summary": "QC(fastp)→Taxonomy(QIIME2/DADA2)→Alpha(vegan)→Beta(vegan)→Diff(LEfSe)",
    "has_diff_abundance": true, "has_ml": false, "has_functional": false
  },
  "assessment": {
    "specification_tier": "MOSTLY_SPECIFIED",
    "gap_profile": "C:0 M:2(QIIME2 unversioned,HOMD unversioned) m:1(filtering params missing) / 7 steps",
    "tools_profile": "total:7 versioned:4 unversioned:3",
    "databases_profile": "total:2 versioned:1 unversioned:1",
    "clarity_profile": "A:2 B:3 C:1 D:1 F:0 / 7 steps",
    "tier_justification": "0 critical + 2 moderate (QIIME2/HOMD unversioned) → MOSTLY_SPECIFIED"
  },
  "data": {
    "summary": "PRJNA1037753 | BioProject | 100 runs Illumina MiSeq PE250",
    "github_found": false, "github_url": ""
  },
  "claims": {
    "summary": "7 claims (2 CORE + 5 SUPPORTING)"
  },
  "level3": {
    "profile": "tool_choice:0 version:2 params:1 / 7 steps",
    "questions_summary": "Q1: QIIME2 version not specified | Q2: HOMD version not specified"
  },
  "reproducibility_verdict": "Data (PRJNA) and tools mostly complete, 2 missing versions and 1 missing param, full reproduction feasible",
  "status": "ok",
  "error": null
}
```

失败时 `status="error"`，`error` 为以下之一：
- `PDF_UNREADABLE` — 文件损坏/加密
- `OCR_FAILED` — pdftotext + tesseract 均失败
- `NO_METHODS` — 不含 Methods 章节
- `EXTRACTION_ERROR` — 分析过程异常

---

## 五、TSV 写入

每篇处理完追加一行。output_tsv 不存在时先写表头。

**TSV 列**（共 38 列）：

```
paper_id  pmid  journal  year  doi  title  data_type  host
sample_count_reported  sequencing_platform  paired_end
total_steps  specification_tier  gap_profile
tools_profile  databases_profile  clarity_profile  workflow_summary
has_diff_abundance  has_ml  has_functional  bioproject_accession
accession_type  accession_url  first_affiliation  country
data_summary  github_found  github_url
claims_summary  level3_profile  level3_questions_summary
tier_justification  reproducibility_verdict  status  error_type
retry_count  runtime_seconds
```

### 列值映射

主 skill 从 Agent JSON 提取字段写入对应 TSV 列：

```
JSON 路径                                   → TSV 列
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
paper_meta.paper_id                        → paper_id
paper_meta.pmid                            → pmid
paper_meta.journal                         → journal
paper_meta.year                            → year
paper_meta.doi                             → doi
paper_meta.title                           → title
paper_meta.data_type                       → data_type
paper_meta.host                            → host
paper_meta.sample_count_reported           → sample_count_reported
paper_meta.sequencing_platform             → sequencing_platform
paper_meta.paired_end                      → paired_end
paper_meta.bioproject_accession            → bioproject_accession
paper_meta.accession_type                  → accession_type
paper_meta.accession_url                   → accession_url
paper_meta.first_affiliation                → first_affiliation
paper_meta.country                          → country
workflow.total_steps                       → total_steps
workflow.summary                           → workflow_summary
workflow.has_diff_abundance                → has_diff_abundance
workflow.has_ml                            → has_ml
workflow.has_functional                    → has_functional
assessment.specification_tier              → specification_tier
assessment.gap_profile                     → gap_profile
assessment.tools_profile                   → tools_profile
assessment.databases_profile               → databases_profile
assessment.clarity_profile                 → clarity_profile
assessment.tier_justification              → tier_justification
data.summary                               → data_summary
data.github_found                          → github_found
data.github_url                            → github_url
claims.summary                             → claims_summary
level3.profile                             → level3_profile
level3.questions_summary                   → level3_questions_summary
reproducibility_verdict                    → reproducibility_verdict
status                                     → status
error                                      → error_type
retry_count（主 skill 维护）               → retry_count
runtime_seconds（主 skill 计时）           → runtime_seconds
```

---

## 六、自推进并发（强制规范）

### 6.0 执行方式（唯一允许的方法）

**Agent 工具是唯一允许的并发执行方式。** 每篇论文的分析必须通过 `Agent` 工具启动：

```
subagent_type: "general-purpose"
run_in_background: true
```

**绝对禁止使用以下方法启动分析任务：**

| 禁止方法 | 原因 |
|----------|------|
| `EnterWorktree` / `git worktree` | 创建隔离 git 分支，与批量数据目录结构不兼容 |
| `claude -p` / `claude --print` CLI | 启动独立进程，无法接收完成通知，无法维持稳态 |
| `isolation: "worktree"` | Agent 参数，同样导致 git worktree 问题 |
| shell 方式启动外部 Claude 进程 | 无法集成到会话通知系统 |

不允许设置 `isolation` 参数。

### 6.1 并发模型

核心原则：**不等待**。启动 Agent 后立即进入下一轮，Agent 在后台异步运行。

```
启动阶段（快速填满 5 并发）:
  同一轮对话中连续发起 5 个 Agent(background) 调用
  不等待任何一个 Agent 完成
  → 5 个 Agent 在后台真正并发运行

稳态维持（完成一个，立即补一个）:
  收到 <task-notification status="completed">:
    → 从 result 字段提取 JSON
    → Bash printf 追加一行到 TSV
    → 更新 checkpoint
    → 从队列取下一篇 → Agent(background=true) 启动替补
  禁止用 TaskOutput 读取 .output 文件（JSONL transcript 会爆上下文）

失败处理:
  - 成功 → 追加 TSV → update checkpoint
  - 失败 + retry < 3 → 重新排队
  - 失败 + retry = 3 → 追加 TSV 一行（status=FAILED）

收尾: 队列空 + 全部 Agent 完成 → 输出统计
```

---

## 七、断点

`batch_checkpoint.json`：

```json
{
  "pdf_dir": "/data/papers/",
  "output_tsv": "/data/output/batch_survey_results.tsv",
  "updated_at": "2026-06-08T14:32:15",
  "total": 10023, "completed": 1523, "failed": 12, "pending": 8488,
  "papers": {
    "smith_2023": {"status": "done", "runtime_s": 38},
    "jones_2022": {"status": "failed", "retries": 3, "error_type": "OCR_FAILED"},
    "wang_2023":  {"status": "pending"}
  }
}
```

每篇完成或失败后立即更新。

---

## 八、进度输出

```
[1524/10023] smith_2023   OK      (MOSTLY_SPECIFIED, 38s)
[1525/10023] jones_2022   FAILED  (OCR_FAILED)
[1526/10023] wang_2023    OK      (FULLY_SPECIFIED, 52s)

=== Batch Complete ===
Completed: 9987  Failed: 36  Total: 89h 23m
```

---

## 设计规范

- 不修改 workflow-extractor 的分析逻辑
- 不经过主 skill 的初始化询问（raw_data_path, metadata_path 等默认 null）
- Agent 必须用 Bash 跑 OCR（pdftotext → tesseract fallback）
