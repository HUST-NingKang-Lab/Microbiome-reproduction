# Checkpoint and Recovery Mechanism Specification

## Contents

- 1. Design Goals
- 2. Directory Structure
- 3. Core File Schemas
- 4. State Machine
- 5. Input-Change Detection
- 6. Recovery Scan
- 7. Edge-Case Handling
- 8. Graceful Interruption vs. Unexpected Disconnection
- 9. Starting from a Later Step

## 1. Design Goals

1. **Every step is recoverable** — Resume from any step after an interruption
2. **Partially completed work can continue** — After a per-sample tool is interrupted, continue with the remaining samples
3. **Branch paths are traceable** — Multiple tools can create multiple paths, and each path is tracked independently
4. **Self-healing state** — Automatically detect and repair inconsistencies during recovery
5. **Auditable parameters** — Record the parameters actually used at every step

---

## 2. Directory Structure

```
06_output/
  .checkpoint.json                     ← Global workflow state (script granularity)
  .checkpoint.json.tmp                 ← Temporary file for atomic writes
  logs/                                ← Run logs
    ├── 20260526_143000_fastp.log
    └── ...
  fastp/
    .manifest.json                     ← Per-sample completion state
    sample_01_fastp_R1.fastq.gz
    sample_01_fastp_R2.fastq.gz
    ...
  bowtie2/
    .manifest.json
    ...
  metaphlan/
    .manifest.json
    species_abundance_metaphlan.tsv
  maaslin2/
    diff_abundance_maaslin2.tsv
  deseq2/
    diff_abundance_deseq2.tsv
  siamcat/
    ml_results_siamcat__from_maaslin2.tsv
    ml_results_siamcat__from_deseq2.tsv
```

**`.status` files have been removed** — `.checkpoint.json` already tracks state at script granularity, so redundant marker files are unnecessary.

**`.manifest.json` is needed only for per-sample CLI tools** — R/Python analysis tools process an entire cohort table and do not require per-sample tracking.

---

## 3. Core File Schemas

### 3.1 .checkpoint.json (Global State, Script Granularity)

```json
{
  "workflow_id": "paper_xxx",
  "status": "running",
  "current_script": "08_machine_learning_siamcat__from_deseq2",
  "started_at": "2026-05-26 14:00:00",
  "updated_at": "2026-05-26 19:30:00",
  "paired_end": true,
  "sample_count": 180,

  "scripts": {
    "01_quality_control_fastp": {
      "status": "completed",
      "tool_tag": "fastp",
      "canonical_step": "quality_control",
      "branch_from": null,
      "input_from": null,
      "script_path": "05_commands/01_quality_control_fastp.sh",
      "samples_completed": 180,
      "samples_total": 180,
      "started_at": "2026-05-26 14:00:00",
      "completed_at": "2026-05-26 15:45:00",
      "exit_code": 0
    },
    "07_differential_abundance_maaslin2": {
      "status": "completed",
      "tool_tag": "maaslin2",
      "canonical_step": "differential_abundance",
      "branch_from": null,
      "input_from": "metaphlan",
      "script_path": "05_commands/07_differential_abundance_maaslin2.sh",
      "started_at": "2026-05-26 17:00:00",
      "completed_at": "2026-05-26 17:15:00",
      "exit_code": 0
    },
    "07_differential_abundance_deseq2": {
      "status": "completed",
      "tool_tag": "deseq2",
      "canonical_step": "differential_abundance",
      "branch_from": null,
      "input_from": "metaphlan",
      "script_path": "05_commands/07_differential_abundance_deseq2.sh",
      "started_at": "2026-05-26 17:15:00",
      "completed_at": "2026-05-26 17:32:00",
      "exit_code": 0
    },
    "08_machine_learning_siamcat__from_maaslin2": {
      "status": "completed",
      "tool_tag": "siamcat",
      "canonical_step": "machine_learning",
      "branch_from": "maaslin2",
      "input_from": "maaslin2",
      "script_path": "05_commands/08_machine_learning_siamcat__from_maaslin2.sh",
      "started_at": "2026-05-26 17:32:00",
      "completed_at": "2026-05-26 17:55:00",
      "exit_code": 0
    },
    "08_machine_learning_siamcat__from_deseq2": {
      "status": "running",
      "tool_tag": "siamcat",
      "canonical_step": "machine_learning",
      "branch_from": "deseq2",
      "input_from": "deseq2",
      "script_path": "05_commands/08_machine_learning_siamcat__from_deseq2.sh",
      "started_at": "2026-05-26 17:55:00"
    }
  }
}
```

**Field descriptions**:

| Field | Description |
|-------|-------------|
| `status` | Global state: running / completed / failed / interrupted |
| `current_script` | Key of the script currently being executed |
| `branch_from` | Upstream branch to which this script belongs (distinguishes multiple branches with the same tool_tag) |
| `input_from` | Upstream tool_tag from which the input data originate |
| `samples_completed` / `samples_total` | Populated only for per-sample tools; omitted for analysis scripts |

### 3.2 .manifest.json (Per-Sample State, CLI Tools Only)

```json
{
  "script_key": "01_quality_control_fastp",
  "tool_tag": "fastp",
  "total_samples": 180,
  "completed_samples": 23,
  "updated_at": "2026-05-26 14:38:15",
  "samples": {
    "sample_001": {
      "status": "completed",
      "output_files": ["sample_001_fastp_R1.fastq.gz", "sample_001_fastp_R2.fastq.gz"],
      "file_sizes": {"sample_001_fastp_R1.fastq.gz": 5245678, "sample_001_fastp_R2.fastq.gz": 5189234},
      "completed_at": "2026-05-26 14:28:00"
    },
    "sample_002": {
      "status": "running",
      "started_at": "2026-05-26 14:38:00"
    },
    "sample_003": {
      "status": "pending"
    }
  }
}
```

**Sample state values**: `pending` | `running` | `completed` | `failed`

**R/Python analysis scripts do not generate .manifest.json** — They process a merged cohort abundance table and have no per-sample concept.

---

## 4. State Machine

```
                    ┌─────────┐
                    │ pending │
                    └────┬────┘
                         │ Start execution
                         ▼
                    ┌─────────┐
              ┌─────│ running │─────┐
              │     └────┬────┘     │
              │          │          │
         crash/OOM   Completes   Execution
              │      successfully   fails
              ▼          ▼          ▼
       (remain running) ┌──────────┐ ┌────────┐
         + partial      │ completed│ │ failed │
         manifest       └──────────┘ └───┬────┘
                                        │
                              Rerun/retry after repair
                                        │
                                        ▼
                                   ┌─────────┐
                                   │ running │ (execute again)
                                   └─────────┘

Special cases:
  - running + all samples completed → automatically repair to completed (crash before checkpoint write)
  - completed + upstream rerun → reset state to pending
  - failed + user skips → mark as skipped
```

### Execution Flow

```
When a script starts:
  1. Update .checkpoint.json: status=running, started_at=now
  2. Create the tool_tag directory (if it does not exist)
  3. Execute the script (write output to that tool_tag directory)
  4. Success: update .checkpoint.json: status=completed, completed_at=now, exit_code=0
  5. Failure: update .checkpoint.json: status=failed, record the error log
  6. Crash: state remains running (the anomaly is detected during recovery)
```

---

## 5. Input-Change Detection

Do not use `input_hash` (SHA256). Use the simpler **timestamp comparison**:

```
During recovery, for every pending script:
  Read completed_at for the upstream script identified by input_from
  if upstream completed_at > this script's started_at:
    → The upstream script was rerun, so this script's output is invalid
    → Delete this branch's output files from the tool_tag directory
    → Reset state to pending and execute again
```

---

## 6. Recovery Scan

When execution-engine starts (whether for a normal start or recovery after interruption):

### 6.1 Step 0 Scan Procedure

```
1. Check whether .checkpoint.json exists:
   - Does not exist → first run; create a new one
   - Exists → validate JSON syntax
     - Invalid syntax → back up as .checkpoint.json.corrupt → rescan and rebuild

2. Scan all tool_tag directories under 06_output/:
   for each dir in 06_output/:
     if dir contains .manifest.json:
       → Read per-sample state
     else:
       → Check whether expected output files exist

3. Compare records in .checkpoint.json with the actual state:

   Case A: checkpoint=completed, directory exists, all manifest entries completed
     → Complete and valid; skip

   Case B: checkpoint=running, directory exists, all manifest entries completed
     → Crash occurred before the checkpoint was written
     → Automatically mark as completed

   Case C: checkpoint=running, directory exists, manifest partially completed
     → Partially complete; resume the remaining samples
     → Delete output for samples whose state is "running" (files may be corrupted), and reset them to "pending"

   Case D: checkpoint=completed, directory does not exist
     → LOST_DATA: output files are missing; rerun this script

   Case E: checkpoint=running, process is not alive
     → Crash
     → Determine integrity from .manifest (same as Case B/C)

   Case F: directory exists but checkpoint has no record
     → Defensive handling: check output-file integrity and add the missing record

4. Automatically repair inconsistencies in .checkpoint.json

5. Determine the recovery point:
   → Find the first script whose status != "completed"
   → Show the recovery report for user confirmation
```

### 6.2 Recovery Report Example

```
[Scanning output directory...]

Script                                          Status
01_quality_control_fastp                        ✅ Completed (180/180)
02_host_decontamination_bowtie2                 ✅ Completed (180/180)
03_taxonomic_profiling_SMG_metaphlan            ✅ Completed (180/180)
07_differential_abundance_maaslin2              ✅ Completed
07_differential_abundance_deseq2                ⚠️ Partial (23/180 — crash, 23 samples lost)
08_machine_learning_siamcat__from_maaslin2      ✅ Completed
08_machine_learning_siamcat__from_deseq2        ❌ Not started
...

Auto-fixes applied:
  - deseq2: 23 "running" samples → cleared & reset to "pending"

Resume from: 07_differential_abundance_deseq2 (157/180 samples remaining)

Proceed with resume? [Y/n/change step]
```

---

## 7. Edge-Case Handling

### 7.1 Truncated-File Detection

When recovering after a crash, output files for samples whose state is "running" in `.manifest` may be corrupted. During recovery, **delete those samples' output files directly** and rerun those samples. Do not perform file-integrity checks such as md5; deleting and rerunning is safer.

### 7.2 Disk-Space Monitoring

Check available disk space before executing each step:

```bash
AVAILABLE=$(df -m "$WORKDIR" | tail -1 | awk '{print $4}')
REQUIRED=$((ESTIMATED_SIZE_MB * 2))   # 2x safety margin
if [ "$AVAILABLE" -lt "$REQUIRED" ]; then
    echo "WARNING: Insufficient disk space (available: ${AVAILABLE}MB, needed: ${REQUIRED}MB)"
    echo "Pausing workflow."
    # Leave the current script marked as pending; do not execute it
    # Return blocking_issues to the orchestrator
fi
```

### 7.3 Corrupted .checkpoint.json

Validate JSON syntax at startup:

```bash
python -m json.tool .checkpoint.json > /dev/null 2>&1
if [ $? -ne 0 ]; then
    mv .checkpoint.json .checkpoint.json.corrupt
    # Rescan 06_output/ and rebuild the checkpoint
fi
```

### 7.4 Atomic Writes to .checkpoint.json

```
Write procedure:
  1. Write to .checkpoint.json.tmp
  2. python -m json.tool .checkpoint.json.tmp > /dev/null (validate syntax)
  3. mv .checkpoint.json.tmp .checkpoint.json (atomic operation)
  4. If mv fails → retain .tmp → on the next startup, detect .tmp → inspect its contents → prioritize recovery from it
```

The same atomic-write approach applies to `.manifest.json`.

---

## 8. Graceful Interruption vs. Unexpected Disconnection

### 8.1 Graceful Interruption (Ctrl+C)

```
On SIGINT/SIGTERM:
  → Wait for the current child process to finish the current sample
  → Write .manifest.json (update completed samples)
  → Leave the current script in running state
  → Print an interruption summary:
    "Workflow interrupted at 07_differential_abundance_deseq2
     Steps completed: 5/8 scripts
     Current partial: 65/180 samples"
```

### 8.2 Unexpected Disconnection (crash/OOM/network loss)

```
After reconnecting:
  → Run the Step 0 scan + automatic repair (Section 5)
  → Show the recovery report
  → Continue after user confirmation
```

---

## 9. Starting from a Later Step

```
User: --from 05_alpha_diversity_vegan

execution-engine:
  1. Identify target script: 05_alpha_diversity_vegan
  2. Check whether the upstream script identified by input_from is completed
  3. Upstream completed → verify that input files exist
     → May start
  4. Upstream not completed → tell the user:
     "Cannot start from 05_alpha_diversity_vegan.
      Required upstream: 03_taxonomic_profiling_SMG_metaphlan (status: running, 23/180)
      Run upstream first, or use --from with an earlier script."
```
