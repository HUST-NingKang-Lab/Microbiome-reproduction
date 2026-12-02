# template-generator

## Contents

- Responsibilities
- Inputs
- Outputs
- 1. Script Classification
- 2. Script Architecture: Split Design
- 3. Three-level Parameter Resolution
- 4. Command Generation
- 5. R/Python Script Generation
- 6. Parallel Tools in the Analysis Stage
- 7. Generation Workflow
- 8. Return Protocol
- Design Rules
- Configuration File References

## Responsibilities

Generate executable scripts (`.sh`, `.R`, `.py`) from workflow-extractor's step_details, env-manager's env_status, and the orchestrator's human_decisions.

Generate scripts from paper parameters, validated environments and confirmed decisions. Treat command hints as suggestions and statically check scripts before execution.

## Inputs

- `workdir`: absolute path to the working directory (passed through args)
- Read from workdir:
  - `paper_meta.yaml` → data_type, paired_end, sample_count
  - `01_interpretation/step_details.yaml` → tools, versions, parameters, databases, and upstream/downstream relationships for each step
  - `04_env_check/env_status.yaml` → environment names, database paths, status
  - `human_decisions.yaml` → Level 3 user decision values
- Reference file:
  - `pool.yaml` → command_hints + environment recipes + tool metadata

## Outputs

```
05_commands/
├── _boilerplate.sh              # Shared plumbing (sourced by every step's .sh script)
├── 01_quality_control_fastp.sh
├── 02_host_decontamination_bowtie2.sh
├── 03_taxonomic_profiling_SMG_metaphlan.sh
├── 05_alpha_diversity_vegan.sh
├── 05_alpha_diversity_vegan.R
├── 06_beta_diversity_vegan.sh
├── 06_beta_diversity_vegan.R
├── 07_differential_abundance_maaslin2.sh
├── 07_differential_abundance_maaslin2.R
├── 07_differential_abundance_deseq2.sh
├── 07_differential_abundance_deseq2.R
├── 08_machine_learning_siamcat.sh
├── 08_machine_learning_siamcat.R
└── ...
```

**Naming rule**: `{step_order}_{canonical_step}_{tool_tag}.{ext}`

- Obtain step_order from the sequence of canonical_steps in paper_meta.yaml
- Obtain tool_tag from the tool's tool_tag field in pool.yaml

---

## 1. Script Classification

### 1.1 Three Script Types

| Type | Applicable Scenario | Generated Files | Examples |
|------|---------------------|-----------------|----------|
| **CLI only** | The tool is a command-line program and its parameters are complete | One `.sh` file | fastp, Bowtie2, MetaPhlAn, MEGAHIT |
| **CLI + R** | R analysis scripts (vegan, DESeq2, MaAsLin2, SIAMCAT, etc.) | `.sh` wrapper + `.R` analysis file | alpha_diversity, differential_abundance |
| **CLI + Python** | Python analysis scripts (scikit-learn, CatBoost, MOFA2, etc.) | `.sh` wrapper + `.py` analysis file | machine_learning, multi_omics_integration |

### 1.2 Decision Criteria

The AI uses `command_hints` in pool.yaml to determine which category a tool belongs to:
- `input_type` contains "TSV" + `key_flags` is null → analysis script (requires R/Python)
- `input_type` contains "FASTQ"/"FASTA" + `key_flags` has a value → CLI tool

---

## 2. Script Architecture: Split Design

**Separate plumbing from business logic.** template-generator first generates `_boilerplate.sh` once; each step script then contains only its core command and sources the boilerplate. The AI is responsible only for writing the tool command correctly; `_boilerplate.sh` handles the plumbing uniformly.

### 2.1 _boilerplate.sh (Generated Once by template-generator)

`_boilerplate.sh` is a shared file under 05_commands/ that encapsulates all repeated plumbing. The AI generates this file once; subsequent step scripts load it with `source "$SCRIPT_DIR/_boilerplate.sh"`.

It provides:
- `set -euo pipefail` and SIGINT / SIGTERM traps
- Path resolution (`WORKDIR`, `SCRIPT_DIR`)
- Concurrency protection (lock file)
- conda activation (reads the `ENV_NAME` variable set by the step script)
- Log configuration (`LOG_DIR`, `LOG_FILE`, dual output through tee)
- **samples.txt management** (see 2.1.1)
- PE pairing validation (when `MODE=PE`)
- Manifest initialization and per-sample reads/writes
- Main per-sample loop (iterates over samples.txt, skips completed samples, calls `run_sample()`)
- Interruption recovery (exit safely after the current sample completes)
- Merge hook (if the step script sets `MERGE_CMD`)
- Exit-code summary

#### 2.1.1 Master samples.txt Mechanism

**One master copy, copied at each step.** Sample names for the entire pipeline are generated only once, when the authoritative information source is established.

**Master source, in priority order**:

```
MASTER_SAMPLE_LIST="./06_output/samples.txt"

When boilerplate starts:

  1. Check whether MASTER_SAMPLE_LIST already exists → if so, copy it locally and skip the remaining checks

  2. Check whether 02_data_check/sample_mapping.tsv exists:
     → Yes: extract run_accession from the first column of sample_mapping.tsv
            and write it to MASTER_SAMPLE_LIST (the master copy)
            This is the authoritative list validated by data-validator

  3. Copy the master to $OUTPUT_DIR/samples.txt (local copy)
```

Each step operates only on its own local copy. Downstream steps copy directly from the master and do not work with file names.

**Responsibilities of a step script**:
- Set configuration variables: `ENV_NAME`, `TOOL_TAG`, `STEP_ID`, `INPUT_DIR`, `MODE`
- Copy the sample list directly from the master samples.txt
- Define the `run_sample()` function—containing only the tool command
- Optionally set `MERGE_CMD`
- Call `main`

### 2.2 Step Script Template

```bash
#!/bin/bash
#SBATCH --job-name={step_id}_{tool_tag}
#SBATCH --cpus-per-task={cpu}
#SBATCH --mem={mem_gb}G
#SBATCH --output=06_output/logs/%x_%j.log

# ====== Load plumbing ======
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "$SCRIPT_DIR/_boilerplate.sh"

# ====== Step configuration ======
ENV_NAME="env_fastp_0_23"
TOOL_TAG="fastp"
STEP_ID="01_quality_control"

# Input configuration
INPUT_DIR="./raw_data"
INPUT_GLOB="*_R1.fastq.gz"
MODE="PE"                          # PE | SE | TSV

# ====== Paper Context ======
# Paper: Zhao et al. 2022
# Original: "Readfq v8 was conducted to acquire the clean data"
# Our tool: fastp v0.23.4 (pool default)
# Reason: Readfq is minimal QC; fastp provides superior adapter trimming

# ====== Core command ======
run_sample() {
    local sample=$1     # sample = run_accession (e.g., SRR18063824)

    fastp -i "$INPUT_DIR/${sample}_R1.fastq.gz" \
          -I "$INPUT_DIR/${sample}_R2.fastq.gz" \
          -o "$OUTPUT_DIR/${sample}_${TOOL_TAG}_R1.fastq.gz" \
          -O "$OUTPUT_DIR/${sample}_${TOOL_TAG}_R2.fastq.gz" \
          --qualified_quality_phred 20 \
          --length_required 75 \
          --thread {cpu}
}

# ====== Start ======
main
```

**TSV mode** (no per-sample loop; cohort-level processing):

```bash
MODE="TSV"

run_sample() {
    # In TSV mode, run_sample processes the entire input file, not one sample at a time
    # $INPUT_FILE is the full path to the input TSV (set by boilerplate)
    local input=$INPUT_FILE
    local output="$OUTPUT_DIR/alpha_diversity_${TOOL_TAG}.tsv"

    Rscript "$SCRIPT_DIR/{step_id}_{tool_tag}.R" "$input" "$output"
}
```

### 2.3 Variables Exposed by _boilerplate.sh

| Variable | Source | Description |
|----------|--------|-------------|
| `WORKDIR` | Set by boilerplate | Root path of workdir; already the current directory |
| `SCRIPT_DIR` | Set by the step script | Directory containing the step script |
| `OUTPUT_DIR` | Set by boilerplate | `./06_output/{TOOL_TAG}/` |
| `SAMPLE_LIST` | Set by boilerplate | `$OUTPUT_DIR/samples.txt` |
| `MANIFEST` | Set by boilerplate | `$OUTPUT_DIR/.manifest.json` |
| `INPUT_FILE` | Set by boilerplate | Full input-file path in TSV mode |
| `_interrupted` | Maintained by boilerplate | Ctrl+C flag |

### 2.4 sbatch and bash Compatibility

- sbatch mode: `#SBATCH` lines take effect and resources are allocated automatically
- bash mode: `#SBATCH` lines are comments and are ignored
- `SCRIPT_DIR + source _boilerplate.sh` ensures consistent paths in both modes

---

## 3. Three-level Parameter Resolution

### 3.1 Resolution Logic

When generating scripts, determine the source of each parameter as follows:

```
for each parameter in step_details.yaml:
  if parameter has paper_value (source: EXPLICIT):
    → Write it into the script and mark it # Paper-specified parameter
  elif parameter.name in human_decisions:
    → Write it into the script and mark it # User-specified parameter (Level 3)
  else:
    → Do not write it; let the tool use its built-in default
    → Only required parameters in key_flags receive common values selected by the AI for the data type
```

### 3.2 Three-level Priority

| Level | Source | Handling |
|-------|--------|----------|
| L1 (PAPER) | Parameters with source=EXPLICIT in step_details.yaml | Write directly into the script command |
| L2 (DEFAULT) | The tool's built-in defaults | **Do not write**—omit them and let the tool use its built-in defaults |
| L2 (MUST) | Parameters required by key_flags but not mentioned in the paper | AI selects values based on the data type |
| L3 (HUMAN) | resolved_value in human_decisions.yaml | Write into the script, overriding defaults |

### 3.3 Script Comments Must Include Paper Context

The opening comment block of every script must appear after the shell boilerplate and before the actual command, and must include paper context:

```bash
# ====== Paper Context ======
# Paper: Zhao et al. 2022 — Multi-omics gut microbiome in MDD
# Original method: "Readfq v8 was conducted to acquire the clean data"
# Paper tool: Readfq v8 → Our tool: fastp v0.23.4 (pool default)
# Reason: Readfq is minimal QC; fastp provides superior adapter trimming & reporting
# ============================
```

For INFERRED steps, the comment must explain the basis for the inference:
```bash
# Reason (INFERRED): Human gut metagenomics requires host DNA removal —
#   paper did not describe this step. Using Bowtie2 against GRCh38.
```

Do not use generic language such as "Performing quality control" in script comments without any paper-specific context.

---

## 4. Command Generation

### 4.1 Information Used by the AI to Generate Commands

When generating each command, the AI combines the following information:

| Information Source | What It Provides |
|--------------------|------------------|
| pool.yaml command_hints | paired_handling, key_flags, db_flag, merge_step, notes |
| pool.yaml tool_metadata | tool_tag, environment |
| env_status.yaml | environment path, database path |
| step_details.yaml | input/output modes, PE/SE, paper parameters |
| The AI's own knowledge | Exact CLI syntax for the tool |

### 4.2 Mandatory Constraints for Command Generation

The AI must not violate any of the following rules when generating commands:

**Environment names**:
- The environment name used by `conda activate <env>` in `.sh` **must** come from `env_status.yaml`; never infer it independently
- Environment names follow the strict format `env_<tool>_<major>_<minor>`, such as `env_metaphlan_4_0`

**Key parameters**:
- Every parameter listed in `command_hints.key_flags` **must** appear in the command; none may be omitted
- For example, MetaPhlAn's `--input_type` must appear in the command

**Database paths**:
- Database paths **must** come from the `databases` section of `env_status.yaml`
- Embed them using the format in `command_hints.db_flag`, such as `--bowtie2db {db_path}`

**Input/output paths**:
- INPUT and OUTPUT **must** use the tool_tag directory structure
- Read INPUT from the upstream tool_tag directory and write OUTPUT to the current tool_tag directory
- Path format: `./06_output/{tool_tag}/{sample}_{tool_tag}_{descriptor}.ext`

**R/Python scripts**:
- The R package name **must** match the tool described by the paper (for example, if the paper uses vegan, the R script must use `library(vegan)`)
- Never substitute a different package without authorization (for example, do not write edgeR when the paper uses DESeq2)

### 4.3 Per-sample Loops vs Cohort-level Processing

The AI determines the loop mode from command_hints. `_boilerplate.sh` automatically selects behavior based on the `MODE` variable:

```
MODE="PE" or MODE="SE":
  → Per-sample loop; boilerplate automatically handles samples.txt, the manifest, and interruption recovery
  → The AI only needs to write the single-sample command in run_sample()
  → If the step sets MERGE_CMD, run the merge automatically after all samples complete

MODE="TSV":
  → Cohort-level processing; boilerplate calls run_sample() once
  → run_sample() receives the INPUT_FILE variable (the full TSV path)
  → Do not generate .manifest.json and do not track individual samples
```

**Source of sample names**: obtain them from the first column of `02_data_check/sample_mapping.tsv` (the authoritative list validated by data-validator). Use run_accession (normally an SRR identifier) consistently throughout the pipeline.

**Recovery behavior** (handled automatically by `_boilerplate.sh`; the AI does not need to manage it):
| Scenario | Behavior |
|----------|----------|
| First run | Create manifest → execute samples one at a time |
| Rerun after a crash | Skip completed samples → resume from the checkpoint |
| After an execution-engine recovery scan | Reset "running" samples → rerun them |
| Ctrl+C | Exit safely after the current sample completes |

### 4.3 Input/Output Path Derivation

```
For each step, the AI traces upstream:
  1. step_details.yaml.inputs.from_step → upstream canonical step
  2. pool.yaml.tools.{upstream_step}.primary.tool_tag → upstream tool_tag
  3. pool.yaml.tools.{upstream_step}.primary.command_hints.output_per_sample → upstream output pattern
  4. Determine INPUT_DIR and the file glob

OUTPUT_DIR for the current step:
  Extract tool_tag from pool.yaml command_hints.output_per_sample → "./06_output/{tool_tag}/"
```

All input/output paths must be **relative to the WORKDIR root**.

### 4.4 Merge Steps

For per-sample tools, generate a merge command at the end of the `.sh` file:
```bash
# ====== Merge ======
echo "Merging per-sample profiles..."
merge_metaphlan_tables.py ./06_output/metaphlan/*_metaphlan_profile.tsv \
    > ./06_output/metaphlan/species_abundance_metaphlan.tsv
```

Cohort-level analysis steps use the merged artifact directly as their input.

### 4.5 MAG Bin Renaming

For steps that need to combine bins, the AI automatically inserts logic that prefixes sequence headers with sample names:
```bash
# Prefix each sample's bin sequence headers with its sample name
for fasta in ./06_output/binner/*_bins/*.fa; do
    sample=$(basename $(dirname "$fasta") _bins)
    sed -i "s/^>/>${sample}_/" "$fasta"
done
cat ./06_output/binner/*_bins/*.fa > ./06_output/derep/all_bins.fa
```

---

## 5. R/Python Script Generation

### 5.1 Structure

The `.sh` wrapper handles environment setup and argument passing:

```bash
#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKDIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$WORKDIR" || exit 1

source $(conda info --base)/etc/profile.d/conda.sh
conda activate env_r_microbiome_4_3

INPUT="./06_output/metaphlan/species_abundance_metaphlan.tsv"
OUTPUT="./06_output/vegan/alpha_diversity_vegan.tsv"
mkdir -p "$(dirname "$OUTPUT")"

Rscript "$SCRIPT_DIR/05_alpha_diversity_vegan.R" "$INPUT" "$OUTPUT" shannon simpson chao1
```

The `.R` / `.py` script receives all paths through command-line arguments:

```r
#!/usr/bin/env Rscript
# Pass all paths through command-line arguments; do not hardcode them
args <- commandArgs(trailingOnly = TRUE)
input_file <- args[1]
output_file <- args[2]
indexes <- args[-c(1, 2)]

library(vegan)
abund <- read.table(input_file, header = TRUE, row.names = 1, sep = "\t", check.names = FALSE)
# ... Computation logic ...
write.table(result, output_file, sep = "\t", row.names = FALSE, quote = FALSE)
```

```python
#!/usr/bin/env python3
import sys
input_file = sys.argv[1]
output_file = sys.argv[2]
# ... Computation logic ...
```

### 5.2 How the AI Generates R/Python Code

The AI generates analysis code from the following information:

| Information | Purpose |
|-------------|---------|
| pool.yaml command_hints.notes | Package names, function names, analysis workflow |
| step_details.yaml.parameters | Custom parameters |
| input_type | Input data format |
| output_per_sample | Output file path and format |
| The AI's own R/Python knowledge | Exact API syntax |

---

## 6. Parallel Tools in the Analysis Stage

When one canonical step has multiple tools (from alternatives), generate an independent script for each tool:

```
05_commands/
  07_differential_abundance_maaslin2.sh
  07_differential_abundance_maaslin2.R
  07_differential_abundance_deseq2.sh
  07_differential_abundance_deseq2.R
  07_differential_abundance_ancombc.sh
  07_differential_abundance_ancombc.R
```

Each script has independent paths, uses the same input, and writes to a different tool_tag directory. execution-engine schedules them for sequential or parallel execution.

---

## 7. Generation Workflow

```
template-generator receives action=generate
         │
         ▼
┌─────────────────────────────────────────────┐
│ 1. Read inputs                              │
│    - paper_meta.yaml                        │
│    - step_details.yaml                      │
│    - env_status.yaml                        │
│    - human_decisions.yaml                   │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 2. Iterate over each canonical step         │
│    - Skip source=NOT_MENTIONED_OPTIONAL     │
│    - Skip canonical_name=NOT_IN_POOL        │
│    - Determine step_order (paper_meta.yaml) │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 3. For each step's tool:                    │
│    - Read command_hints from pool.yaml      │
│    - Resolve the I/O chain                  │
│      (upstream output → current input)      │
│    - Apply three-level parameter resolution │
│    - AI generates .sh (+ .R/.py if needed) │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 4. Write to the 05_commands/ directory      │
└──────────┬──────────────────────────────────┘
           │
           ▼
      Return to the orchestrator
```

---

## 8. Return Protocol

```json
{
  "skill": "template-generator",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "steps_total": 12,
    "scripts_generated": 15,
    "cli_only": 8,
    "cli_with_r": 5,
    "cli_with_python": 2,
    "parameters_from_paper": 12,
    "parameters_from_human": 5,
    "parameters_omitted_default": 30
  },
  "artifacts": [
    "05_commands/01_quality_control_fastp.sh",
    "05_commands/02_host_decontamination_bowtie2.sh",
    "05_commands/03_taxonomic_profiling_SMG_metaphlan.sh",
    "05_commands/05_alpha_diversity_vegan.sh",
    "05_commands/05_alpha_diversity_vegan.R",
    "05_commands/06_beta_diversity_vegan.sh",
    "05_commands/06_beta_diversity_vegan.R",
    "05_commands/07_differential_abundance_maaslin2.sh",
    "05_commands/07_differential_abundance_maaslin2.R",
    "05_commands/07_differential_abundance_deseq2.sh",
    "05_commands/07_differential_abundance_deseq2.R",
    "05_commands/07_differential_abundance_ancombc.sh",
    "05_commands/07_differential_abundance_ancombc.R",
    "05_commands/08_machine_learning_siamcat.sh",
    "05_commands/08_machine_learning_siamcat.R"
  ],
  "warnings": [
    {"level": "INFO", "message": "30 parameters omitted (using tool defaults)"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

---

## Design Rules

- `module-protocol.md` — sub-skill data protocol, workdir schema, and return format
- `error-handling.md` — error-handling and retry strategy (used by execution-engine)

## Configuration File References

- `pool.yaml` — command_hints + tool_tag + tool metadata
- `databases.yaml` — database-path configuration
