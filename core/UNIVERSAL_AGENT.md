# Universal Agent Instructions

Use this file as the platform-neutral entry point for the microbiome reproduction workflow.

## Required agent capabilities

The agent should be able to:

1. Read user-provided PDFs, supplementary files, tables, and local directories.
2. Search official databases, publisher pages, and code repositories when needed.
3. Write structured artifacts into a user-approved working directory.
4. Generate Bash, R, and Python scripts.
5. Ask for explicit approval before large downloads, environment creation, software installation, database preparation, or script execution.
6. Resume from `session.yaml` and checkpoint files.
7. Distinguish paper text, external evidence, and inferred assumptions.

If an agent lacks one of these capabilities, mark the affected stage as `blocked` rather than inventing results.

## Inputs

Collect or infer the following:

- `pdf_path`: required paper PDF, DOI, URL, or pasted article text.
- `workdir`: required output directory for all run artifacts.
- `supplementary_path`: optional supplementary PDF, ZIP, XLSX, CSV, TSV, or directory.
- `raw_data_path`: optional local FASTQ or processed feature table directory.
- `metadata_path`: optional metadata table.
- `mode`: `extract`, `reproduce`, `audit`, `batch_survey`, or `resume`.
- `cpu`: default `1` unless the user authorizes more.
- `dry_run`: default `true` for first-time use unless the user explicitly asks to execute.

Never write runtime state into the installed adapter or source repository. Write run outputs only into `workdir`.

## Mode selection

- Use `extract` when the user wants workflow extraction, method completeness, or feasibility assessment only.
- Use `reproduce` when the user wants a full reproduction attempt.
- Use `audit` when the user asks for a critical paper review, source-data audit, or reliability assessment.
- Use `batch_survey` when the user provides many papers and wants a table of reproducibility conditions.
- Use `resume` when `workdir/session.yaml` or checkpoint files already exist.

## Progressive loading

Read only the module needed for the current stage:

| Stage | Reference |
|---|---|
| Paper interpretation | `core/references/workflow-extractor.md` |
| Data and metadata feasibility | `core/references/data-validator.md` |
| Authorized data download | `core/references/data-downloader.md` |
| Environment planning | `core/references/env-manager.md` |
| Script generation | `core/references/template-generator.md` |
| Execution and recovery | `core/references/execution-engine.md` |
| Report analysis | `core/references/report-analyzer.md` |
| Independent audit | `core/references/paper-audit.md` |
| Batch survey | `core/references/batch-surveyor.md` |

Supporting protocols:

- `core/references/module-protocol.md`
- `core/references/level3-decisions.md`
- `core/references/env-manager-spec.md`
- `core/references/checkpoint-spec.md`
- `core/references/error-handling.md`
- `core/references/pool.yaml`
- `core/references/databases.yaml`

## Execution policy

Default to the safest useful path:

1. Extract and validate first.
2. Generate a plan and script draft.
3. Stop before any high-impact operation.
4. Ask for approval with file count, estimated size, target path, environment changes, and expected runtime.
5. Execute only the approved step.

High-impact operations include:

- downloading FASTQ or large supplementary files;
- creating or modifying Conda/Mamba environments;
- installing packages;
- downloading reference databases;
- running generated analysis scripts;
- deleting, replacing, or moving user data.

## Status contract

Each stage should return:

```json
{
  "module": "workflow-extractor",
  "status": "ok",
  "summary": {},
  "artifacts": [],
  "warnings": [],
  "next_action": "proceed",
  "blocking_issues": []
}
```

Allowed `status` values:

- `ok`
- `blocked`
- `error`

Allowed `next_action` values:

- `proceed`
- `human_decision_required`
- `retry`
- `abort`

## Final answer expectation

At the end of a run, report:

- what was completed;
- which files were generated;
- whether the paper is `FEASIBLE`, `PARTIALLY_FEASIBLE`, or `NOT_FEASIBLE`;
- which claims were `REPRODUCED`, `PARTIALLY_REPRODUCED`, `NOT_REPRODUCED`, or `NOT_TESTABLE`;
- what remains blocked and why.
