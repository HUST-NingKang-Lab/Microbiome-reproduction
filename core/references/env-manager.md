# env-manager

## Contents

- Responsibilities
- Inputs
- Outputs
- 1. Environment Naming Convention
- 2. Core Workflow
- 3. Environment Detection and Matching
- 4. Environment Creation (Recipe Execution)
- 5. Installation Failure Handling (Conda → Mamba → Dynamic AI Analysis)
- 6. Shared R/Python Environments
- 7. Database Management
- 8. Tool Validation
- 9. Environment Status Report
- Summary
- Environments
- Databases
- Warnings
- 10. Return Protocol
- Design Requirements
- Configuration-File References

## Responsibilities

Manage inspection, creation, and validation of Conda environments, along with reference-database download and configuration. Read tool requirements from `step_details.yaml`, read recipes and database information from `pool.yaml`, and output a complete environment status report.

Use conda env list for discovery. Verify candidate tools with version and health checks. Obtain approval before creating or changing environments.

## Inputs

- `workdir`: absolute path to the working directory (passed through args)
- Read from workdir:
  - `paper_meta.yaml` → obtain `data_type` and `canonical_steps`
  - `01_interpretation/step_details.yaml` → obtain the tools, versions, and databases required by each step
- Reference files:
  - `pool.yaml` → environment recipe commands + tool metadata
  - `databases.yaml` → default database list

## Outputs

```
04_env_check/
├── env_requirements.md    # Human-readable environment requirements report
└── env_status.yaml        # Machine-readable environment status
```

---

## 1. Environment Naming Convention

### 1.1 Format

```
env_<tool>_<major>_<minor>

Examples:
  env_metaphlan_4_0       # MetaPhlAn 4.0.6
  env_fastp_0_23          # fastp 0.23.4
  env_qiime2_2024_2       # QIIME2 2024.2
  env_r_microbiome_4_3    # R 4.3 + microbiome packages
```

### 1.2 Relationship Between Version Numbers and Environment Names

The version of a data-processing tool **must correspond exactly to the environment name**:
- `env_fastp_0_23` → fastp major/minor version 0.23.x
- Extract major.minor from the environment name: `0_23` → `0.23`

### 1.3 Parsing Rules

Identify environments whose names begin with `env_` in the output of `conda env list`, then parse the tool name and version. Identify the shared R environment (`env_r_microbiome_4_3`) by the presence of `r_microbiome` in its name.

---

## 2. Core Workflow

```
env-manager receives action=check
         │
         ▼
┌─────────────────────────────────────────────┐
│ 1. Read inputs                              │
│    - paper_meta.yaml                        │
│    - 01_interpretation/step_details.yaml    │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 2. Parse the tool + version for each step    │
│    - canonical_name == NOT_IN_POOL → skip    │
│    - Version given → exact match (e.g., MetaPhlAn 4.0) │
│    - No version → pool.yaml default version  │
│    - Tool absent from pool → AI searches conda/mamba │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 3. For each tool: check whether its environment exists │
│    conda env list | grep env_<tool>_X_Y     │
│                                             │
│    ├─ Exists → validate tool availability     │
│    │   ├─ standalone tool → --version         │
│    │   └─ db-dependent tool → check database binding │
│    │                                        │
│    └─ Missing → execute recipe to create it   │
│        ├─ Success → validate as above         │
│        └─ Failure → AI analyzes it (see Section 5) │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 4. Database checks                            │
│    - Collect databases required by all steps  │
│    - Determine type: runtime_path / pre_bind / │
│      self_install (see Section 7)              │
│    - Check existence + file size               │
│    - Paper version ≠ default → AI finds download source │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 5. Generate reports                           │
│    - 04_env_check/env_requirements.md       │
│    - 04_env_check/env_status.yaml           │
│    - Summarize warnings + blocking_issues     │
└──────────┬──────────────────────────────────┘
           │
           ▼
      Return to the orchestrator
```

---

## 3. Environment Detection and Matching

### 3.1 Scan Existing Environments

```bash
conda env list
```

Extract every environment name beginning with `env_` from the output. This is the sole data source; do not maintain a separate registry.

### 3.2 Match by Scenario

**Scenario 1: The environment already exists**

```
Paper requires: MetaPhlAn 4.0
conda env list → env_metaphlan_4_0 exists
→ Use it directly; no action required
```

**Scenario 2: The environment is missing and pool.yaml has a recipe**

```
Paper requires: MetaPhlAn 4.0
conda env list → env_metaphlan_4_0 is absent
pool.yaml environments.env_metaphlan_4_0.recipe → exists
→ Execute the recipe to create the environment (see Section 4)
```

**Scenario 3: The paper specifies a tool/version absent from the pool**

```
Paper requires: MetaPhlAn 3.0 (the pool contains only 4.0)
Steps:
  1. The AI runs conda search metaphlan=3.0 to check availability
  2. Available → the AI generates a recipe to create env_metaphlan_3_0
  3. Unavailable → downgrade the version (Scenario 4)
```

**Scenario 4: The version is unavailable through Conda → downgrade**

```
Paper requires: MetaPhlAn 2.8
conda search metaphlan=2.8 → unavailable
→ The AI decides to downgrade to the pool default, 4.0.6
→ Use env_metaphlan_4_0
→ Record warning: "MetaPhlAn 2.8 not available, using 4.0.6"
```

**Scenario 5: The paper does not specify a version**

```
Paper: "MetaPhlAn was used" (no version)
→ Use the default MetaPhlAn version in pool.yaml: 4.0.6
→ Target environment: env_metaphlan_4_0
→ Handle according to Scenario 1 or 2
```

**Scenario 6: A new tool is absent from the pool**

```
Paper: "ToolX was used"
pool.yaml → ToolX is absent from tools
→ The AI runs conda search toolx
→ Available → the AI generates a recipe + environment name + recommendation to update pool.yaml
→ Unavailable → the AI determines whether an alternative tool exists
```

---

## 4. Environment Creation (Recipe Execution)

### 4.1 Recipe Source

Installation commands for all environments come from the `environments` section of `pool.yaml`:

```yaml
environments:
  env_fastp_0_23:
    recipe: "conda create -n env_fastp_0_23 -c bioconda -c conda-forge fastp=0.23.4 multiqc=1.21 -y"
```

### 4.2 Recipe Execution Rules

- **Data-processing tools**: pin the exact version and make it match the environment name. For example, `fastp=0.23.4` (not `fastp>=0.23`)
- **Shared R/Python environments**: specify the major version for the base environment (r-base / python), but do not pin package versions; let the package manager resolve compatibility
- A recipe is a fixed command; env-manager executes it exactly as written
- The AI generates a recipe for a new tool (Scenario 6) after querying Conda, but it must follow the constraints in 4.4

### 4.3 Installation Failure Handling

See Section 5.

### 4.4 Mandatory Constraints for Recipe Generation

When the AI generates an environment recipe, it must follow these rules:

**Version rules**:
- Data-processing tools: pin exact versions. Use `fastp=0.23.4`; do not use `fastp>=0.23`
- Shared R/Python environments: pin the base version (`python=3.11`), but do not pin package versions
- Environment name and tool version must correspond: `env_fastp_0_23` → `fastp=0.23.4`

**Channel rules**:
- Prefer `-c bioconda -c conda-forge`
- Do not use `-c defaults` as the primary channel
- Use a dedicated channel only when a tool is available exclusively there (for example, qiime2)

**Never include the following in a recipe**:
- Database download/installation commands (handled by env-manager's database management in Section 7)
- Interactive confirmation (the command must include `-y`)
- System-level packages (`apt install`, `yum install`)

---

## 5. Installation Failure Handling (Conda → Mamba → Dynamic AI Analysis)

### 5.1 Workflow

```
Recipe execution fails
  │
  ├─ 1. Retry with Conda (run the original command once more)
  │     ↓ fails
  ├─ 2. mamba create (same packages; let Mamba resolve dependencies)
  │     ↓ fails
  ├─ 3. The AI analyzes the error log
  │     - Determine whether the issue is a dependency conflict, incompatible glibc, missing channel, and so on
  │     - Attempt a targeted fix based on the actual error type
  │     - Choose the repair strategy autonomously (no fixed limit on the number of steps)
  │     ↓ repair fails
  └─ 4. Ask the user to intervene manually
        - Show the complete error log
        - Show the repair steps already attempted by the AI
        - Suggest possible directions for resolution
```

### 5.2 Common Directions for AI Analysis (Guidance, Not Mandatory Steps)

- Dependency conflict → adjust package versions or relax constraints
- Missing channel → search for the correct channel
- Incompatible glibc version → try downgrading the relevant package or using an older conda-forge build
- Incompatible Python/R version → adjust the base-environment version

These are only troubleshooting directions. The AI must choose a strategy dynamically based on the actual error; this is not a mandatory checklist.

### 5.3 Final Failure

```
Show:
  - Complete logs from every attempt
  - Suggested alternative tools (from `alternatives` for that step in pool.yaml)
  - Ask the user: switch to an alternative tool / repair manually / skip this step
```

---

## 6. Shared R/Python Environments

### 6.1 Strategy: Family Buckets

`env_r_microbiome_4_3` and `env_ml_python_3_11` are shared environments with as many commonly used packages preinstalled as practical.

### 6.2 Package-Installation Rules

- Verify R/Python and key package versions with minimal import/load tests.
- Record resolved package versions in env_status.yaml when unpinned.
- Test compatibility of the resolved dependency set.

### 6.3 Missing Packages at Runtime

If execution-engine discovers that an R package is missing while running a script:
1. The AI inspects the error message
2. Show the remediation command and impact; obtain approval before installing.
3. If installation fails (for example, because of dependency conflicts), the AI determines whether a separate environment is needed

### 6.4 Handling Incompatible Packages

When conflicting packages cannot coexist in the same environment:
- The AI analyzes the cause of incompatibility
- Recommend creating a separate environment for the conflicting package
- Create it only after asking the user for confirmation

---

## 7. Database Management

### 7.1 Three Database Types

| Type | Name | Description | Examples | env-manager action |
|------|------|------|------|-----------------|
| Type 1 | `runtime_path` | Path is specified when the tool runs | human_GRCh38, silva | Ensure the file exists + validate its size |
| Type 2 | `pre_bind` | Requires a binding command for registration | checkm_data, gtdb | Download → execute bind_command → validate |
| Type 3 | `self_install` | The tool provides its own installation command | metaphlan_db, kraken2 | Run the tool's built-in installation command |

### 7.2 Database-Version Selection

```
The paper specifies a database version:
  ├─ Same as the default → use directly
  ├─ Different but downloadable → the AI locates a download source and downloads it
  └─ Retired/unavailable → the AI determines whether the default can substitute for it and records the version downgrade

The paper does not specify a version:
  → Use the default version in databases.yaml
```

### 7.3 Download and Validation

- **Locate URL**: the AI is responsible for finding the download URL and testing its accessibility
- **Validate size**: after downloading, compare file size with the `size` field in databases.yaml
- **Incorrect size**: notify the user; do not retry automatically
- **Interrupted download**: the user must manually restart interrupted large-file downloads; env-manager does not support resumable transfers

### 7.4 Path Configuration

- `db_root` is configured in databases.yaml and can be changed by the user
- The path for each database can be overridden individually
- After a Type 2 database is downloaded, env-manager executes the binding command (for example, `checkm data setRoot`)

---

## 8. Tool Validation

### 8.1 Two Validation Methods

**Standalone tools** (fastp, Bowtie2, MetaPhlAn, and similar tools):
```bash
conda run -n env_xxx <tool> --version
```
→ Exit code 0 and output containing a version number = pass
→ Can be validated without a database

**Database-dependent tools** (CheckM, GTDB-Tk, and similar tools):
- The database must be downloaded and bound first
- Functional validation can be performed only after binding
- Do not validate with `--version`; run a lightweight functional test instead (for example, check the exit code after `checkm data setRoot`)

### 8.2 Validation Failure Handling

- The environment exists but the tool cannot run → the AI analyzes the cause
- The environment may be corrupted → try `conda env update` or rebuild it

---

## 9. Environment Status Report

### 9.1 env_requirements.md (Human-Readable)

```markdown
# Environment Requirements — <paper_id>

## Summary
- Total environments needed: 8
- Ready: 7
- To be created: 1
- Fallback: 1

## Environments
| Environment | Status | Tool | Version | Action |
|-------------|--------|------|---------|--------|
| env_fastp_0_23 | ✅ Ready | fastp | 0.23.4 | None |
| env_metaphlan_4_0 | ✅ Ready | MetaPhlAn | 4.0.6 | None |
| env_metaphlan_2_8 | ⚠️ Fallback | MetaPhlAn | 2.8→4.0.6 | Using env_metaphlan_4_0 |
| env_kraken2_2_1 | 🔧 Create | Kraken2 | 2.1.3 | conda create from recipe |

## Databases
| Database | Status | Size | Action |
|----------|--------|------|--------|
| metaphlan_db | ✅ Ready | 15 GB | None |
| kraken2_standard | ❌ Missing | 47 GB | Download via kraken2-build |
| silva_138 | ⚠️ Fallback | 500 MB | SILVA 123 retired, using 138.1 |

## Warnings
- MetaPhlAn 2.8 → 4.0.6 fallback (version not available via conda)
- SILVA 123 retired → 138.1 (taxonomy may differ)
```

### 9.2 env_status.yaml (Machine-Readable)

```yaml
paper_id: paper_xxx
checked_at: "2026-05-26 16:00:00"

environments:
  env_fastp_0_23:
    status: ready
    action: none
    version: "0.23.4"

  env_metaphlan_4_0:
    status: ready
    action: none
    version: "4.0.6"

databases:
  metaphlan_db:
    status: ready
    type: self_install
    path: /data/databases/metaphlan/mpa_latest

  kraken2_standard:
    status: missing
    type: self_install
    path: /data/databases/kraken2/standard
    size_gb: 47

summary:
  total_envs_needed: 8
  envs_ready: 7
  envs_created: 0
  envs_fallback: 1
  total_dbs_needed: 4
  dbs_ready: 3
  dbs_missing: 1
  total_download_size_gb: 47
  disk_available_gb: 300
```

---

## 10. Return Protocol

```json
{
  "skill": "env-manager",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "total_envs_needed": 8,
    "envs_ready": 7,
    "envs_created": 0,
    "envs_fallback": 1,
    "fallback_details": [
      {
        "tool": "MetaPhlAn",
        "paper_version": "2.8",
        "used_version": "4.0.6",
        "reason": "Version 2.8 not available via conda"
      }
    ],
    "total_dbs_needed": 4,
    "dbs_ready": 3,
    "dbs_missing": 1,
    "total_download_size_gb": 47,
    "disk_available_gb": 300
  },
  "artifacts": [
    "04_env_check/env_requirements.md",
    "04_env_check/env_status.yaml"
  ],
  "warnings": [
    {"level": "WARNING", "message": "MetaPhlAn 2.8 → 4.0.6 fallback"},
    {"level": "INFO", "message": "kraken2_standard DB needs download (~47 GB)"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

---

## Design Requirements

- `module-protocol.md` — subskill data protocol, workdir schema, and return format

## Configuration-File References

- `pool.yaml` — environment recipes + tool-version pool + tool_metadata
- `databases.yaml` — default database path configuration
