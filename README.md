# microbiome-reproduction

[![Validate repository structure](https://github.com/HUST-NingKang-Lab/Microbiome-reproduction/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/HUST-NingKang-Lab/Microbiome-reproduction/actions/workflows/validate.yml)

A universal agent workflow for auditing, extracting, and reproducing microbiome research papers.

This repository preserves the original high-control skill architecture: one main orchestrator skill plus nine functional subskills. It also includes documentation, schemas, and adapter notes so the workflow can be ported to Codex, Claude, local agent frameworks, or other AI assistants without losing the original execution logic.


## Canonical skill architecture

The canonical runtime source is the root skill package:

```text
microbiome-reproduction/
├─ SKILL.md                    # main orchestrator skill
├─ workflow-extractor/         # paper interpretation and canonical workflow extraction
├─ data-validator/             # raw data, metadata, labels, and sample mapping validation
├─ data-downloader/            # authorized FASTQ and supplement download
├─ env-manager/                # Conda/database planning, creation, and health checks
├─ template-generator/         # Bash/R/Python script generation
├─ execution-engine/           # stepwise execution, checkpointing, retry, and recovery
├─ report-analyzer/            # claim-by-claim reproducibility report
├─ paper-audit/                # independent paper/source-data audit
├─ batch-surveyor/             # high-throughput paper survey mode
├─ specs/                      # subskill protocol, checkpoints, errors, environment rules
├─ pool.yaml                   # tool pool, command hints, environment recipes
└─ databases.yaml              # database templates
```

In other words: `core/` is not a replacement for the original skill. It is a platform-neutral projection for agents that cannot load nested subskills directly. The source of the original execution force remains the root `SKILL.md` plus the subskill folders.

See [docs/ORIGINAL_SKILL_ARCHITECTURE.md](docs/ORIGINAL_SKILL_ARCHITECTURE.md).

## What it does

- Extracts methods, claims, datasets, accessions, code links, parameters, and workflow graphs from microbiome papers.
- Audits whether raw data, metadata, grouping labels, sample mappings, and key covariates are sufficient for reproduction.
- Plans Conda/Mamba environments and reference databases without assuming one fixed machine layout.
- Generates reproducible Bash, R, and Python analysis scripts.
- Executes generated scripts only after explicit user authorization.
- Compares reproduced outputs against the paper's biological claims.
- Supports paper audit and batch survey modes without downloading or executing full datasets.

## Workflow atlas

The complete visual workflow is shown below. Each figure is also available as a standalone SVG in the [diagram gallery](docs/diagrams/README.md).

### 01 · System overview

[![Microbiome reproduction system overview](docs/diagrams/01_system_overview.svg)](docs/diagrams/01_system_overview.svg)

### 02 · Subskill architecture

[![Main skill and subskill architecture](docs/diagrams/02_subskill_architecture.svg)](docs/diagrams/02_subskill_architecture.svg)

### 03 · Controlled reproduction pipeline

[![Controlled microbiome reproduction pipeline](docs/diagrams/03_reproduction_pipeline.svg)](docs/diagrams/03_reproduction_pipeline.svg)

### 04 · Data feasibility decision tree

[![Data and metadata feasibility decision tree](docs/diagrams/04_data_feasibility_decision.svg)](docs/diagrams/04_data_feasibility_decision.svg)

### 05 · Artifact map

[![Reproduction artifact map](docs/diagrams/05_artifact_map.svg)](docs/diagrams/05_artifact_map.svg)

### 06 · Error recovery loop

[![Execution error recovery loop](docs/diagrams/06_error_recovery_loop.svg)](docs/diagrams/06_error_recovery_loop.svg)

### 07 · Batch survey engine

[![Batch survey engine](docs/diagrams/07_batch_survey_engine.svg)](docs/diagrams/07_batch_survey_engine.svg)

## Repository layout

```text
.
├─ SKILL.md
├─ workflow-extractor/
├─ data-validator/
├─ data-downloader/
├─ env-manager/
├─ template-generator/
├─ execution-engine/
├─ report-analyzer/
├─ paper-audit/
├─ batch-surveyor/
├─ specs/
├─ pool.yaml
├─ databases.yaml
├─ core/
│  ├─ UNIVERSAL_AGENT.md
│  ├─ MODULE_INDEX.md
│  └─ references/
├─ adapters/
│  ├─ codex/
│  ├─ generic/
│  └─ platform-template/
├─ docs/
│  ├─ ARCHITECTURE.md
│  ├─ WORKFLOW.md
│  ├─ ADAPTERS.md
│  ├─ SECURITY.md
│  └─ diagrams/
├─ examples/
├─ schemas/
├─ .github/
└─ scripts/
```

## Quick start

For Claude Code, launch a session in this repository and invoke `/microbiome-reproduction`. The project entry in `.claude/skills/microbiome-reproduction/` routes to the canonical root package. For a personal installation, place the complete package in `~/.claude/skills/microbiome-reproduction/`. Other agents that understand the original skill layout can start at:

```text
SKILL.md
```

For agents that cannot call nested subskills directly, provide the paper PDF and point them to the portable projection:

```text
core/UNIVERSAL_AGENT.md
```

Example request:

```text
Use the universal microbiome reproduction workflow in core/UNIVERSAL_AGENT.md to audit and reproduce this paper. Work in ./runs/paper-001. Start with extract mode and do not download data or execute scripts until I approve.
```

For Codex, use either the root skill after Codex-format conversion, or the adapter in:

```text
adapters/codex/microbiome-reproduction
```

For other agents, start from:

```text
adapters/generic/AGENT_INSTRUCTIONS.md
adapters/platform-template/CAPABILITY_MAP.md
```

## Modes

| Mode | Purpose | Downloads or executes data? |
|---|---|---|
| `extract` | Parse paper workflow, claims, accessions, methods, and missing details | No |
| `reproduce` | Full reproduction plan, data validation, script generation, optional execution | Only after approval |
| `audit` | Independent paper and source-data reliability audit | No by default |
| `batch_survey` | Batch TSV summary across many papers | No |
| `resume` | Continue from `session.yaml` and checkpoints | Depends on saved stage |

## Expected outputs

Typical run artifacts include:

- `session.yaml`
- `paper_meta.yaml`
- `01_interpretation/claims.md`
- `01_interpretation/workflow_graph.md`
- `01_interpretation/step_details.yaml`
- `human_decisions.yaml`
- `05_commands/`
- `06_output/.checkpoint.json`
- `07_report/reproduction_report.md`

See [examples/expected-artifacts.md](examples/expected-artifacts.md) for a complete output map.

## Safety model

The workflow is intentionally conservative:

- Do not download large datasets without explicit approval.
- Do not create Conda environments, install software, or download reference databases without explicit approval.
- Do not execute generated scripts without explicit approval.
- Do not delete raw data or overwrite unknown directories.
- Clearly separate paper evidence, external evidence, and agent inference.

See [docs/SECURITY.md](docs/SECURITY.md).

## Maintainer metadata

- Repository name: `microbiome-reproduction`
- GitHub organization: `HUST-NingKang-Lab`
- Affiliation: `HUST-NingKang-Lab`

## License

Distributed under the MIT License. See [LICENSE](LICENSE).
