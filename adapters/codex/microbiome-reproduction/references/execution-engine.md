# execution-engine

## Contents

- Responsibilities
- Inputs
- Outputs
- 1. Execution Workflow Overview
- 2. Step 0: Startup Scan
- 3. Execution Modes
- 4. Per-Script Execution Workflow
- 5. Error Handling and Loopback
- 6. Checkpoint Management
- 7. Progress Monitoring
- 8. Interruption Handling
- 9. Return Protocol
- Design Requirements

## Responsibilities

Execute the scripts under `05_commands/` in order, manage checkpoints, handle errors and interruption recovery, and schedule branching paths. Run everything serially with one CPU core by default.

## Inputs

- `workdir`: absolute path to the working directory (passed through args)
- Read from workdir:
  - `paper_meta.yaml` → paired_end, sample_count
  - `05_commands/*.sh` → list of scripts to execute
  - `06_output/.checkpoint.json` → read during recovery
- User-specified:
  - `raw_data_path` → raw-data path (first run)
  - `--from <script_key>` → start from the specified script
  - `--cpu N` → number of CPU cores (default: 1)

## Outputs

```
06_output/
  .checkpoint.json
  logs/
  {tool_tag}/
    .manifest.json          ← Per-sample CLI tools only
    [output files...]
```

---

## 1. Execution Workflow Overview

```
execution-engine receives action=execute
         │
         ▼
┌─────────────────────────────────────────────┐
│ Step 0: Startup scan                        │
│   - First run → detect PE/SE and count samples │
│   - Recovery run → scan 06_output/ and rebuild state │
│   - Determine the execution start point     │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ Traverse 05_commands/*.sh (sorted by filename) │
│   For each script:                          │
│   ├─ Already completed → skip               │
│   ├─ pending/failed/running → execute       │
│   │   ├─ Before execution: check input files + disk space │
│   │   ├─ During execution: write checkpoint + .manifest │
│   │   ├─ Success: mark completed            │
│   │   └─ Failure: classify error → retry/loop back/pause │
│   └─ Multiple branches in one step → execute each branch in order │
└──────────┬──────────────────────────────────┘
           │
           ▼
      Return to the orchestrator
```

---

## 2. Step 0: Startup Scan

### 2.1 First Run

```
1. raw_data_path exists:
   → Inspect with ls raw_data_path:
     - PE/SE: locate matching _R1.fastq.gz / _R2.fastq.gz pairs
     - Sample count: count unique _R1 files
   → Write to paper_meta.yaml: paired_end, sample_count

2. Create the 06_output/ and 06_output/logs/ directories

3. List 05_commands/*.sh → initialize .checkpoint.json
   - Parse script name: {step_order}_{canonical_step}_{tool_tag}.sh
   - Parse branch: __from_{upstream_tool}
   - Initial status for every script: pending

4. Begin execution with the first script
```

### 2.2 Recovery Run (.checkpoint.json Exists)

```
1. Validate the JSON format:
   - python -m json.tool → valid format → continue
   - Invalid format → back up as .checkpoint.json.corrupt → rescan and rebuild

2. Scan every tool_tag directory under 06_output/:
   for each directory:
     if .manifest.json exists:
       → read per-sample status
     else:
       → check whether expected output files exist

3. Compare .checkpoint.json with actual state:

   Case A: checkpoint=completed, directory exists, all .manifest entries completed
     → complete and valid; skip

   Case B: checkpoint=running, all .manifest entries completed
     → crash occurred before checkpoint write → automatically mark completed

   Case C: checkpoint=running, some .manifest entries completed
     → resumable → delete output files for "running" samples → mark them "pending"

   Case D: checkpoint=completed, directory does not exist
     → LOST_DATA → mark pending and rerun

   Case E: checkpoint=running, process does not exist
     → crash → decide from .manifest (same as B/C)

   Case F: directory exists but checkpoint has no entry
     → add a defensive entry

4. Repair .checkpoint.json automatically

5. Detect input changes:
   for each completed script:
     if upstream completed_at > this script's started_at:
       → clear the directory → reset to pending

6. Find the first script with status != "completed" → recovery start point

7. Show the recovery report and continue after user confirmation
```

### 2.3 User-Specified Starting Script

```
--from 05_alpha_diversity_vegan

1. Confirm that the script appears in the checkpoint
2. Check whether the upstream script referenced by input_from is completed
3. Upstream completed → start from this script
4. Upstream incomplete → inform the user and refuse
```

---

## 3. Execution Modes

### 3.1 Fully Serial

Execute all scripts sequentially in filename order, using one core by default. When a canonical step has multiple branch scripts, execute each one in order.

```
01_quality_control_fastp.sh
02_host_decontamination_bowtie2.sh
03_taxonomic_profiling_SMG_metaphlan.sh
07_differential_abundance_maaslin2.sh
07_differential_abundance_deseq2.sh
07_differential_abundance_ancombc.sh
08_machine_learning_siamcat__from_maaslin2.sh
08_machine_learning_siamcat__from_deseq2.sh
08_machine_learning_siamcat__from_ancombc.sh
08_machine_learning_rf__from_maaslin2.sh
08_machine_learning_rf__from_deseq2.sh
08_machine_learning_rf__from_ancombc.sh
...
```

### 3.2 CPU Cores

- Default: 1 core
- After the user specifies `--cpu N`, every script uses that value
- Write the value to paper_meta.yaml for template-generator to use when generating scripts

### 3.3 Branching Paths

When a canonical step has multiple tools (for example, differential_abundance uses maaslin2 + deseq2 + ancombc), each tool writes independent results to its own tool_tag directory. A downstream step generates multiple branch scripts (`__from_{upstream_tool}`), each using a different upstream input.

Run every branch serially and retain all analysis results; do not select a single result.

---

## 4. Per-Script Execution Workflow

### 4.1 Pre-Execution Checks

```
Before executing each script:
  ├─ Check whether the upstream input file exists (size > 0)
  │   - Missing → PARAMETER_ERROR; stop
  ├─ Check disk space
  │   - Available < estimated size × 2 → WARNING; pause for the user to resolve it
  └─ Update .checkpoint.json: status=running, started_at=now
```

### 4.2 Per-Sample CLI Tools

```
1. Create the tool_tag directory
2. Run the .sh script
3. The script loops through samples
   - After each sample finishes: update .manifest.json (atomic write through .tmp → mv)
4. All samples complete:
   → .checkpoint.json: status=completed, samples_completed=N
   → .manifest.json: all samples completed
```

### 4.3 R/Python Analysis Tools

```
1. Create the tool_tag directory
2. Run the .sh script (which invokes an .R or .py file)
3. Complete:
   → .checkpoint.json: status=completed
   → Do not generate .manifest.json
```

### 4.4 After Execution

```
Success:
  → .checkpoint.json: status=completed, completed_at=now, exit_code=0
  → Continue to the next script

Failure:
  → .checkpoint.json: status=failed; record error details
  → Classify the error (see Section 5)
```

---

## 5. Error Handling and Loopback

### 5.1 Four Error Classes

| Type | Definition | Retries | Handling |
|------|------|:--:|------|
| **RECOVERABLE** | Transient error (for example, a network timeout) | Up to 3 | Retry with exponential backoff; final failure → notify the user |
| **FIXABLE** | Can be fixed by adjusting parameters/resources | 1 | Apply an automatic fix first → retry. If the fix fails → notify the user |
| **PARAMETER_ERROR** | Input/configuration error | 0 | Diagnose the root cause → loop back to the corresponding subskill |
| **FATAL** | Unrecoverable system-level error | 0 | Save logs → show them to the user → wait for a decision |

### 5.2 Error Identification

Identify errors using the exit code together with stderr pattern matching. Priority: FATAL > PARAMETER_ERROR > FIXABLE > RECOVERABLE.

### 5.3 Loopback Paths

| Root cause | Loopback target |
|------|---------|
| Missing/corrupted environment | env-manager → template-generator → execution-engine |
| Invalid script parameters | template-generator → execution-engine |
| Level 3 decision conflict | main skill collects a new decision → template-generator → execution-engine |
| Corrupted database | env-manager → execution-engine |

### 5.4 Automatic-Loopback Boundaries

Do not loop back automatically in the following cases; show the issue to the user for confirmation:
- The same loopback path has already failed twice
- The loopback involves a destructive operation (for example, rebuilding an environment)
- The error is FATAL

### 5.5 Stop When Any Sample Fails

If any sample fails in a per-sample tool → stop the entire script immediately and do not process subsequent samples. Reasons:
- If the error is systemic, continuing would waste resources
- If it is a data issue, the user must confirm what to do next

---

## 6. Checkpoint Management

### 6.1 Roles of the Three Files

| File | Location | Granularity | Purpose |
|------|------|:--:|------|
| `.checkpoint.json` | `06_output/` | Script level | Global execution state, timestamps, and progress |
| `.manifest.json` | `06_output/{tool_tag}/` | Sample level | Per-sample completion state (CLI tools only) |
| `.checkpoint.json.tmp` | `06_output/` | — | Temporary file for atomic writes |

### 6.2 Atomic Writes

Write every JSON file using this workflow:
```
1. Write .xxx.json.tmp
2. Validate the format with python -m json.tool .xxx.json.tmp
3. mv .xxx.json.tmp .xxx.json
```

### 6.3 Input-Change Detection

Do not compute hashes. Compare timestamps: upstream `completed_at` > this script's `started_at` → the upstream script was rerun → this script's output is invalid → rerun it.

### 6.4 File Cleanup During Recovery

Delete output files for samples whose manifest status is "running" because they may be truncated or corrupted, then rerun those samples.

## 7. Progress Monitoring

### 7.1 Based on Log Files

Do not set an absolute timeout. Determine whether the process is alive from the log file's modification time:

```
- During the first 10 minutes: check the log modification time every minute
- After 10 minutes: check the log modification time every hour

Detection logic:
  Log updates normally → healthy; continue waiting
  No log update for two check intervals + process alive → possibly stalled; record a diagnostic log but do not interrupt
  No log update for 6 hours + process alive → warn the user; do not kill automatically
  No log update + process not alive → crash; enter the recovery workflow
```

### 7.2 Special Tools

Tools such as MEGAHIT assembly and large-scale alignment may legitimately produce no output for long periods. Check CPU usage as an additional signal:
- Process exists + CPU > 0% → running normally
- Process exists + CPU = 0% for more than 30 minutes → possibly stalled

---

## 8. Interruption Handling

### 8.1 Normal Interruption (Ctrl+C)

```
1. Wait for the current child process to finish the current sample
2. Write .manifest.json (update completed samples)
3. Keep the current script in running state
4. Output an interruption summary
```

### 8.2 Abnormal Termination (Crash/OOM)

```
After reconnecting:
  1. Run the Step 0 scan + automatic repair
  2. Show the recovery report
  3. Continue after the user confirms
```

---

## 9. Return Protocol

```json
{
  "skill": "execution-engine",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 15,
    "scripts_failed": 0,
    "scripts_skipped": 0,
    "total_runtime_hours": 22.5
  },
  "artifacts": [
    "06_output/.checkpoint.json",
    "06_output/fastp/sample_*_fastp_*.fastq.gz",
    "06_output/metaphlan/species_abundance_metaphlan.tsv",
    "06_output/vegan/alpha_diversity_vegan.tsv",
    "06_output/maaslin2/diff_abundance_maaslin2.tsv",
    "06_output/deseq2/diff_abundance_deseq2.tsv",
    "06_output/siamcat/ml_results_siamcat__from_maaslin2.tsv",
    "06_output/siamcat/ml_results_siamcat__from_deseq2.tsv"
  ],
  "warnings": [
    {"level": "INFO", "message": "3 RECOVERABLE errors retried successfully"}
  ],
  "next_action": "proceed"
}
```

### Error Return

```json
{
  "skill": "execution-engine",
  "status": "error",
  "data_type": "SMG",
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 7,
    "scripts_failed": 1,
    "failed_script": "07_differential_abundance_deseq2",
    "error_type": "PARAMETER_ERROR",
    "diagnosis": "Input file not found: species_abundance_metaphlan.tsv"
  },
  "warnings": [
    {"level": "ERROR", "message": "07_differential_abundance_deseq2 failed"}
  ],
  "next_action": "retry",
  "auto_loopback": {
    "target_skill": "execution-engine",
    "target_action": "rescan",
    "reason": "Re-scan upstream output to verify file existence"
  }
}
```

---

## Design Requirements

- `module-protocol.md` — subskill data protocol, workdir schema, and return format
- `checkpoint-spec.md` — checkpoint file schema, recovery logic, and edge cases
- `error-handling.md` — error classification, retry strategy, and loopback decisions
