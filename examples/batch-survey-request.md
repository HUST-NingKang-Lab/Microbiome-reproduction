# Batch Survey Request Example

```text
Use the universal microbiome reproduction workflow in batch_survey mode.

Input: ./papers/
Workdir: ./runs/batch-survey
Output: ./runs/batch-survey/reproducibility_survey.tsv

For each paper, summarize study type, sequencing type, data availability, metadata availability, code availability, likely reproducibility level, and blocking issues. Do not download FASTQ files, create environments, or execute analysis scripts.
```
