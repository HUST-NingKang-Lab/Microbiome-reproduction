# Workflow

## 1. Initialize

Create or resume a `workdir` containing:

- `session.yaml`
- run metadata;
- user-provided paths;
- current stage;
- completed stages;
- warnings and blockers.

If the directory already contains unrelated files, ask before writing.

## 2. Extract paper workflow

Read `core/references/workflow-extractor.md`.

Extract:

- study design;
- sample groups;
- sequencing type;
- raw data accessions;
- code or script links;
- canonical bioinformatics steps;
- statistical analysis steps;
- biological claims;
- missing method details.

## 3. Resolve ambiguous decisions

Read `core/references/level3-decisions.md`.

When a choice affects the result, present options and a recommended default. Record decisions in `human_decisions.yaml`.

## 4. Validate data and metadata

Read `core/references/data-validator.md`.

Classify feasibility:

- `FEASIBLE`
- `PARTIALLY_FEASIBLE`
- `NOT_FEASIBLE`

A paper is not feasible merely because raw files exist. The workflow must be able to reconstruct the analyzed sample subset, group labels, sample-to-run mapping, and key covariates.

## 5. Download data only after approval

Read `core/references/data-downloader.md` only after the user authorizes downloading.

Before downloading, report:

- source;
- expected file count;
- estimated size;
- target directory;
- disk space check;
- resume strategy.

## 6. Plan environment

Read:

- `core/references/env-manager.md`
- `core/references/env-manager-spec.md`
- `core/references/pool.yaml`
- `core/references/databases.yaml`

Perform read-only checks first. Ask before creating or changing environments.

## 7. Generate scripts

Read `core/references/template-generator.md`.

Generate scripts under `05_commands/`. Scripts should be repeatable, parameterized, and explicit about tool versions, input paths, output paths, and substitutions.

## 8. Execute with checkpoints

Read:

- `core/references/execution-engine.md`
- `core/references/checkpoint-spec.md`
- `core/references/error-handling.md`

Run one approved stage at a time. Validate expected outputs after each stage.

## 9. Analyze and report

Read `core/references/report-analyzer.md`.

Classify each claim:

- `REPRODUCED`
- `PARTIALLY_REPRODUCED`
- `NOT_REPRODUCED`
- `NOT_TESTABLE`

Write `07_report/reproduction_report.md`.

## 10. Optional audit and batch survey

Use `paper-audit.md` for independent review and `batch-surveyor.md` for multi-paper summaries.
