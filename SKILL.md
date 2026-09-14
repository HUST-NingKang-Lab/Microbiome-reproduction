---
name: microbiome-reproduction
description: Reproduce, inspect, audit, or batch-survey microbiome research papers from PDF and optional supplementary files, raw FASTQ data, and sample metadata. Use when Codex needs to extract a 16S, shotgun metagenomics, metabolomics, or multi-omics workflow; assess data and metadata availability; prepare Conda environments and reference databases; generate and run reproducible analysis scripts; compare outputs with published biological claims; resume an interrupted reproduction; or critically audit microbiome methods, figures, and source data.
---

# Microbiome Paper Reproduction System

## Role

This skill is a **pure orchestrator**. It contains no implementation logic. Its sole responsibilities are to:

1. **Initialize the session** — collect user input, validate paths, and record run history
2. Invoke subskills in the correct order
3. Process subskill return values
4. Pause and collect answers when human decisions are required
5. Determine the loopback path when errors occur

---

## 1. Initialization

### 1.0 Route by `action`

```
First check the `action` parameter at startup:

  action=reproduce (default):
    → Enter the interactive initialization in 1.1 (collect pdf_path, workdir, raw_data_path, metadata_path, etc.)
    → Proceed through the reproduction pipeline normally

  action=batch_survey:
    → Skip all interactive steps in 1.1–1.5
    → Do not ask for raw_data_path / metadata_path / cpu / execution mode
    → Read the pdf_dir + workdir parameters and execute the "Batch Survey Mode" workflow below
```

### 1.1 Confirm Use + Collect Input

When first invoked (`action=reproduce`), show the following information and collect the required input:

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

### 1.2 Input Validation

```
1. Check that the `pdf_path` file exists and is readable:
   - The filename may contain Unicode characters (such as smart quotes '' or an em dash —)
   - If exact path matching fails, try glob wildcard matching
   - If that still fails, ask the user to check or rename the file
2. Check the `workdir` path:
   - Does not exist → create it
   - Exists but is not empty → ask whether to continue (this may be a recovery scenario)
   - Exists and is empty → proceed normally
3. Check `raw_data_path` (if provided):
   - Confirm that the directory exists
   - Confirm that it contains `.fastq` or `.fastq.gz` files
   - Count the files at a basic level
   - If omitted → set it to null; data-validator will search for FASTQ
4. Check `metadata_path` (if provided):
   - Confirm that the file exists and is readable
   - Confirm that it is TSV or CSV
   - Confirm that it contains a `sample_id` column and at least one grouping-related column (such as group/diagnosis/condition)
   - If omitted → set it to null; data-validator will search for metadata
5. Determine the data-validator trigger mode:
   raw_data_path ✓ + metadata_path ✓ → data-validator validates the existing metadata; skip data-downloader
   raw_data_path ✓ + metadata_path ✗ → data-validator searches only for metadata (not FASTQ)
   raw_data_path ✗ + metadata_path ✓ → data-validator searches for FASTQ + validates metadata
   raw_data_path ✗ + metadata_path ✗ → data-validator searches for everything
6. `cpu` defaults to 1; the user may override it
7. `dry_run` defaults to false. If true:
   → Pause the pipeline after template-generator completes
   → The user reviews all scripts under `05_commands/`
   → After confirmation, continue to execution-engine, or loop back to modify an earlier skill
```

### 1.3 Write `session.yaml`

After validation succeeds, write a record of this run to the root of `workdir`:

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

### 1.4 Update Global History

Append one record to `~/.claude/skills/microbiome-reproduction/history.yaml`:

```yaml
sessions:
  - session_id: "paper_20260527_153000"
    created_at: "2026-05-27 15:30:00"
    pdf_path: "/data/papers/microbiome_paper.pdf"
    workdir: "/data/projects/paper_xxx"
    status: "in_progress"
```

Create the file if it does not exist.

### 1.5 Detect Recovery Scenarios

```
If the user-specified workdir already exists and contains session.yaml:
  → Read session.yaml
  → Check status:
      - "completed" → ask whether the user wants to rerun
      - "in_progress" → detect the interruption point and ask whether to resume
      - "failed" → detect the failure point and ask whether to retry
  → If resuming: skip completed subskills and start with the skill after last_completed_skill
```

After initialization, update `status` in session.yaml to `"running"` and begin the linear main workflow.

---

All implementation logic is provided by nine subskills (seven core + two conditional):

| Subskill | Responsibility | AI Role | Trigger |
|----------|----------------|---------|:------:|
| `workflow-extractor` | Deep paper interpretation + canonical workflow extraction + biological claims | Fully AI-led; do not conserve tokens | Automatic |
| `data-validator` | Web-wide data-completeness search + five-level in-depth checks + metadata content validation | AI searches multiple data sources, downloads metadata files, and extracts group labels | Automatic |
| `paper-audit` | Critical paper audit (conceptual novelty + computational methods + wet-lab experiment images) | AI multimodal figure review + in-depth WebSearch comparison | User-triggered |
| `data-downloader` | Automatically download FASTQ + supplementary materials (only with user authorization) | AI performs downloads, resumption, validation, and progress reporting | User-authorized |
| `env-manager` | Check/create/validate Conda environments + manage database downloads | AI handles exceptions (installation failures, URL discovery, version downgrades) | Automatic |
| `template-generator` | Generate executable scripts (.sh .R .py) | AI generates commands from command_hints + its own knowledge | Automatic |
| `execution-engine` | Stepwise execution + checkpoints + interruption recovery + branch scheduling | AI handles error diagnosis and loopbacks | Automatic |
| `report-analyzer` | Validate claims one by one + compare multiple branches + generate a reproduction report | AI determines consistency | Automatic |
| `batch-surveyor` | Scan a PDF directory in bulk and aggregate reproduction-difficulty assessments into TSV | Invoke workflow-extractor concurrently for five papers; fully automatic | User-triggered |

---

## Core Principles

1. **Biological Reproducibility ≠ Numerical Identity** — deviations caused by version/database differences are expected
2. **AI has full control** — AI is the decision-maker at every step, not merely a script executor
3. **`conda env list` is the single source of truth for tool availability** — do not maintain a separate registry
4. **Exchange all file paths through the conventional `workdir` structure** — subskills do not communicate directly
5. **No more than five Level 3 decisions** — mark any excess as TIER_C; Q6+ automatically use the AI recommendation
6. **The main skill determines loopbacks autonomously** — do not ask the user every time; ask only for critical decisions and after two failures
7. **The user prepares the data source** — this skill system is not responsible for obtaining raw data

---

## Workflow

### Linear Main Workflow

```
workflow-extractor  →  data-validator     →  [data-downloader]  →  env-manager  →  template-generator  →  execution-engine  →  report-analyzer
       │               (if raw_data_path            │ (download only with │                  │                      │                    │
       │                OR metadata_path             │                     │                  │                      │                    │
       │                not provided)                │                     │                  │                      │                    │
       ▼                    │                      │                     ▼                  ▼                      ▼                    ▼
  01_interpretation/   02_data_check/              │               04_env_check/     05_commands/           06_output/           07_report/
       │                    │                      │
       │              FEASIBLE?           Did the user say "download"?
       │              ├─ yes → ask about     ├─ yes → data-downloader
       │              │         download     └─ no → wait for a local path
       │              ├─ PARTIAL → ask user
       │              └─ NOT_FEASIBLE → go directly to report-analyzer
       │
       │     data-validator trigger modes:
       │       raw_data ✓ + metadata ✓ → skip
       │       raw_data ✓ + metadata ✗ → search only for metadata
       │       raw_data ✗ + metadata ✓ → search for FASTQ
       │       raw_data ✗ + metadata ✗ → search for everything
       │
       └──→ [paper-audit]  ← trigger only when the user says "audit" (independent parallel task, not part of the reproduction pipeline)
               │
               ▼
         03_audit_report/
```

**Key branches**:
- When data-validator determines FEASIBLE → give the user two options: automatic download or provide a local path
- data-downloader is not triggered automatically; the user must explicitly say "download"
- data-validator always runs (even if the user provided data) — at minimum, it must validate metadata group labels and the sample list
- Only data-downloader is skipped when the user has already provided FASTQ

### Loopback Paths

```
execution-engine error → main skill decides autonomously:

  PARAMETER_ERROR (missing upstream file)       → execution-engine (rescan)
  PARAMETER_ERROR (incorrect generated parameter) → template-generator
  FIXABLE (missing environment package/library) → env-manager → template-generator → execution-engine
  FATAL (tool segfault)                         → env-manager (rebuild environment) → execution-engine
  FATAL (corrupted database)                    → env-manager (redownload database) → execution-engine

  Any subskill returns blocked → main skill pauses and collects a human decision → invoke the same subskill again
  Any subskill returns error   → main skill checks blocking_issues → retry / repair / skip

The same loopback path still fails after two attempts → stop and ask the user
```

### Level 3 Decision Injection

```
workflow-extractor produces level3_queue.md
  → The main skill presents all questions at once (≤5, up to TIER_B)
  → The user answers (supports "accept all" / "Q1=b, Q2=0.15" / "explain Q3" formats)
  → Write to human_decisions.yaml
  → template-generator reads human_decisions.yaml and generates scripts
  → report-analyzer records the complete decision log
```

---

## Batch Survey Mode (`action=batch_survey`)

### Entry Point

The user starts it with `/microbiome-reproduction action=batch_survey pdf_dir=... workdir=...`.

### Differences from `reproduce` Mode

| | reproduce | batch_survey |
|------|-----------|-------------|
| Initialization dialog | Collect pdf_path, raw_data_path, metadata_path, cpu | **Skip all** (default null) |
| workflow-extractor | action=extract (interactive) | action=extract_auto (silent) |
| Level 3 decisions | Ask the user in a dialog | AI selects automatically; record as AUTO_RESOLVED |
| Supplementary materials | Ask the user to provide them | Mark SUPPLEMENTARY_UNAVAILABLE |
| Downstream pipeline | data-validator → env-manager → ... → report-analyzer | **Do not execute** |
| Output | 07_report/ | batch_survey_results.tsv |
| Concurrency | One paper | Self-advancing; naturally maintains five concurrent agents |
| Context | Shared throughout the full paper | Independent Agent per paper; destroy on completion |

### Execution Flow

```
1. Skip all initialization interactions in 1.1–1.5
2. Read pdf_dir + workdir
3. Check batch_checkpoint.json → resume from the checkpoint
4. Scan pdf_dir, filter for .pdf files, and parse filenames (Journal__Title__PMCID)
5. Create a temporary directory: mkdir -p /tmp/batch_ocr

6. OCR prefetch (in the main skill context, using Bash, ten papers in parallel):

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
     # Detect non-research articles (scan the first 500 lines):
     local h=$(head -500 /tmp/batch_ocr/$pid.txt)
     if echo "$h" | grep -qiE "(Review Article|Narrative Review|Systematic Review|literature review|Mini.?Review|Review Paper|this review|Educational Case|Case Report|Clinical Case Study)"; then
       echo "NON_RESEARCH" > /tmp/batch_ocr/${pid}_type
     fi
   }

   Prefetch OCR for 50 papers at a time, in parallel groups of ten. Write papers marked NON_RESEARCH directly to the TSV and skip them; do not send them to an Agent.

7. Self-advancing Agent loop (fully automated; no dialogs and no waiting for user confirmation):

   Core principle: do not wait. Start the next iteration immediately after launching an Agent, regardless of whether it has finished.
   Agents run asynchronously in the background and return results through notifications when complete.

   Launch phase (quickly fill all five concurrent slots):
     Each conversation turn: take one paper from the queue → launch one Agent (asynchronous background task)
     Repeat for five consecutive turns without waiting for earlier Agents to finish
     → Five Agents genuinely run concurrently in the background

   Steady-state maintenance (replace each completed Agent immediately):
     Whenever an Agent completion notification arrives:
       1. Parse JSON → append one TSV row → update checkpoint → remove temporary files
       2. Take the next paper from the queue → launch a new Agent (fill the open slot)
     If the queue has < 20 items and PDFs remain without OCR → replenish via OCR prefetch

   Finalization: queue empty + all Agents complete → output statistics → finish
```

### Agent Launch Requirements (Mandatory)

**Agents are the only permitted mechanism for concurrent execution. Never use any other method to launch analysis tasks.**

#### Agent Tool Parameters

Every analysis Agent must call the `Agent` tool with the following parameters:

```
subagent_type: "general-purpose"
run_in_background: true
```

Do not set the `isolation` parameter (do not use git worktree isolation mode).

#### Prohibited Methods (They Cause Errors)

The following methods are **strictly prohibited** for launching paper analyses:

| Prohibited Method | Reason |
|-------------------|--------|
| `EnterWorktree` / `git worktree` | Creates an isolated git branch that is incompatible with this repository's bulk-data directory structure |
| `claude -p` / `claude --print` CLI | Starts an independent process that cannot receive notifications or maintain the steady-state loop |
| `isolation: "worktree"` | Agent parameter that likewise causes git worktree problems |
| Launching Claude from any external shell | Cannot integrate with the current conversation's notification system |

#### Notification-Driven Steady-State Loop

When an Agent finishes, the system automatically sends a `<task-notification>` to the main conversation. Process it as follows:

```
Receive <task-notification status="completed">
  → Extract the JSON returned by the Agent (from the result field)
  → Use Bash printf to append one row to the TSV (38 columns)
  → Update batch_checkpoint.json
  → Take the next paper_id from the pending queue
  → Launch a new Agent (run_in_background=true) to fill the open slot
  → Queue empty + all Agents complete → output statistics → finish
```

**Critical prohibitions**:
- Do not use the `TaskOutput` tool to read an Agent's `.output` file (it is the complete JSONL transcript and will overflow the context)
- Do not manually poll Agent status while an Agent is running
- Do not block while waiting for other Agents when processing an Agent completion notification

#### Concurrency Model

```
Launch phase:
  Issue five consecutive Agent calls in the same conversation turn (run_in_background=true)
  → Do not wait for any of them to finish
  → Five Agents genuinely run in parallel in the background

Steady-state maintenance:
  For each Agent completion notification → process the result → launch a replacement
  → Always keep five Agents running
  → Continue until the queue is empty

Finalization:
  Queue empty + completion notifications received for all launched Agents
  → Output statistics → complete
```

### Self-Advancing Characteristics

- No batches, grouping, or explicit concurrency control
- Launch phase: quickly fill five concurrent slots over five conversation turns (without waiting for Agents to finish)
- Steady state: Agent completion notification → launch a replacement immediately → maintain five concurrent Agents
- Detect reviews and other non-research articles during OCR and write them directly to the TSV; do not add them to the Agent queue
- Each Agent has an independent context and is destroyed upon completion
- Immediately append to the TSV and update the checkpoint after each paper completes
- The run can be interrupted at any time; the checkpoint guarantees resumability

### Agent Prompt Template

When launching each Agent, use the following template (replace `{paper_id}` and `{txt_path}`; `{pdf_filename}` is used as a metadata fallback):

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

### Agent Constraints

Pass this template when launching the Agent. The Agent does not need Bash—the text file is already prepared and only needs to be read.

Agents must not:
- Use AskUserQuestion / wait for user input / modify the text file / access the network
- **Write JSON to a file** — JSON must be returned in the message body

### TSV Output

Append one row immediately after each paper is processed. If output_tsv does not exist, write the header first (38 columns; see Section 4 of batch-surveyor/SKILL.md).

### Checkpoints

batch_checkpoint.json records each paper's status (done / failed / pending). Update it immediately after each paper finishes. On resume, skip papers marked done and those marked failed after three retries.

### Progress Output

```
[1524/10023] smith_2023   OK      (MOSTLY_SPECIFIED, 38s)
[1525/10023] jones_2022   FAILED  (OCR_FAILED)
=== Batch Complete ===
Completed: 9987  Failed: 36
```

### Isolation from the Standard Reproduction Workflow

- `reproduce` mode: do not read any batch_survey logic; behavior remains unchanged
- `batch_survey` mode: do not trigger data-validator / env-manager / template-generator / execution-engine / report-analyzer
- workflow-extractor's extract and extract_auto actions share the OCR + three-pass reading logic; only their interaction strategies differ

## Working Directory Structure

```
workdir/<paper_name>/

  paper_meta.yaml               # Written by workflow-extractor; read by all subskills

  01_interpretation/            # Written by workflow-extractor
    claims.md                   # CORE + SUPPORTING claims
    workflow_graph.md           # canonical workflow DAG
    step_details.yaml           # Per-step details (tool, parameters, database)
    level3_queue.md             # Queue of Level 3 decision questions

  02_data_check/                # Written by data-validator
    data_feasibility_report.md  # Human-readable data-feasibility report
    data_status.yaml            # Machine-readable data status
    download_queue.yaml         # Download queue (only when action=download)

  03_audit_report/              # Written by paper-audit (user-triggered only)
    audit_report.md             # Human-readable audit report
    audit_status.yaml           # Machine-readable audit status

  04_env_check/                 # Written by env-manager
    env_requirements.md         # Human-readable report
    env_status.yaml             # Machine-readable environment + database status

  05_commands/                  # Written by template-generator
    01_quality_control_fastp.sh
    07_differential_abundance_maaslin2.sh
    07_differential_abundance_maaslin2.R
    08_machine_learning_siamcat__from_maaslin2.sh
    08_machine_learning_siamcat__from_maaslin2.py
    ...                         # {step_order}_{step}_{tool_tag}__from_{upstream}.{ext}

  06_output/                    # Written by execution-engine
    .checkpoint.json            # Global execution status (script-level granularity)
    logs/                       # Run logs
    {tool_tag}/                 # One directory per tool
      .manifest.json            # Per-sample status (per-sample CLI tools only)
      ...                       # Output files

  07_report/                    # Written by report-analyzer
    reproduction_report.md      # Ten-section reproduction report

  human_decisions.yaml          # Written by the main skill; records Level 3 decisions
```

---

## Subskill Invocation

### Invocation Method

Invoke all subskills through the `Skill` tool using this `args` format:

```
workdir=<absolute_path> action=<action_name> [extra...]
```

### Invocation Examples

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

### Actions for Each Subskill

| Subskill | actions |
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

## Return Protocol

Every subskill returns the same JSON format:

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

### Field Descriptions

| Field | Required | Description |
|------|:----:|------|
| `skill` | ✅ | Subskill name |
| `status` | ✅ | `ok` = success / `error` = execution error / `blocked` = human intervention required |
| `data_type` | ✅ | Initially determined by workflow-extractor; passed through by other skills |
| `summary` | ✅ | Subskill-specific summary information |
| `artifacts` | ✅ | List of generated files (paths relative to workdir) |
| `warnings` | ✅ | Three warning levels: INFO / WARNING / ERROR |
| `next_action` | ✅ | `proceed` / `human_decision_required` / `retry` / `abort` |
| `blocking_issues` | ❌ | Populated only when status=blocked |

---

## Orchestration Decision Tree

```
After the main skill receives a subskill return value:

if skill == "data-validator":
    if feasibility == "FEASIBLE":
        → Data + metadata + group labels are complete, and sample ↔ FASTQ mapping is clear
        → If raw_data_path was not provided → tell the user the data source and ask: "Download automatically?" or "Provide a local path?"
        → If metadata_path was not provided → tell the user metadata was found and confirm the grouping information
    elif feasibility == "PARTIALLY_FEASIBLE":
        → List missing items and ask: "Continue with limited reproduction?" or "Generate the report directly?"
    elif feasibility == "NOT_FEASIBLE":
        → Skip env-manager + template-generator + execution-engine
        → Invoke report-analyzer directly

if status == "ok" and next_action == "proceed":
    → Update session.yaml (current_skill, skills_completed)

    → Check dry_run mode:
        if skill == "template-generator" and session.dry_run:
            → Show a list of all generated scripts (filename + type + brief description)
            → Pause and wait for user review
            → User options:
                "/continue"      → continue to execution-engine
                "change Q3 to X" → modify the Level 3 decision → rerun template-generator
                "re-extract"     → loop back to workflow-extractor
                "abort"          → stop the workflow

    → Invoke the next subskill (linear progression)

elif status == "blocked":
    → Show blocking_issues to the user
    → Collect the user's answers
    → Write to human_decisions.yaml
    → Invoke the same subskill again with action=continue

elif status == "error":
    → Check ERROR-level entries in warnings
    → Look up error_type in the loopback decision table
    → Decide automatically:
        RECOVERABLE → retry (up to three times, with exponential backoff)
        FIXABLE     → attempt an automatic fix and retry
        PARAMETER_ERROR → loop back to the corresponding subskill
        FATAL       → ask the user whether to skip / abort
    → If the same loopback path fails twice → stop and ask the user

elif next_action == "retry":
    → Invoke the same subskill again (using the same parameters)

elif next_action == "abort":
    → Update session.yaml (status="failed")
    → Update history.yaml (status="failed")
    → Stop the workflow and preserve all intermediate files

After all subskills complete:
    → Update session.yaml (status="completed", completed_at=now)
    → Update history.yaml (status="completed", verdict=report-analyzer's global_verdict)
```

---

## Special Handling After `workflow-extractor` Returns

### Validate `paper_meta.yaml`

After workflow-extractor returns ok and before proceeding to env-manager, the main skill must validate `paper_meta.yaml`:

```
1. Check that all required fields are present:
   paper_id, paper_title, data_type, host, sample_count, 
   sequencing_platform, paired_end, canonical_steps

2. Check that enum values are valid:
   data_type ∈ {16S, SMG, multi_omics, metabolomics, other}
   host       ∈ {human, mouse, rat, other}

3. Check the required fields for every canonical_step:
   step_id, canonical_name, source, reason, phase

4. Check whether canonical_name exists in the `tools` section of pool.yaml
   (except NOT_IN_POOL)

If validation fails:
  → List missing/invalid fields
  → Invoke workflow-extractor again, passing the missing fields for the AI to complete
  → Retry at most twice; if it still fails, ask the user to inspect manually
```

Validation method: use `python3 -c "import yaml; ..."` to read the YAML and check fields; do not rely solely on visual inspection by the AI.

### Feedback for `NOT_IN_POOL` Steps

When `not_in_pool_steps > 0` in the summary returned by workflow-extractor, or any step in paper_meta.yaml has `canonical_name == "NOT_IN_POOL"`:

```
The main skill must show the user:

  ⚠️  N analysis steps could not be matched to pool.yaml:
  
  | Step | Paper Tool | Description |
  |------|-----------|-------------|
  | X    | ToolX v1.2 | [description from reason] |
  
  These steps will be SKIPPED during execution.
  
  Options:
    [a] Proceed anyway (skip these steps)
    [b] Add ToolX to pool.yaml first, then restart workflow-extractor
    [c] Abort

Collect the user's choice:
  - Select [a] → record a warning and continue the workflow
  - Select [b] → wait for the user to modify pool.yaml, then invoke workflow-extractor again
  - Select [c] → abort
```

Also update env-manager and template-generator: skip any step with `canonical_name == "NOT_IN_POOL"` without creating an environment or generating a script.

---

## Error Loopback Decision Table

| Error Type | Root Cause | Loopback Path |
|------------|------------|---------------|
| RECOVERABLE (exhausted) | Network/transient error | Do not loop back automatically; ask the user |
| FIXABLE | OOM / missing package / permissions | Adjust parameters and retry, or env-manager → template-generator |
| PARAMETER_ERROR | Missing upstream file | execution-engine (rescan) |
| PARAMETER_ERROR | Incorrect script parameter | template-generator → execution-engine |
| PARAMETER_ERROR | Level 3 decision conflict | Main skill recollects the decision → template-generator |
| FATAL | Tool segfault | env-manager (rebuild environment) → template-generator → execution-engine |
| FATAL | Corrupt database | env-manager (redownload database) → execution-engine |
---

## Configuration Files

| File | Purpose | Maintainer |
|------|---------|:----------:|
| `pool.yaml` | Tool pool + command_hints + environment recipes | Designer |
| `databases.yaml` | Default database list (three types) | Designer |

- The `tools` section of `pool.yaml` defines the default tool, version, and command_hints for each canonical step
- The `environments` section of `pool.yaml` defines the recipe command for each environment
- The `tool_metadata` section of `pool.yaml` defines platform tools, internal dependencies, and multi-role tools
- `databases.yaml` records only default databases; at runtime, the AI looks up specific versions and download URLs

---

## Design Specifications

| Specification File | Contents |
|--------------------|----------|
| `specs/SUB_SKILL_PROTOCOL.md` | Subskill invocation protocol, data flow, and workdir schema |
| `specs/LEVEL3_DECISIONS.md` | Level 3 decision-interaction format and AI recommendation knowledge base |
| `specs/ENV_MANAGER.md` | Environment naming, six scenarios, recipe system, and three database types |
| `specs/CHECKPOINT_SPEC.md` | Checkpoint/.manifest mechanism, recovery scan, and edge cases |
| `specs/ERROR_HANDLING.md` | Four error categories, retry strategies, and loopback decisions |

---

## Quick Start

### First Use

In Claude Code, enter the following command to invoke the skill:

```
/microbiome-reproduction
```

The skill displays a feature overview and prompts for:
- `pdf_path` — Path to the paper PDF (required)
- `workdir` — Working directory (required; empty or new)
- `raw_data_path` — Directory containing raw FASTQ data (optional; if omitted, search the web automatically)
- `supplementary_pdf_path` — Supplementary-materials PDF (optional)
- `cpu` — Number of CPU cores (optional; default: 1)
- `Execution mode` — Full pipeline (run end to end by default) or Dry run (pause for review after generating scripts)

If raw_data_path is not provided, data-validator is invoked automatically after workflow-extractor completes to search public databases and assess data feasibility. If sufficient data are available, ask whether to download them automatically.

### Resume an Interrupted Run

```
/microbiome-reproduction --workdir /data/projects/paper_xxx
```

If workdir already contains session.yaml with status "in_progress", the skill automatically detects the interruption point and resumes.

### View Run History

```bash
cat ~/.claude/skills/microbiome-reproduction/history.yaml
```

### Initial Deployment Preparation

Change `db_root` in `databases.yaml` to the actual database storage path.

```bash
# Edit databases.yaml
db_root: "/data/databases"
```
