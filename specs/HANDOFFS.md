# Single-paper handoffs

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
    → Update session.yaml (current_stage, stages_completed)

    → Check dry_run mode:
        if skill == "template-generator" and session.user_input.dry_run:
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
    → Update session.yaml (status="error")
    → Update history.yaml (status="error")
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
