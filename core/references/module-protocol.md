# Module protocol

Read the active module in the current session, write its artifacts, then update session.yaml. Modules exchange state only through the work directory. Installed files are read-only.

## Work directory

```text
workdir/
├── session.yaml
├── paper_meta.yaml
├── human_decisions.yaml
├── 01_interpretation/
│   ├── claims.md
│   ├── workflow_graph.md
│   ├── step_details.yaml
│   ├── level3_queue.md
│   ├── methods_completeness.md
│   └── writing_clarity.tsv
├── 02_data_check/
│   ├── data_feasibility_report.md
│   ├── data_status.yaml
│   ├── sample_mapping.tsv
│   ├── extracted_labels.tsv
│   ├── metadata_raw/
│   └── download_log.yaml
├── 03_audit_report/
│   ├── audit_report.md
│   └── audit_status.yaml
├── 04_env_check/
│   ├── env_requirements.md
│   └── env_status.yaml
├── 05_commands/
│   ├── _boilerplate.sh
│   └── generated scripts
├── 06_output/
│   ├── .checkpoint.json
│   ├── logs/
│   └── tool outputs
├── 07_report/
│   └── reproduction_report.md
└── .tmp/
```

Create stage directories when needed. Use absolute paths for user inputs in machine-readable state and workdir-relative artifact names.

## Order and recovery

```text
workflow-extractor
  -> data-validator
  -> data-downloader (only after explicit approval)
  -> env-manager
  -> template-generator
  -> execution-engine
  -> report-analyzer
```

Paper audit follows extraction and may proceed independently of pending reproduction stages. Batch survey uses automatic extraction without invoking the full chain. Return to extraction for incorrect steps, validation for missing metadata or mappings, environment preparation for database problems, script generation for parameter errors, and checkpoint rescan for damaged outputs.

## Module result

```json
{
  "module": "workflow-extractor",
  "status": "ok",
  "data_type": "SMG",
  "summary": {},
  "artifacts": ["01_interpretation/step_details.yaml"],
  "warnings": [
    {"level": "WARNING", "message": "Database version was not reported"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

Record this result in session state. Status is ok, blocked or error. Next action is proceed, human_decision_required, retry or abort. Warnings use INFO, WARNING or ERROR. Include blocking issues only when progress needs a specific input or permission. Verify the listed artifacts exist.

## Minimum paper metadata

```yaml
paper_id: "stable identifier"
paper_title: "title"
doi: null
pmid: null
data_type: "16S"
host: "human"
sample_count: null
sequencing_platform: null
paired_end: null
bioproject_accession: null
canonical_steps:
  - step_id: "S01"
    canonical_name: "quality_control"
    source: "paper"
    reason: "Paper-specific evidence"
    phase: "preprocessing"
```

Allowed data types: 16S, SMG, multi_omics, metabolomics, other. Host: human, mouse, rat, plant, soil, marine, other. Evidence source: paper, code, supplement, inferred, user. Record each step's tools, versions, parameters, databases, inputs, outputs, confidence and upstream dependencies in step_details.yaml.

## File and decision rules

Use UTF-8 for Markdown, YAML, JSON and TSV. Use valid double-quoted JSON, fixed TSV headers and clean embedded tabs/newlines. Atomically replace state files and read back critical fields to detect truncation. Treat the original PDF, FASTQ and metadata as read-only.

On ok/proceed, mark the module complete. On blocked/human_decision_required, show the evidence and resume the same module after the user responds. Retry according to the error specification, stopping after two consecutive failures on the same loopback. On abort retain all artifacts and logs. NOT_FEASIBLE is a scientific outcome: skip environment creation, generation and execution, then issue a not-testable report via report-analyzer.
