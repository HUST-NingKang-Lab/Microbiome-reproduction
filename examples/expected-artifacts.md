# Expected Artifacts

A full reproduction run may create:

```text
workdir/
├─ session.yaml
├─ paper_meta.yaml
├─ human_decisions.yaml
├─ 01_interpretation/
│  ├─ claims.md
│  ├─ workflow_graph.md
│  ├─ step_details.yaml
│  ├─ level3_queue.md
│  ├─ methods_completeness.md
│  └─ writing_clarity.tsv
├─ 02_data_validation/
│  ├─ feasibility_report.md
│  └─ sample_mapping_audit.tsv
├─ 03_environment/
│  ├─ environment_plan.md
│  └─ version_checks.txt
├─ 05_commands/
│  ├─ 01_qc.sh
│  ├─ 02_feature_table.sh
│  ├─ 03_statistics.R
│  └─ README.md
├─ 06_output/
│  ├─ .checkpoint.json
│  └─ logs/
└─ 07_report/
   └─ reproduction_report.md
```

`extract`, `audit`, and `batch_survey` modes produce smaller subsets.
