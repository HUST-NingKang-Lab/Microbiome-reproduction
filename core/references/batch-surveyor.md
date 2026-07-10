# Batch survey module


## 目录

- 职责
- 输入和输出
- 启动流程
- 单篇流程
- 结构化结果
- TSV schema
- 并行策略
- Checkpoint schema

## 职责

扫描 PDF 目录，对每篇执行 `workflow-extractor` 的 `extract_auto` 逻辑，把方法完整度、数据/代码可得性和复现难度汇总为 TSV。此模式不下载 FASTQ、不创建环境、不生成或执行复现脚本。

## 输入和输出

输入：

- `pdf_dir`：PDF 目录。
- `workdir`：输出目录。
- 可选过滤条件：期刊、年份、文件名模式。

输出：

```text
workdir/batch_survey_results.tsv
workdir/batch_checkpoint.json
workdir/.tmp/batch_ocr/
```

所有临时文件都放在 `workdir/.tmp/batch_ocr/`，不要硬编码 `/tmp`。

## 启动流程

1. 验证 `pdf_dir` 和 `workdir`。
2. 读取或新建 `batch_checkpoint.json`。
3. 扫描扩展名为 `.pdf` 的文件，形成稳定排序的队列。
4. 跳过 checkpoint 中已成功完成的论文；失败未达到 3 次的论文可重试。
5. 对每篇提取文本并运行下方单篇流程。
6. 每篇结束后立即原子更新 TSV 和 checkpoint。
7. 队列结束后输出成功、失败、跳过和各 tier 的统计。

## 单篇流程

### 1. 文本提取

优先使用当前环境可用的 PDF 文本提取能力。若正文过短或明显为空，再使用页面渲染和 OCR。PDF 加密、损坏或 OCR 仍为空时返回明确错误，不把文件名信息伪装成正文证据。

### 2. 文章类型判断

结合标题、摘要、Methods、数据可用性和研究设计判断是否为原创研究。关键词只能作为线索，不能仅凭 “review” 等单个词误判。非原创研究可记录为 `data_type=other` 和 `MINIMALLY_SPECIFIED`，并在 verdict 中说明原因。

### 3. 自动解析

读取 [workflow-extractor.md](workflow-extractor.md)，使用 `extract_auto` 规则：

- 不向用户逐篇提问。
- Level 3 问题采用有依据的推荐值，并标记 `AUTO_RESOLVED`。
- 缺少补充材料时标记 `SUPPLEMENTARY_UNAVAILABLE`。
- 只生成批量汇总所需的结构化结果，不生成完整复现工作目录。
- 所有事实必须来自该论文、可靠外部来源或明确标注的推断。

### 4. 外部核实

需要确认 DOI、PMID、accession 或代码仓库时，使用当前可用的互联网检索能力。优先 Crossref/PubMed、出版商、NCBI/ENA/GEO 和论文声明的代码仓库。无法联网时保留为空并注明 `NOT_VERIFIED`，不要猜测。

## 结构化结果

每篇结果使用以下字段；字符串写入 TSV 前移除制表符和换行，保留 UTF-8。

```json
{
  "paper_meta": {
    "paper_id": "",
    "pmid": "",
    "title": "",
    "doi": "",
    "year": 0,
    "journal": "",
    "host": "other",
    "data_type": "other",
    "sample_count_reported": 0,
    "sequencing_platform": "",
    "paired_end": null,
    "bioproject_accession": "",
    "accession_type": "NONE",
    "accession_url": "",
    "first_affiliation": "",
    "country": ""
  },
  "workflow": {
    "total_steps": 0,
    "summary": "",
    "has_diff_abundance": false,
    "has_ml": false,
    "has_functional": false
  },
  "assessment": {
    "specification_tier": "MINIMALLY_SPECIFIED",
    "gap_profile": "C:0 M:0 m:0 / 0 steps",
    "tools_profile": "total:0 versioned:0 unversioned:0",
    "databases_profile": "total:0 versioned:0 unversioned:0",
    "clarity_profile": "A:0 B:0 C:0 D:0 F:0 / 0 steps",
    "tier_justification": ""
  },
  "data": {"summary": "", "github_found": false, "github_url": ""},
  "claims": {"summary": ""},
  "level3": {"profile": "", "questions_summary": ""},
  "reproducibility_verdict": "",
  "status": "ok",
  "error": null
}
```

枚举约束：

- `host`: `human`, `mouse`, `rat`, `plant`, `soil`, `marine`, `other`。
- `data_type`: `16S`, `SMG`, `multi_omics`, `metabolomics`, `other`。
- `accession_type`: `BioProject`, `SRA`, `GEO`, `ENA`, `NONE`。
- `specification_tier`: `FULLY_SPECIFIED`, `MOSTLY_SPECIFIED`, `PARTIALLY_SPECIFIED`, `MINIMALLY_SPECIFIED`。
- `status`: `ok` 或 `error`。
- `error`: `PDF_UNREADABLE`, `OCR_FAILED`, `NO_METHODS`, `EXTRACTION_ERROR` 或 `null`。

## TSV schema

固定使用 38 列：

```text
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

其中 `retry_count` 和 `runtime_seconds` 由编排器维护，其余字段从结构化结果映射。写入时保证列数恒定；缺失值用空字符串，不能改变表头。

## 并行策略

默认顺序处理。只有用户明确要求子代理、委派或并行处理时才使用协作能力：

1. 按当前会话允许的并发上限分配论文，不硬编码并发数。
2. 每个任务只获得目标 PDF、必要的提取规则和结果 schema。
3. 任务不得下载大型数据、修改原 PDF 或写共享 TSV。
4. 编排器接收结构化结果后串行写 TSV 和 checkpoint，避免竞争。
5. 不读取或拼接子任务的内部 transcript；只处理其最终结果。

## Checkpoint schema

```json
{
  "schema_version": 1,
  "pdf_dir": "absolute path",
  "output_tsv": "absolute path",
  "papers": {
    "paper-id": {
      "path": "absolute PDF path",
      "status": "pending",
      "retry_count": 0,
      "error": null,
      "updated_at": "ISO-8601 timestamp"
    }
  }
}
```

使用临时文件加原子替换更新 checkpoint。恢复时校验 PDF 路径和文件指纹；文件发生变化时重新处理。
