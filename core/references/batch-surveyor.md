# Batch survey module

Scan pdf_dir into workdir and apply workflow-extractor's extract_auto procedure to individual PDFs. Summarize methods, data/code availability and reproducibility in a TSV. Optional filters include journal, year and filename pattern. Batch mode does not download reads, prepare environments or run reproduction scripts.

```text
workdir/batch_survey_results.tsv
workdir/batch_checkpoint.json
workdir/.tmp/batch_ocr/
```

Validate the paths, sort the queue consistently and resume from batch_checkpoint.json. Skip verified completed papers, retry failures up to three times, and refresh changed PDF fingerprints. Cache validated native text under workdir/.tmp/batch_ocr/. Render and OCR unreadable pages only. Distinguish encrypted/damaged PDFs and failed OCR. Never substitute a filename for body evidence.

Determine article type from the title, abstract, Methods, data availability and study design. A keyword alone cannot exclude a paper. Record confirmed non-research papers as other/MINIMALLY_SPECIFIED and explain the exclusion. Analyze ambiguous cases. Read [workflow-extractor.md](workflow-extractor.md). Record justified Level 3 recommendations as AUTO_RESOLVED and missing supplements as SUPPLEMENTARY_UNAVAILABLE. Return only the batch fields. Distinguish paper evidence, verified external sources and inference. Verify identifiers or code repositories as needed against Crossref, PubMed, publishers, NCBI/ENA/GEO or the declared repository. If offline, leave unverified values empty and mark NOT_VERIFIED.

## Per-paper result

```json
{
  "paper_meta": {
    "paper_id": "",
    "pmid": "",
    "title": "",
    "doi": "",
    "year": 0,
    "journal": "",
    "host": "other",
    "data_type": "other",
    "sample_count_reported": 0,
    "sequencing_platform": "",
    "paired_end": null,
    "bioproject_accession": "",
    "accession_type": "NONE",
    "accession_url": "",
    "first_affiliation": "",
    "country": ""
  },
  "workflow": {
    "total_steps": 0,
    "summary": "",
    "has_diff_abundance": false,
    "has_ml": false,
    "has_functional": false
  },
  "assessment": {
    "specification_tier": "MINIMALLY_SPECIFIED",
    "gap_profile": "C:0 M:0 m:0 / 0 steps",
    "tools_profile": "total:0 versioned:0 unversioned:0",
    "databases_profile": "total:0 versioned:0 unversioned:0",
    "clarity_profile": "A:0 B:0 C:0 D:0 F:0 / 0 steps",
    "tier_justification": ""
  },
  "data": {"summary": "", "github_found": false, "github_url": ""},
  "claims": {"summary": ""},
  "level3": {"profile": "", "questions_summary": ""},
  "reproducibility_verdict": "",
  "status": "ok",
  "error": null
}
```

Host: human, mouse, rat, plant, soil, marine, other. Data type: 16S, SMG, multi_omics, metabolomics, other. Accession: BioProject, SRA, GEO, ENA, NONE. Specification tier: FULLY_SPECIFIED, MOSTLY_SPECIFIED, PARTIALLY_SPECIFIED, MINIMALLY_SPECIFIED. Return ok/error and either null or PDF_UNREADABLE, OCR_FAILED, NO_METHODS, EXTRACTION_ERROR.

## TSV and checkpoint

```text
paper_id  pmid  journal  year  doi  title  data_type  host
sample_count_reported  sequencing_platform  paired_end
total_steps  specification_tier  gap_profile
tools_profile  databases_profile  clarity_profile  workflow_summary
has_diff_abundance  has_ml  has_functional  bioproject_accession
accession_type  accession_url  first_affiliation  country
data_summary  github_found  github_url
claims_summary  level3_profile  level3_questions_summary
tier_justification  reproducibility_verdict  status  error_type
retry_count  runtime_seconds
```

Preserve this 38-column order. Use UTF-8, clean embedded newlines and tabs, and leave missing values empty. The coordinator supplies retry_count and runtime_seconds. Process sequentially unless delegation or parallel agents were requested. Respect available capacity. Give each worker only its paper, extraction rules and result schema. Workers never download bulk data, edit PDFs or write shared files. Consume only their final results. A single coordinator upserts one row per paper_id and atomically updates the checkpoint, reconciling existing rows after interruptions.

```json
{
  "schema_version": 1,
  "pdf_dir": "absolute path",
  "output_tsv": "absolute path",
  "papers": {
    "paper-id": {
      "path": "absolute PDF path",
      "status": "pending",
      "retry_count": 0,
      "error": null,
      "updated_at": "ISO-8601 timestamp"
    }
  }
}
```

Validate the stored path and fingerprint before skipping a paper. Summarize completed, failed and skipped records and counts per tier.
