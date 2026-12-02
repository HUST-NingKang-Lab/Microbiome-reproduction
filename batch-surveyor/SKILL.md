# batch-surveyor

## Responsibilities

Scan a directory of PDFs in bulk, invoke workflow-extractor (`extract_auto`) for each paper, and aggregate the results into a TSV file.

**This skill contains no paper-analysis logic. All analysis is performed by workflow-extractor.** This skill only traverses the directory → invokes workflow-extractor → reads the output → writes TSV rows.

---

## Inputs

- `pdf_dir`: path to the PDF directory
- `workdir`: output directory

---

## Outputs

```
workdir/batch_survey_results.tsv
workdir/batch_checkpoint.json
```

---

## 1. Startup Workflow

```
1. Do not ask for raw_data_path / metadata_path / cpu (all default to null in batch mode)

2. Recover any pending result write; read or initialize batch_checkpoint.json.
3. Scan PDFs in stable order and parse filenames. Initialize total and queue records. Preserve retry counters and verified terminal rows; requeue changed inputs or terminal records whose TSV row is missing. Skip failures that exhausted three retries for the same source.

4. Use a rolling queue of up to five active papers within available capacity

5. After each paper is processed → append to the TSV → update the checkpoint

6. After all papers are complete → output summary statistics
```

---

## 2. Prepare text and determine article type

Run `python "<package root>/scripts/batch_text.py" PDF WORKDIR` on the extraction host. Its two output lines are the source fingerprint and the text path to pass to the worker. Native extraction uses pdftotext or a Python interpreter with a compatible pypdf installation; page OCR uses pdftoppm and Tesseract (directly or via env_tesseract). If the source is unreadable or OCR is unavailable, record the applicable error. A host with equivalent PDF tools can prepare the same page-indexed text and fingerprint.

The orchestrator prepares each PDF once in workdir/.tmp/batch_ocr/. Key the cache by the PDF content fingerprint and extraction settings; reuse only complete, quality-checked text. Prefer native PDF text. Render and OCR unreadable pages only; retain page boundaries for evidence. Publish cache files by atomic replacement. Prefetch up to 50 papers, with at most ten extraction jobs and within available resources. Replenish prefetch when fewer than 20 prepared papers remain. Keep cached text through interruptions.

Skip a non-research article only when the publication type, title or abstract establishes the classification and the design supports it. Record the reason in the verdict and use the established other/MINIMALLY_SPECIFIED export convention. A keyword in background text or references is insufficient. Send ambiguous cases to the analysis queue.

## 3. Per-Paper Workflow

For each PDF that is not a review, use an Agent to execute the workflow-extractor `extract_auto` logic:

```
Agent invocation:
  Input: prepared text path, paper_id, PDF filename and the [worker prompt](AGENT_PROMPT.md). Use the workflow-extractor extract_auto rules. Workers return results without touching shared files.
  
  The Agent must perform all of the following (none may be skipped):
    Step 0: Read the validated text supplied by the orchestrator. Report an unreadable source explicitly.

    Steps 1-3: Three-pass reading (as defined by workflow-extractor)
            → Extract data_type, journal, doi, year, and accession
            → Assess the Specification Tier + Gap Inventory
            → Assess Writing Clarity (A/B/C/D/F)
            → Collect Level 3 questions (select answers automatically and record them as AUTO_RESOLVED)
    
    Step 4: Return extract_auto JSON
  
  Critical constraints:
    - Never open a prompt asking the user a question (AskUserQuestion is disabled)
    - Never wait for user input
    - Level 3 questions: the AI selects the recommended answer and records the question text
    - Supplementary-material references: mark as SUPPLEMENTARY_UNAVAILABLE and continue
    - Timeout: no time limit
```

## 4. Agent Return Format

When finished, the Agent returns JSON in the message body rather than writing a file:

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

On failure, set `status="error"`; `error` must be one of the following:
- `PDF_UNREADABLE` — the file is corrupted or encrypted
- `OCR_FAILED` — both pdftotext and tesseract failed
- `NO_METHODS` — no Methods section is present
- `EXTRACTION_ERROR` — an exception occurred during analysis

---

## 5. Writing the TSV

Use one coordinator per workdir. Save each terminal worker response as JSON, including paper_meta.paper_id, source_fingerprint, retry_count and runtime_seconds. Run `python "<package root>/scripts/batch_result.py" WORKDIR RESULT_JSON` for each terminal response. It maintains the 38-column UTF-8 TSV and checkpoint; supplying the same paper_id replaces its previous result. For an intermediate failure, persist its retry count atomically in the checkpoint and requeue. Before resuming run `python "<package root>/scripts/batch_result.py" WORKDIR --recover` to finish any interrupted write. Preserve paper IDs from legacy checkpoints; for new papers without a unique accession use a stable relative path. Do not conflate distinct PDFs that share a basename. Reprocess a changed source fingerprint and replace its row.

**TSV columns** (38 total):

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

### Column Mapping

The main skill extracts fields from the Agent JSON and writes them to the corresponding TSV columns:

```
JSON path                                   → TSV column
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
retry_count (maintained by the main skill)  → retry_count
runtime_seconds (timed by the main skill)   → runtime_seconds
```

---

## 6. Self-Advancing Concurrency (Mandatory)

### 6.0 Execution Method (the Only Permitted Method)

**The Agent tool is the only permitted method for concurrent execution.** Analysis of each paper must be launched with the `Agent` tool:

```
subagent_type: "general-purpose"
run_in_background: true
```

**Never launch analysis tasks using any of the following methods:**

| Prohibited method | Reason |
|----------|------|
| `EnterWorktree` / `git worktree` | Creates an isolated Git branch, which is incompatible with the batch-data directory structure |
| `claude -p` / `claude --print` CLI | Starts an independent process that cannot deliver completion notifications or maintain a steady state |
| `isolation: "worktree"` | An Agent parameter that causes the same Git-worktree problem |
| Starting an external Claude process from the shell | Cannot integrate with the session notification system |

Do not set the `isolation` parameter.

### 6.1 Concurrency Model

Core principle: **do not wait**. Immediately proceed to the next cycle after launching an Agent; Agents run asynchronously in the background.

```
Startup phase (quickly fill all five concurrency slots):
  Launch up to five background Agents, bounded by the pending queue and available capacity
  Do not wait for any Agent to finish
  → Active Agents process separate papers concurrently

Steady-state maintenance (replace each Agent immediately after it finishes):
  Upon receiving <task-notification status="completed">:
    → Extract JSON from the result field
    → Persist the terminal result using the batch result writer in Section 5
    → Update the checkpoint
    → Take the next paper from the queue → launch its replacement with Agent(background=true)
  Do not use TaskOutput to read .output files (the JSONL transcript would overwhelm the context)

Failure handling:
  - Success → append to the TSV → update the checkpoint
  - Failure + retry < 3 → requeue
  - Failure + retry = 3 → append one TSV row (status=FAILED)

Completion: queue empty + all Agents finished → output summary statistics
```

---

## 7. Checkpoints

`batch_checkpoint.json`:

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

Update immediately after each paper succeeds or fails.

---

## 8. Progress Output

```
[1524/10023] smith_2023   OK      (MOSTLY_SPECIFIED, 38s)
[1525/10023] jones_2022   FAILED  (OCR_FAILED)
[1526/10023] wang_2023    OK      (FULLY_SPECIFIED, 52s)

=== Batch Complete ===
Completed: 9987  Failed: 36  Total: 89h 23m
```

---

## Design Requirements

- Do not modify workflow-extractor's analysis logic
- Skip the main skill's initialization questions (raw_data_path, metadata_path, and similar fields default to null)
- The orchestrator owns text extraction; each worker reuses the prepared text.
