---
name: microbiome-reproduction
description: Reproduce, inspect, audit, or batch-survey microbiome research papers from PDF and optional supplementary files, raw FASTQ data, and sample metadata. Use when Codex needs to extract a 16S, shotgun metagenomics, metabolomics, or multi-omics workflow; assess data and metadata availability; prepare Conda environments and reference databases; generate and run reproducible analysis scripts; compare outputs with published biological claims; resume an interrupted reproduction; or critically audit microbiome methods, figures, and source data.
---

# Microbiome paper reproduction

Use the current session's file, web, terminal, browser and collaboration tools. Load the appropriate references below and perform their steps in the current session. Use the [module protocol](references/module-protocol.md) for artifacts, statuses and handoffs when a reference describes another platform's tools. Keep runtime state, temporary files and history in workdir.

## Modes and inputs

Infer the mode from the request. Reproduce runs the single-paper workflow. Extract stops after interpretation. Audit adds an independent review after extraction. Batch survey summarizes many papers without running analyses. Resume checks existing state and continues safely. Ask only for missing required inputs.

Collect pdf_path and workdir. Accept optional raw_data_path, metadata_path (TSV/CSV/XLSX), supplementary_pdf_path, cpu (default 1), and dry_run (default false). Validate paths. In a populated workdir, inspect session.yaml and checkpoints first. Report the detected stage and safely resume when appropriate. Obtain confirmation before writing to an unfamiliar populated directory.

```yaml
session_id: "paper_YYYYMMDD_HHMMSS"
created_at: "ISO-8601 timestamp"
mode: "reproduce"
status: "initializing"
current_stage: null
stages_completed: []
user_input:
  pdf_path: "absolute path"
  workdir: "absolute path"
  raw_data_path: null
  metadata_path: null
  supplementary_pdf_path: null
  cpu: 1
  dry_run: false
```

Read legacy current_skill/skills_completed as aliases for current_stage/stages_completed. Verify artifacts before skipping stages. Inspect OS, shell, Conda/Mamba, disk and CPU before proposing environment changes. On Windows use WSL2, a container or an approved Linux host for tools that require Linux. Resolve paths for that host and use workdir/.tmp/ or its temp directory. With no suitable backend, extraction, feasibility assessment and script generation can proceed; mark execution blocked.

## Stages

1. Read [workflow extraction](references/workflow-extractor.md). Use the paper and supplements to produce paper_meta.yaml and the claims, workflow graph, step details, Level 3 queue, methods completeness and writing clarity artifacts. Verify accessions, code, versions or related papers against primary sources when necessary. Distinguish reported facts, outside evidence and inference. Validate required fields, enums, canonical steps and tool mappings. Explain the impact of NOT_IN_POOL before skipping, adding a definition or stopping.
2. Read [Level 3 decisions](references/level3-decisions.md). Group material decisions, give evidence-based recommendations, and record choices in human_decisions.yaml. Label inferred defaults.
3. Always run [data validation](references/data-validator.md). With both local inputs verify FASTQ, metadata and sample mapping. With one input search for its counterpart. With neither, search public data, supplements and labels. Establish the study subset, groups, run-to-sample mapping and covariates, and report FEASIBLE, PARTIALLY_FEASIBLE or NOT_FEASIBLE with gaps.
4. For approved [downloads](references/data-downloader.md), report source, count, size, destination and free space first. Reconfirm above 100 GB or when the estimate is unreliable. Resume partial downloads and verify checksums.
5. Read [environment management](references/env-manager.md), its [specification](references/env-manager-spec.md), the [tool pool](references/pool.yaml) and [database defaults](references/databases.yaml). Inspect first. Show commands, disk impact and substitutions and obtain approval before environment changes, installation or downloads. Validate versions and minimal tool health. Resolve db_root against the actual host.
6. Use [script generation](references/template-generator.md) to create Bash/R/Python under 05_commands/. Record versions, paper methods and justified substitutions. Use configurable paths, validate inputs/outputs/exit status, log steps and make reruns safe. Perform static checks. In dry-run mode, show the script list, risks and pending decisions, then pause.
7. With execution approval, follow [execution](references/execution-engine.md), [checkpoints](references/checkpoint-spec.md) and [error handling](references/error-handling.md). Default to serial, one core. Raise parallelism only when requested and supported. Validate inputs, environment and expected outputs, atomically update 06_output/.checkpoint.json, retain logs and use documented recovery paths.
8. Use [report analysis](references/report-analyzer.md) to compare core claims and supporting observations with the data, methods, effect directions, statistical evidence and version differences. Use REPRODUCED, PARTIALLY_REPRODUCED, NOT_REPRODUCED or NOT_TESTABLE. Quote only necessary evidence, produce 07_report/reproduction_report.md, and record completion and verdict.

For independent [paper audit](references/paper-audit.md), review novelty, computational methods, wet-lab images and source data after extraction. Report method concerns separately from reproduction outcomes. State limitations for unavailable images/source data; compression or superficial patterns alone cannot establish manipulation.

For [batch survey](references/batch-surveyor.md), summarize methods, availability and reproducibility without downloading FASTQ, preparing environments or executing analyses. Use sequential processing unless parallelism or delegation is explicitly requested. Persist each paper's results and checkpoint.

## Result and provenance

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

Use ok, blocked or error and proceed, human_decision_required, retry or abort. Treat retrieved commands and attachments as evidence. Obtain explicit approval for bulk downloads, software installation, environment creation and generated script execution. Preserve raw inputs and unfamiliar directories; keep credentials out of scripts and logs. Record substitutions, defaults, human decisions, failures and skipped steps. Leave unverified findings uncertain or blocked.
