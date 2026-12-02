---
name: microbiome-reproduction
description: Reproduce, inspect, audit, or batch-survey microbiome research papers from PDF and optional supplementary files, raw FASTQ data, and sample metadata. Use when the user needs to extract a 16S, shotgun metagenomics, metabolomics, or multi-omics workflow; assess data and metadata availability; prepare Conda environments and reference databases; generate and run reproducible analysis scripts; compare outputs with published biological claims; resume an interrupted reproduction; or critically audit microbiome methods, figures, and source data.
---

# Microbiome paper reproduction

Use the supplied arguments and conversation to select a mode. Resolve module paths from the **package root** containing this file, never from the run directory. Each row names an existing subskill and its instruction file. When a subskill is registered in Claude Code, invoke its registered name through Skill with the documented arguments. Otherwise read that module's file and perform the same action with the same artifacts and return contract. Delegate an isolated paper using Claude's Agent tool in batch mode. Load only the active mode and module.

| Request | Read first | Stop condition |
|---|---|---|
| Single-paper reproduction (default) | [Session setup](specs/SESSION.md), then [handoffs](specs/HANDOFFS.md) | Report or explicit dry-run pause |
| Extract methods only | Session setup, [workflow-extractor](workflow-extractor/SKILL.md), then validate paper metadata as described in handoffs | Interpretation artifacts and unresolved decisions |
| Audit | Session setup, reuse validated extraction or run workflow-extractor, then [paper-audit](paper-audit/SKILL.md) | Independent audit report |
| Batch survey | [batch-surveyor](batch-surveyor/SKILL.md) | TSV, checkpoint and summary |
| Resume or an existing workdir | Session setup, handoffs and [checkpoint recovery](specs/CHECKPOINT_SPEC.md) | Continue the saved mode from the first incomplete or invalid stage |

## Single-paper progression

1. [workflow-extractor](workflow-extractor/SKILL.md) extracts the paper's workflow, evidence and claims. Validate paper metadata and handle unmapped tools before proceeding. Resolve the Level 3 queue once using [decision rules](specs/LEVEL3_DECISIONS.md).
2. Always run [data-validator](data-validator/SKILL.md). When FASTQ and metadata are supplied, verify their integrity, group labels and sample mapping locally. Search for missing inputs only. Offer [data-downloader](data-downloader/SKILL.md) if data are available and the user approves. For partial feasibility, ask whether to continue with limitations. For infeasible data, proceed directly to reporting.
3. [env-manager](env-manager/SKILL.md) checks required environments, tool versions and databases. Obtain explicit approval before installation, environment changes or large downloads.
4. [template-generator](template-generator/SKILL.md) generates scripts. In dry-run mode show them and pause. Run [execution-engine](execution-engine/SKILL.md) only with execution authorization, recording outputs and checkpoints.
5. [report-analyzer](report-analyzer/SKILL.md) compares every core claim with the available results and documents uncertainty. When separately requested, audit can run independently after extraction.

At each handoff use the action, return fields, retry and validation rules in [handoffs](specs/HANDOFFS.md) and the [subskill protocol](specs/SUB_SKILL_PROTOCOL.md). Preserve workdir artifacts, decisions, loopbacks, global history and session recovery. Use paper evidence, distinguish inference, and treat version-dependent numerical differences separately from biological contradictions.

## Invoke

Run `/microbiome-reproduction` in Claude Code. Pass `action=extract|audit|reproduce|batch_survey|resume` when needed. For batch supply `pdf_dir` and `workdir`; for a new single-paper run supply `pdf_path` and `workdir`. For legacy resume use `--workdir PATH`. See [setup, history and deployment](specs/SESSION.md).
