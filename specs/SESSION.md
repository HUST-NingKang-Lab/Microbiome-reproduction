# Single-paper session setup

Check for an existing session before initializing or writing history. Accept existing arguments and ask only for missing required inputs. On resume read current_stage and stages_completed, falling back to current_skill and skills_completed. Treat last_completed_skill as a legacy hint only; verify artifacts and upstream inputs before skipping a stage. Interpret in_progress as running and failed as error. Preserve original fields and unknown user settings when updating legacy files, synchronize any existing aliases and atomically replace session.yaml. Restore the saved mode (default reproduce for legacy single-paper sessions) and user_input.dry_run. For an in-flight execution, reconcile the execution checkpoint before restarting a script.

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

  With both inputs present, validate the local data and sample mapping; skip only downloading.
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

For a new session only, after checking for existing state and validating inputs, write a record of this run to the root of `workdir`:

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
mode: "reproduce"  # actual requested mode
current_stage: null
stages_completed: []
```

### 1.4 Update Global History

For a new session append one record; when resuming update the existing session_id instead of appending. Store global history at `~/.claude/skills/microbiome-reproduction/history.yaml`:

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
      - "running", "waiting_for_user", "blocked" or legacy "in_progress" → detect the interruption point and ask whether to resume
      - "error" or legacy "failed" → detect the failure point and ask whether to retry
  → If resuming: use the recovery rules at the beginning of this document; never infer completion from position alone
```

After initialization, update `status` in session.yaml to `"running"` and begin the linear main workflow.

---

All implementation logic is provided by nine subskills (six core + three conditional):

| Subskill | Responsibility | AI Role | Trigger |
|----------|----------------|---------|:------:|
| `workflow-extractor` | Deep paper interpretation + canonical workflow extraction + biological claims | Trace each key step and core claim to its source | Automatic |
| `data-validator` | Web-wide data-completeness search + five-level in-depth checks + metadata content validation | AI searches multiple data sources, downloads metadata files, and extracts group labels | Automatic |
| `paper-audit` | Critical paper audit (conceptual novelty + computational methods + wet-lab experiment images) | AI multimodal figure review + in-depth WebSearch comparison | User-triggered |
| `data-downloader` | Automatically download FASTQ + supplementary materials (only with user authorization) | AI performs downloads, resumption, validation, and progress reporting | User-authorized |
| `env-manager` | Check/create/validate Conda environments + manage database downloads | AI handles exceptions (installation failures, URL discovery, version downgrades) | Automatic |
| `template-generator` | Generate executable scripts (.sh .R .py) | AI generates commands from command_hints + its own knowledge | Automatic |
| `execution-engine` | Stepwise execution + checkpoints + interruption recovery + branch scheduling | AI handles error diagnosis and loopbacks | Automatic |
| `report-analyzer` | Validate claims one by one + compare multiple branches + generate a reproduction report | AI determines consistency | Automatic |
| `batch-surveyor` | Scan a PDF directory in bulk and aggregate reproduction-difficulty assessments into TSV | Invoke workflow-extractor concurrently for five papers; fully automatic | User-triggered |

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
