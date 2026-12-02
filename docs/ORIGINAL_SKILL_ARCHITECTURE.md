# Original Skill Architecture

This repository intentionally preserves the original `microbiome-reproduction` skill logic.

The original design is not a loose collection of prompts. It is a strict orchestration system:

- one main skill;
- nine functional subskills;
- shared workdir artifact contracts;
- explicit return JSON protocol;
- checkpoint and recovery rules;
- Level 3 human decision injection;
- tool pool and database configuration;
- batch survey mode with concurrent agent execution.

## Canonical source

The canonical source is the root package:

```text
microbiome-reproduction/
├─ SKILL.md
├─ workflow-extractor/SKILL.md
├─ data-validator/SKILL.md
├─ data-downloader/SKILL.md
├─ env-manager/SKILL.md
├─ template-generator/SKILL.md
├─ execution-engine/SKILL.md
├─ report-analyzer/SKILL.md
├─ paper-audit/SKILL.md
├─ batch-surveyor/SKILL.md
├─ specs/
├─ pool.yaml
└─ databases.yaml
```

## Main skill

`SKILL.md` is the orchestrator. It should not be reduced to a generic README. Its jobs are:

1. initialize or resume a run;
2. route reproduction, extraction, audit, batch survey or resume;
3. call subskills in the correct order;
4. interpret subskill return JSON;
5. decide when to loop back;
6. pause for human decisions only when required;
7. preserve checkpoint and history state.

## Subskills

| Subskill | Role | Trigger |
|---|---|---|
| `workflow-extractor` | deep paper reading, OCR, canonical workflow, claims, Level 3 queue | automatic |
| `data-validator` | public data, metadata, labels, sample mapping, feasibility | automatic |
| `data-downloader` | authorized FASTQ and supplementary download | user approval |
| `env-manager` | Conda environments and reference databases | automatic |
| `template-generator` | executable Bash/R/Python scripts | automatic |
| `execution-engine` | sequential execution, checkpoints, retries, recovery | automatic |
| `report-analyzer` | claim-by-claim reproduction verdict | automatic |
| `paper-audit` | independent critical audit | user trigger |
| `batch-surveyor` | high-throughput survey TSV | user trigger |

## Why `core/` also exists

`core/` is a portability layer. It allows other agents to understand the workflow when they cannot load nested skill folders or call subskills directly.

It must not be treated as the only source of truth. If there is a conflict:

1. root `SKILL.md` and root subskill folders preserve the original behavior;
2. `specs/`, `pool.yaml`, and `databases.yaml` preserve execution contracts;
3. `core/` explains how to port the workflow to other agent runtimes.

## Execution force that must be preserved

The following original features are essential:

- `workflow-extractor` indexes paper structure, extracts methods and cross-checks claims against page-level evidence.
- `data-validator` performs multi-level data and metadata feasibility checks.
- `env-manager` follows explicit environment and database rules.
- `template-generator` emits runnable scripts, not just pseudocode.
- `execution-engine` validates outputs, checkpoints each step, and classifies errors.
- `report-analyzer` validates biological claims, not just numerical identity.
- `batch-surveyor` is a specialized high-throughput mode, not a normal reproduction run.

Any future universal adapter should preserve these properties rather than flattening them into a generic checklist.
