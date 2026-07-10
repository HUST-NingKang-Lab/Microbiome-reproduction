# Module Index

This directory contains the platform-neutral workflow modules.

| Module | Use when | Main output |
|---|---|---|
| `workflow-extractor.md` | Parse paper, methods, claims, accessions, and workflow | `paper_meta.yaml`, `claims.md`, `workflow_graph.md` |
| `data-validator.md` | Assess raw data, metadata, labels, and sample mapping | feasibility decision and evidence table |
| `data-downloader.md` | Download authorized datasets | verified raw data directory and logs |
| `env-manager.md` | Plan and verify software environments | environment plan and health checks |
| `template-generator.md` | Generate Bash/R/Python scripts | `05_commands/` |
| `execution-engine.md` | Execute steps with checkpoints | `06_output/.checkpoint.json` |
| `report-analyzer.md` | Compare outputs against claims | `07_report/reproduction_report.md` |
| `paper-audit.md` | Critically audit methods, figures, and source data | independent audit report |
| `batch-surveyor.md` | Survey multiple papers without full reproduction | TSV summary and checkpoints |
| `module-protocol.md` | Define inter-module state and artifact contracts | common status JSON |
| `level3-decisions.md` | Resolve ambiguous method details | `human_decisions.yaml` |
| `env-manager-spec.md` | Specify environment validation rules | detailed environment checks |
| `checkpoint-spec.md` | Define resumable execution state | checkpoint schema |
| `error-handling.md` | Classify failures and recovery routes | retry/abort guidance |
| `pool.yaml` | Tool and environment pool | canonical tool mapping |
| `databases.yaml` | Database templates | database path and version plan |
