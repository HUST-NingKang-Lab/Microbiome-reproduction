# Sub-Skill Data Protocol

## 1. Overall Architecture

The main skill only orchestrates; it contains no concrete implementation logic. Sub-skills are organized into two layers:

**Core skills (6; always participate in the main workflow)**:

```
microbiome-reproduction/          ← Main skill (orchestrator; reads only SKILL.md)
│
├── workflow-extractor/           ← Core 1: in-depth paper interpretation + workflow extraction + accession extraction
├── data-validator/               ← Core 2: data-integrity validation + five-level checks + group extraction + sample mapping
├── env-manager/                  ← Core 3: Conda environment checking/creation/validation
├── template-generator/           ← Core 4: generate execution scripts
├── execution-engine/             ← Core 5: stepwise execution + checkpointing
└── report-analyzer/              ← Core 6: biological-consistency assessment + report generation
```

**Conditional skills (2; triggered only under specific conditions)**:

```
├── data-downloader/              ← Condition: triggered when the user authorizes downloading FASTQ data
├── paper-audit/                  ← Condition: triggered when the user explicitly requests a paper audit
└── batch-surveyor/               ← Condition: triggered when the user batch-scans a PDF directory
```

## 2. Invocation Protocol

### 2.1 Main Skill → Sub-Skill (Invocation Method)

The main skill invokes a sub-skill through the `Skill` tool. The `args` string has this format:

```
workdir=<absolute_path> action=<action_name> [extra_key=extra_value ...]
```

**args specification for each sub-skill**:

| Sub-Skill | args Example |
|-----------|--------------|
| workflow-extractor | `workdir=/data/projects/paper_xxx action=extract pdf_path=/data/papers/xxx.pdf` |
| data-validator | `workdir=/data/projects/paper_xxx action=validate` or `action=validate_metadata` |
| env-manager | `workdir=/data/projects/paper_xxx action=check` or `action=create` |
| template-generator | `workdir=/data/projects/paper_xxx action=generate level3_answers=/path/to/answers.yaml` |
| execution-engine | `workdir=/data/projects/paper_xxx action=execute` or `action=resume from_step=04` |
| report-analyzer | `workdir=/data/projects/paper_xxx action=analyze` |
| data-downloader | `workdir=/data/projects/paper_xxx action=download` |
| paper-audit | `workdir=/data/projects/paper_xxx action=audit pdf_path=/data/papers/xxx.pdf` |
| batch-surveyor | `workdir=/data/output pdf_dir=/data/papers action=survey` |

### 2.2 Sub-Skill → Main Skill (Return Protocol)

After completion, every sub-skill returns a JSON string in the following unified format:

```json
{
  "skill": "<skill_name>",
  "status": "ok" | "error" | "blocked",
  "data_type": "16S" | "SMG" | "multi_omics" | "metabolomics" | "other",
  "summary": {
    "<skill_specific_key>": "<value>"
  },
  "artifacts": [
    "01_interpretation/claims.md",
    "01_interpretation/workflow_graph.md"
  ],
  "warnings": [
    {"level": "INFO", "message": "Default parameters were used"},
    {"level": "WARNING", "message": "Database version fallback"},
    {"level": "ERROR", "message": "Critical step failed"}
  ],
  "next_action": "proceed" | "human_decision_required" | "retry" | "abort",
  "blocking_issues": []
}
```

**Field descriptions**:

| Field | Required | Description |
|-------|:--------:|-------------|
| `skill` | ✅ | Sub-skill name |
| `status` | ✅ | `ok`=success / `error`=execution error / `blocked`=human intervention required |
| `data_type` | ✅ | Paper data type; workflow-extractor determines it initially, and other skills pass it through |
| `summary` | ✅ | Sub-skill-specific summary information used by the main skill for orchestration decisions |
| `artifacts` | ✅ | List of generated files (paths relative to workdir) |
| `warnings` | ✅ | List of warning/error messages |
| `next_action` | ✅ | Tells the main skill what to do next |
| `blocking_issues` | ❌ | Present only when status=blocked; lists issues requiring human resolution |

## 3. Working Directory Structure (Shared Data Space for All Sub-Skills)

```
workdir/<paper_name>/
│
├── paper_meta.yaml               # Written by workflow-extractor; read by every other sub-skill
│
├── 01_interpretation/            # Written by workflow-extractor
│   ├── claims.md
│   ├── workflow_graph.md
│   ├── step_details.yaml
│   ├── level3_queue.md
│   ├── methods_completeness.md
│   └── writing_clarity.tsv
│
├── 02_data_check/                # Written by data-validator
│   ├── data_feasibility_report.md
│   ├── data_status.yaml
│   ├── sample_mapping.tsv
│   ├── metadata_raw/             # Downloaded metadata files (CSV/XLSX/XML)
│   └── extracted_labels.tsv
│
├── 03_audit_report/              # Written by paper-audit (user-triggered only)
├── 04_env_check/                 # Written by env-manager
│   ├── env_requirements.md
│   └── env_status.yaml
│
├── 05_commands/                  # Written by template-generator (.sh .R .py)
│   ├── 01_quality_control_fastp.sh
│   ├── 02_host_decontamination_bowtie2.sh
│   ├── 07_differential_abundance_maaslin2.sh
│   ├── 07_differential_abundance_maaslin2.R
│   ├── 08_machine_learning_siamcat__from_maaslin2.sh
│   ├── 08_machine_learning_siamcat__from_maaslin2.py
│   └── ...                       # {step_order}_{step}_{tool_tag}.{ext}
│                                 # Branch scripts: __from_{upstream_tool}
│
├── 06_output/                    # Written by execution-engine
│   ├── .checkpoint.json          # Global execution state (script granularity)
│   ├── logs/                     # Run logs
│   ├── fastp/                    # tool_tag directory
│   │   ├── .manifest.json        # Per-sample state (CLI tools only)
│   │   └── sample_*_fastp_*.fastq.gz
│   ├── bowtie2/
│   ├── metaphlan/
│   │   └── species_abundance_metaphlan.tsv
│   ├── maaslin2/
│   │   └── diff_abundance_maaslin2.tsv
│   └── ...
│
├── 07_report/                    # Written by report-analyzer
│   └── reproduction_report.md
│
└── human_decisions.yaml          # Written by the main skill; records all Level 3 human decisions
```

### paper_meta.yaml (Global Metadata, Written by workflow-extractor and Read by All Sub-Skills)

**Strict schema — fields may not be added or removed, and values may not deviate from the specification.**

```yaml
# ====== Required fields ======
paper_id: "zhao_2022_mdd_multiomics"                     # snake_case; author_year_topic
paper_title: "Gut microbiome alterations in MDD..."       # Full title
data_type: SMG                                           # Must be: 16S | SMG | multi_omics | metabolomics | other
host: human                                              # Must be: human | mouse | rat | other
sample_count: 180                                        # Integer, or "24+26" format
sequencing_platform: "Illumina NovaSeq 6000"              # String; use "not_specified" if unknown
paired_end: true                                         # true | false | "not_specified"

# ====== Optional fields (present only in specific cases) ======
status: UNPROCESSABLE | NOT_FEASIBLE                     # UNPROCESSABLE=PDF/TXT unreadable; NOT_FEASIBLE=data unavailable
bioproject_accession: "PRJNA123456"                      # BioProject/SRA/GEO/ENA accession; use "NOT_FOUND" if not found

# ====== Step list ======
canonical_steps:
  - step_id: quality_control                             # Unique identifier
    canonical_name: quality_control                      # Canonical name in pool.yaml
    source: EXPLICIT                                     # EXPLICIT | INFERRED | NOT_MENTIONED_OPTIONAL
    reason: "Trimmomatic v0.39 used for adapter trimming" # Must include paper-specific content! Generic templates are forbidden
    phase: data_processing                               # data_processing | data_analysis
```

**Strict data_type values**:

| Value | Meaning | Decision Criterion |
|-------|---------|--------------------|
| `16S` | 16S rRNA amplicon sequencing | The paper describes amplification and sequencing of a 16S region (V3-V4/V4) |
| `SMG` | Shotgun metagenomics | The paper describes whole-genome/metagenomic sequencing |
| `multi_omics` | Multi-omics | Microbiome + at least one other omics type (metabolomics/proteomics/immune profiling/MRI) |
| `metabolomics` | Metabolomics only | Only metabolites were measured |
| `other` | Nonstandard type | MR/genetics/GWAS/literature review/purely computational; no microbiome sequencing data |

**Strict host values**: `human` | `mouse` | `rat` | `other`

**reason field requirement**: Must include paper-specific content (tool name, version, method context); generic templates such as "Raw sequencing data requires quality filtering" are forbidden.

**reason format for INFERRED steps**: State the basis for inference, such as "Human gut metagenomics requires host DNA removal — paper did not describe this step"

**NOT_MENTIONED_OPTIONAL steps**: Also require an `action: skip` field.

## 4. Dependencies Between Sub-Skills (Loopbacks Allowed)

```
                    ┌──────────────────────────────────────────┐
                    │                                          │
                    ▼                                          │
workflow-extractor ──→ env-manager ──→ template-generator ──→ execution-engine ──→ report-analyzer
       │                    │                 │                      │                    │
       │                    │                 │                      │                    │
       └──── Any sub-skill returns status=blocked ──→ main skill pauses, waits for human handling ──→ invokes the same sub-skill again
                                                                                          │
       ┌──── Any sub-skill returns status=error ────→ main skill checks blocking_issues ──→ retry/repair/skip
       │
       └──── execution-engine can loop back to env-manager (e.g., environment missing) or template-generator (e.g., scripts must be regenerated)
```

### Loopback Scenarios

| Scenario | Trigger | Loopback Path |
|----------|---------|---------------|
| **Missing environment** | execution-engine finds that a tool is not installed during execution | execution-engine → env-manager → template-generator → execution-engine |
| **Parameter adjustment needed** | execution-engine fails and the user decides to change parameters | execution-engine → template-generator → execution-engine |
| **Continue after human decision** | Any sub-skill returns blocked | Current sub-skill → main skill collects answers → same sub-skill continues |
| **Resume from an intermediate step** | User specifies `--from step_05` | Main skill jumps directly to execution-engine and passes `from_step=05` |
| **Complete rerun** | User requests a fresh start | Main skill may clear workdir and restart from workflow-extractor |

## 5. summary Specification for Each Sub-Skill

### workflow-extractor → Return

```json
{
  "summary": {
    "paper_title": "Gut microbiome alterations in MDD patients...",
    "data_type": "SMG",
    "host": "human",
    "canonical_steps_count": 12,
    "explicit_steps": 8,
    "inferred_steps": 3,
    "optional_skipped": 1,
    "not_in_pool_steps": 0,
    "level3_questions_count": 3,
    "has_host_decontamination": true,
    "has_functional_profiling": true,
    "has_assembly": false,
    "has_ml": false
  }
}
```

### Step-Inference Logic of workflow-extractor

Step inference is **fully AI-directed** and flexibly considers the paper's sample type, experimental design, data source, and core claims. It does not depend on a hard-coded rules table.

Four step-source classifications:

| Source | Meaning | Decision Basis |
|--------|---------|----------------|
| **EXPLICIT** | Explicitly stated in the paper | The paper's Methods contain a corresponding description |
| **INFERRED** | Not stated in the paper, but required by the data-processing logic | AI infers from sample type/host/experimental design/claims |
| **NOT_MENTIONED_OPTIONAL** | Not stated in the paper and not required | AI determines that the step is neither EXPLICIT nor required |

Dimensions considered by AI inference: sample type (feces/skin/oral/blood/tissue/soil/marine), host type, data type (16S/SMG/multi_omics), experimental design (case-control/longitudinal/cross-sectional), and core claims.

Parameters for inferred steps all use default values (Level 2). See Section 6 of `workflow-extractor/SKILL.md` for detailed logic.

### env-manager → Return

```json
{
  "summary": {
    "total_envs_needed": 8,
    "envs_ready": 7,
    "envs_created": 2,
    "envs_fallback": 1,
    "fallback_details": [
      {"tool": "MetaPhlAn", "paper_version": "2.8", "used_version": "4.0.6", "reason": "not available via conda"}
    ],
    "total_dbs_needed": 4,
    "dbs_ready": 3,
    "dbs_missing": 1,
    "total_download_size_gb": 47,
    "disk_available_gb": 500
  }
}
```

### template-generator → Return

```json
{
  "summary": {
    "steps_total": 12,
    "scripts_generated": 15,
    "cli_only": 8,
    "cli_with_r": 5,
    "cli_with_python": 2,
    "parameters_from_paper": 12,
    "parameters_from_human": 5,
    "parameters_omitted_default": 30
  }
}
```

### execution-engine → Return

```json
{
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 14,
    "scripts_failed": 0,
    "scripts_skipped": 1,
    "total_runtime_hours": 18.5
  }
}
```

### report-analyzer → Return

```json
{
  "summary": {
    "claims_total": 12,
    "core_claims": 7,
    "supporting_claims": 5,
    "core_confirmed": 5,
    "core_trend": 1,
    "core_contradiction": 1,
    "core_inconclusive": 0,
    "global_verdict": "PARTIALLY_REPRODUCED",
    "difference_expected": 2,
    "difference_methodological": 1,
    "difference_potential": 1,
    "difference_insufficient": 0
  }
}
```

## 6. Main-Skill Orchestration Decision Tree

```
After the main skill receives a sub-skill return value:

if status == "ok" and next_action == "proceed":
    → Invoke the next sub-skill (linear progression)

elif status == "blocked":
    → Show blocking_issues to the user
    → Collect the user's answers
    → Write to human_decisions.yaml
    → Invoke the same sub-skill again, passing action=continue

elif status == "error":
    → Inspect ERROR-level messages in warnings
    → Decide automatically based on the error type:
        - RECOVERABLE → retry (up to 3 times)
        - FIXABLE → show the proposed fix to the user
        - PARAMETER_ERROR → return to template-generator and change the parameters
        - FATAL → ask the user whether to skip/abort

elif next_action == "retry":
    → Invoke the same sub-skill again (using the same arguments)
```

## 7. Data-Source Declaration

This skill system **is not responsible for acquiring or preparing raw data**. By default, before execution the user has already:

- Downloaded all raw FASTQ files (or obtained them from NCBI SRA/EBI ENA)
- Placed the raw data in the agreed `raw_data/` directory
- Identified sample-group information (case/control, etc.)
- Obtained network access to public databases

`env-manager` is responsible only for downloading tools and reference databases (such as SILVA and the MetaPhlAn marker DB), not raw sequencing data.
