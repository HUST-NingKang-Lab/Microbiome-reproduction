# env-manager Sub-Skill Specification

## Contents

- 1. Core Principles
- 2. Environment Naming Convention
- 3. Six Path Scenarios
- 4. Environment Recipe System
- 5. Shared R/Python Environments
- 6. Tool Validation
- 7. Installation-Failure Handling
- 8. Database Management
- 9. env-manager Inputs and Outputs
- 10. Return Protocol

## 1. Core Principles

1. Discover candidates with conda env list and verify versions and minimum health.
2. **Recipe-driven creation** — Every environment has one unique recipe command in pool.yaml; do not depend on yml files
3. **Environment names contain no periods** — Use underscores throughout: `env_metaphlan_4_0`
4. Diagnose failures, substitutions and URLs; obtain user approval before installations, changes and large downloads.
5. **Databases have three types** — runtime_path / pre_bind / self_install, each handled differently

---

## 2. Environment Naming Convention

### 2.1 Format

```
env_<tool>_<major>_<minor>

Examples:
  env_metaphlan_4_0       # MetaPhlAn 4.0.6
  env_fastp_0_23          # fastp 0.23.4
  env_qiime2_2024_2       # QIIME2 2024.2
  env_r_microbiome_4_3    # R 4.3 + microbiome packages
```

### 2.2 Relationship Between Version Numbers and Environment Names

The version of a data-processing tool must correspond exactly to the environment name:
- `env_fastp_0_23` = fastp 0.23.x
- `env_bowtie2_2_5` = Bowtie2 2.5.x

Parse the version in the environment name from right to left: the last two numeric segments separated by `_` are major.minor; the preceding part, after removing the `env_` prefix, is the tool name.

---

## 3. Six Path Scenarios

### Scenario Overview

```
Paper says Tool X.Y is required
  │
  ├─ Scenario 1: env_tool_X_Y already exists → use directly + validate
  │
  ├─ Scenario 2: environment does not exist, pool.yaml has a recipe → execute recipe to create it
  │
  ├─ Scenario 3: paper specifies a version not in the pool → AI searches Conda and generates a recipe
  │
  ├─ Scenario 4: that version is unavailable from Conda (too old/new) → fall back + warn
  │
  ├─ Scenario 5: paper does not specify a version → use the pool default
  │
  └─ Scenario 6: tool is not in the pool → AI searches Conda and recommends adding it to the pool
```

### 3.1 Scenario 1: Environment Already Exists

```
Paper: "MetaPhlAn 4.0 was used"
Check: conda env list | grep "env_metaphlan_4_0"
Result: exists

Handling:
  1. Run --version to verify tool availability
  2. Standalone tool → use directly if validation passes
  3. DB-dependent tool → additionally check database-binding state

Return: {"env_name": "env_metaphlan_4_0", "status": "ready", "action": "none"}
```

### 3.2 Scenario 2: Environment Does Not Exist, pool.yaml Has a Recipe

```
Paper: "MetaPhlAn 4.0 was used"
Check: conda env list → does not exist
Check: pool.yaml environments.env_metaphlan_4_0.recipe → exists

Handling:
  1. Execute recipe: conda create -n env_metaphlan_4_0 -c bioconda -c conda-forge metaphlan=4.0.6 bowtie2=2.5.4 -y
  2. A recipe is an immutable command; execute it as written
  3. Success → validate tool availability
  4. Failure → follow the installation-failure handling workflow (Section 7)

Return: {"env_name": "env_metaphlan_4_0", "status": "ready", "action": "created_from_recipe"}
```

### 3.3 Scenario 3: Paper Specifies a Version Not Present in the Pool

```
Paper: "MetaPhlAn 3.0 was used" (the pool contains only 4.0)
Check: conda env list → no env_metaphlan_3_0
Check: pool.yaml → no env_metaphlan_3_0 recipe

Handling:
  1. AI searches: conda search metaphlan=3.0
  2. Available → AI generates a recipe and creates env_metaphlan_3_0
  3. Unavailable → proceed to Scenario 4 (fallback)

Return: {"env_name": "env_metaphlan_3_0", "status": "ready", "action": "created_new_version"}
```

### 3.4 Scenario 4: Version Unavailable from Conda → Fallback

```
Paper: "MetaPhlAn 2.8 was used"
conda search metaphlan=2.8 → unavailable

Handling:
  1. Determine fallback target: the MetaPhlAn default in the pool = 4.0.6 → env_metaphlan_4_0
  2. AI evaluates the impact of the version difference:
     - MetaPhlAn versions 2 and 4 use different database marker genes
     - Taxonomic annotations may differ
     - Classify as EXPECTED_DIFFERENCE
  3. Fall back automatically + record a warning

Return: {
  "env_name": "env_metaphlan_4_0",
  "status": "ready",
  "action": "fallback_from_unavailable",
  "warning": "MetaPhlAn 2.8 not available via conda, using 4.0.6"
}
```

### 3.5 Scenario 5: Paper Does Not Specify a Version

```
Paper: "MetaPhlAn was used" (no version number)

Handling:
  1. Look up the MetaPhlAn default version in pool.yaml: 4.0.6
  2. Target environment: env_metaphlan_4_0
  3. Handle according to Scenario 1/2

Return: {
  "env_name": "env_metaphlan_4_0",
  "status": "ready",
  "action": "pool_default",
  "note": "The paper did not specify a version; using pool default 4.0.6"
}
```

### 3.6 Scenario 6: New Tool Not in the Pool

```
Paper: "ToolX was used" (this tool is absent from pool.yaml tools)

Handling:
  1. AI searches: conda search toolx
  2. Available → AI determines an environment name, generates a recipe, and creates the environment
  3. Tell the user: "New tool ToolX detected. Consider adding to pool.yaml."
  4. Unavailable → AI analyzes whether an alternative tool exists and advises the user

Return: {
  "env_name": "env_toolx_X_Y",
  "status": "ready",
  "action": "new_tool_added"
}
```

---

## 4. Environment Recipe System

### 4.1 Recipe Location

All recipes are in the `environments` section of `pool.yaml`:

```yaml
environments:
  env_fastp_0_23:
    recipe: "conda create -n env_fastp_0_23 -c bioconda -c conda-forge fastp=0.23.4 multiqc=1.21 -y"
```

### 4.2 Recipe Rules

| Environment Type | Version Constraint | Description |
|------------------|:------------------:|-------------|
| Data-processing tool | Exact pin | `fastp=0.23.4`; do not use `>=` |
| Shared R environment | Constrain base version, do not pin packages | `r-base>=4.3`; no versions in install.packages |
| Shared Python environment | Constrain base version, do not pin packages | `python=3.11`; do not pin other package versions |

### 4.3 Recipe Execution

- env-manager reads the recipe string from pool.yaml
- Execute it directly without modification
- Recipes for new tools (Scenarios 3/6) are generated dynamically by the AI

---

## 5. Shared R/Python Environments

### 5.1 Strategy

`env_r_microbiome_4_3` and `env_ml_python_3_11` use a "family bucket" strategy: preinstall as many commonly used packages as practical, without checking the version of every package.

### 5.2 Package-Management Rules

- Preinstall common packages at creation time (phyloseq, vegan, DESeq2, Maaslin2, etc.)
- Record resolved versions for unpinned packages.
- Check critical versions and perform minimal load tests.

### 5.3 Package Missing at Runtime

If execution-engine discovers a missing R/Python package while running a script:
1. AI detects the error message
2. Show the proposed install.packages, BiocManager::install or pip install command and obtain approval.
3. Installation fails → AI analyzes the cause of the dependency conflict
4. Multiple packages cannot coexist → recommend creating an isolated environment and ask the user

### 5.4 Handling Incompatible Packages

When package-version conflicts required by different steps cannot be resolved in one environment:
1. AI analyzes and presents the reason for the conflict
2. Recommend creating an isolated environment for the conflicting package
3. Create the new environment after user confirmation

---

## 6. Tool Validation

### 6.1 Two Validation Methods

| Type | Example Tools | Validation Method | Prerequisite |
|------|---------------|-------------------|--------------|
| Standalone | fastp, Bowtie2, MetaPhlAn | `tool --version` | Environment installed |
| DB-dependent | CheckM, GTDB-Tk | Functional test after binding | Database downloaded + bound |

### 6.2 Standalone Validation

```bash
conda run -n env_xxx <tool> --version
```
→ Exit code 0 and output includes a version number → pass
→ Failure → AI analyzes the cause; the environment may need to be rebuilt

### 6.3 Validation of Database-Dependent Tools

Tools such as CheckM and GTDB-Tk may fail on `--version` when no database is available.
Validation procedure:
1. Create the environment
2. Download the database (if it has not been downloaded)
3. Execute the binding command (for the pre_bind type)
4. Run a lightweight functional test to verify availability

---

## 7. Installation-Failure Handling

### 7.1 Fallback Chain

```
Recipe execution fails
  │
  ├─ 1. Retry Conda (run the original command once more)
  │     ↓ Failure
  │
  ├─ 2. mamba create (same packages; let Mamba resolve dependencies)
  │     ↓ Failure
  │
  ├─ 3. AI intervenes and analyzes the error log
  │     - Analyze the specific cause (dependency conflict/glibc/channel/...)
  │     - Attempt a targeted fix appropriate to the error type
  │     - No fixed limit on repair steps; AI decides dynamically
  │     ↓ AI repair also fails
  │
  └─ 4. Ask the user for manual intervention
       - Show the complete error log
       - Show every repair step attempted by the AI
       - Suggest an alternative tool or direction for manual resolution
```

### 7.2 Directions for AI Analysis (Non-Mandatory Steps)

The following are possible directions for AI troubleshooting, but the AI must decide dynamically based on the actual error:

- Dependency conflict → adjust package-version constraints or relax restrictions
- Missing channel → find the correct Conda channel
- Incompatible glibc version → try downgrading the affected package or using an older source
- Python/R version conflict → adjust the base environment version
- Network issue → advise the user to check the network or switch mirrors

### 7.3 Final Failure

```
"FAILED TO INSTALL: MetaPhlAn 4.0

 === Installation attempts ===
[1/3] conda create → FAILED: dependency conflict
[2/3] mamba create → FAILED: same conflict
[3/3] AI analysis → glibc incompatibility, attempted downgrade → FAILED

Options:
  [a] Use alternative: MetaPhlAn 4.0 → mOTUs 3.0 (installed)
  [b] Try manual installation
  [c] Skip this step
  [d] Abort workflow

AI recommends: [a] (mOTUs provides comparable species-level profiling)
"
```

---

## 8. Database Management

### 8.1 Three Types

| Type | Name | Description | Example | env-manager Action |
|------|------|-------------|---------|--------------------|
| `runtime_path` | Runtime path | Tool receives the path through an argument | human_GRCh38, silva | Ensure files exist + validate size |
| `pre_bind` | Pre-binding required | Tool must register the database path | checkm_data, gtdb | Download → bind_command → validate |
| `self_install` | Tool-managed installation | Tool has a built-in download command | metaphlan_db, kraken2 | Run the tool's installation command |

### 8.2 Version Selection

```
Paper specifies a database version:
  ├─ Matches the default → use directly
  ├─ Different version → AI locates the appropriate download
  └─ Retired → AI determines whether to fall back to the default

Paper does not specify one:
  → Use the default version in databases.yaml
```

### 8.3 Download and Validation

- **URL discovery**: AI dynamically finds a download URL and tests its accessibility
- **The download field in databases.yaml is for reference only**; the AI must validate it
- **Integrity**: Compare file size after download; tell the user if it does not match
- **Interrupted large files**: Resume is not supported; the user handles this manually

### 8.4 Path Configuration

- `db_root` in `databases.yaml` can be changed by the user
- Each database may override its path individually
- After downloading a pre_bind database, execute bind_command (such as `checkm data setRoot`)

---

## 9. env-manager Inputs and Outputs

### 9.1 Inputs

Read from workdir:
- `paper_meta.yaml` → data_type, canonical_steps
- `01_interpretation/step_details.yaml` → tool, version, and database requirements for each step

### 9.2 Outputs

```
04_env_check/
├── env_requirements.md    # Human-readable report
└── env_status.yaml        # Machine-readable state
```

### 9.3 env_status.yaml Schema

```yaml
paper_id: paper_xxx
checked_at: "2026-05-26 16:00:00"

environments:
  env_metaphlan_4_0:
    status: ready            # ready | created | missing | fallback
    action: none             # none | created_from_recipe | fallback_from_unavailable | pool_default | new_tool_added
    version: "4.0.6"

databases:
  kraken2_standard:
    status: missing          # ready | missing | unavailable
    type: self_install       # runtime_path | pre_bind | self_install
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
  "warnings": [],
  "next_action": "proceed",
  "blocking_issues": []
}
```

### State Field Descriptions

| Field | Required | Description |
|-------|:--------:|-------------|
| `skill` | ✅ | `"env-manager"` |
| `status` | ✅ | `ok` / `error` / `blocked` |
| `data_type` | ✅ | Pass through the value from workflow-extractor |
| `summary.envs_ready` | ✅ | Number of environments available immediately |
| `summary.envs_to_create` | ✅ | Number of environments that must be created |
| `summary.total_download_size_gb` | ✅ | Total size of databases to download |
| `next_action` | ✅ | `proceed` / `human_decision_required` / `retry` |
| `blocking_issues` | ❌ | Problems requiring human resolution, listed when status=blocked |
