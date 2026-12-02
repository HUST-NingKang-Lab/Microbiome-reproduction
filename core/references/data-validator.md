# data-validator

## Contents

- Responsibilities
- Input
- Outputs
- 1. Trigger Conditions and Search Modes (Main-Skill Logic)
- 2. action=validate: Five Progressive Validation Levels
- 3. Feasibility Decision
- 4. Complete Search Chain
- 5. Output Files
- 7. Return Protocol

## Responsibilities

Determine whether the data meet the requirements for reproduction before committing compute resources. This goes beyond asking whether the data exist: **actually download the metadata files, parse their contents, and verify that group labels can be extracted**.

The central lesson comes from Lubomski 2022: FASTQ files were available in SRA (✅), and the Run Table had columns (✅), but closer parsing showed that no field distinguished PD from HC (❌). In addition, the authors uploaded data for all 184 participants while the paper used only 74 pairs (❌ the subset was not identifiable).

Two actions are available:
- `validate`: search for FASTQ files + download metadata + extract groups + determine feasibility (**the default action** when neither is provided)
- `validate_metadata`: search only for metadata + group labels (triggered when the user provides FASTQ files but no metadata)

FASTQ downloading is handled independently by `data-downloader`.

---

## Input

- `workdir` — read `paper_meta.yaml`, `01_interpretation/step_details.yaml`, and `01_interpretation/claims.md`

## Outputs

```
02_data_check/
├── data_feasibility_report.md   # Human-readable report
├── data_status.yaml             # Machine-readable status
├── sample_mapping.tsv           # Sample ID mapping table (SRR ↔ sample_name)
├── metadata_raw/                # Downloaded metadata files (CSV/XLSX/XML; no FASTQ)
│   ├── SraRunTable.csv
│   ├── biosample_batch.xml
│   └── supplementary_*.xlsx
└── extracted_labels.tsv         # Created when groups can be extracted
```

---

## 1. Trigger Conditions and Search Modes (Main-Skill Logic)

```
Choose the action during initialization according to the user's inputs:

  1. raw_data_path ✓ + metadata_path ✓
     → action=validate
     → Examine only the existing metadata (Level 3); do not search for FASTQ files or external metadata
     → Extract group labels + the sample list from the user-provided metadata
     → Group extraction succeeds + samples can be mapped → FEASIBLE
     → Group extraction fails → at least PARTIALLY_FEASIBLE (differential abundance, ML, and network analysis cannot be performed)
     → Skip data-downloader

  2. raw_data_path ✓ + metadata_path ✗
     → action=validate_metadata
     → Search only for metadata + group labels; do not search for FASTQ files
     → Determine whether the SRA route can be used:
         ├── First inspect bioproject_accession in paper_meta.yaml
         ├── bioproject_accession exists and is not NOT_FOUND → use it directly; SRA Run Table + BioSample are available
         ├── bioproject_accession = NOT_FOUND → check whether FASTQ filenames contain SRR accessions
         │     ├── SRR present → reverse-lookup the BioProject → the SRA route is available
         │     └── No SRR → skip SRA/BioSample and begin with journal supplementary materials
     → Metadata serves two purposes:
         ① Group labels — required for differential abundance, ML, and network analysis
         ② Sample-name mapping (sample_name ↔ FASTQ filename) — source of sample IDs for downstream steps
     → Found + mappable → FEASIBLE
     → Found but not mappable → NOT_FEASIBLE (metadata that cannot be attached to samples is unusable)
     → Not found → NOT_FEASIBLE

  3. raw_data_path ✗ + metadata_path ✓
     → action=validate
     → Search for FASTQ files (Level 1) and validate the existing metadata (Level 3)
     → FASTQ found + metadata mappable → FEASIBLE
     → FASTQ not found → NOT_FEASIBLE

  4. raw_data_path ✗ + metadata_path ✗
     → action=validate
     → Stage A: Read bioproject_accession from paper_meta.yaml
              NOT_FOUND → fall back to web search → still not found → NOT_FEASIBLE
     → Stage B: Search concurrently for FASTQ files (Level 1) + metadata (Levels 2-3)
     → Both found and mappable → FEASIBLE
     → Either missing → NOT_FEASIBLE

Feedback after completion:

  FEASIBLE:
    → If FASTQ files were not provided → tell the user where the data are available and ask, "Download automatically?"
    → If metadata were not provided → tell the user that metadata were found and show the group information
  PARTIALLY_FEASIBLE → list feasible and blocked steps, then ask, "Continue or generate a report?"
  NOT_FEASIBLE → skip env-manager / template-generator / execution-engine
                → proceed directly to report-analyzer
```

---

## 2. action=validate: Five Progressive Validation Levels

```
Level 1: Do the sequencing data exist?                 → No → NOT_FEASIBLE; stop
Level 2: Where are the metadata files?                 → List every candidate
Level 3: Download metadata and extract group labels    → The critical step!
Level 4: Does data volume match the paper?             → Did the authors over-upload? Is the subset identifiable?
Level 5: Can samples be mapped to FASTQ files?         → Are run_accession values consistent?
```

---

### Level 1: Sequencing Data Availability

**Goal**: FASTQ files are publicly accessible.

**Steps**:
```
1. Read bioproject_accession from paper_meta.yaml
2. If NOT_FOUND → web search "<paper title> SRA PRJNA raw data accession"
3. If web search also fails → NOT_FEASIBLE; stop
4. Verify that the accession is accessible:
   - E-utilities esearch: db=sra&term=<accession>
   - Or check the SRA Run Selector URL
5. Record the number of runs, sequencing platform, single-end/paired-end layout, and read length
```

**Decision**:
- FASTQ accessible + platform/read length match the paper → continue to Level 2
- FASTQ inaccessible (application required or not public) → **NOT_FEASIBLE**

---

### Level 2: Metadata File Discovery

**Goal**: Find every candidate metadata file that may contain grouping information.

#### 2.1 Entry Branch: Can the SRA Route Be Used?

```
Check whether the SRA route is available:
  ├── BioProject accession known (from paper_meta.yaml or Level 1)
  │     → Start the search list at priority 1 (the complete list)
  │
  ├── SRR accession known (extracted from a user FASTQ filename, but no BioProject)
  │     → Reverse-query the BioProject: esearch db=sra&term=<SRR>
  │     → Success → start at priority 1
  │     → Failure → start at priority 3
  │
  └── No SRA accession (user FASTQ filenames contain no SRR accession)
        → SRA Run Table / BioSample / ENA cannot be used
        → Start the search list at priority 3 (journal supplementary materials)
```

#### 2.2 Search List (in Priority Order)

| Priority | Source | Retrieval method | Accession required? |
|--------|------|---------|:---:|
| 1 | SRA Run Table | SRA Run Selector → "Download Metadata" → CSV (<2 MB) | Yes |
| 2 | NCBI BioSample | Sample 20-30 records and inspect Attributes with efetch XML | Yes |
| 3 | Journal supplementary materials | Attempt a direct URL download of DataSheet.xlsx / .csv | No |
| 4 | ENA metadata | ENA Browser API | Yes |
| 5 | figshare / Zenodo / Dryad | web search "<paper title> supplementary data" | No |
| 6 | GitHub | web search "<BioProject or paper title> metadata" | No |
| 7 | General-purpose search engine | web search "<paper title> clinical metadata sample table" | No |

**Record for every candidate**: URL, format (CSV/TSV/XLSX/PDF/XML), size, and whether it is machine-readable. Mark tables in PDF format as low reliability because they require OCR.

---

### Level 3: Download Metadata + Extract Group Labels (Core)

**This is the heart of data-validator. The metadata must actually be downloaded and parsed, and group information must be extracted.**

#### 3.1 Download

For every machine-readable file found in Level 2:
- **SRA Run Table** → `curl -o 02_data_check/metadata_raw/SraRunTable.csv` (< 2 MB)
- **BioSample XML** → `curl "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/efetch.fcgi?db=biosample&id=..."` (sample 20-30 records)
- **Supplementary XLSX** → `curl -o 02_data_check/metadata_raw/supplementary.xlsx`
- **figshare CSV** → `curl -o 02_data_check/metadata_raw/figshare.csv`

#### 3.2 Parse Every File and Locate Group Information

For every downloaded file, answer the following questions:

```
□ Can the file be parsed successfully? (CSV reader / Excel reader / XML parser)
□ What columns are present?                         ← List every column name
□ Is there a grouping-related column?               ← Search column-name keywords case-insensitively
    Required keywords:
      "diagnosis", "disease", "group", "condition", "case", "control",
      "health", "status", "phenotype", "cohort", "category", "class",
      "outcome", "treatment", "arm", "donor_status", "disease_state",
      "host_disease", "host_health_state", "host_phenotype",
      "subject_status", "clinical_group", "patient_type"
□ If BioSample <Title> contains clues → record them (for example, "DBS" or "Duodopa")
□ If Library Name / Sample Name contains codes → attempt to decode them
□ If Sample Title / Description contains clues → extract them
□ If a grouping column exists → list its unique values and the sample count for each group
□ If no grouping column exists → could another column serve as a proxy? (requires human confirmation)
```

#### 3.3 Group-Extraction Strategies (Attempt Automatically)

```
Strategy A — Standard BioSample attributes:
  host_disease / host_health_state — from the MIMARKS package
  If present and unambiguous (for example, "Parkinson's disease", "healthy", or "control") → accept

Strategy B — BioSample Title field:
  As in Lubomski 2022: Title="DBS" → DAT; Title="Longitudinal" → unknown
  Partial identification is better than complete uncertainty

Strategy C — Custom-attribute pattern matching:
  Inspect every attribute_name in BioSample <Attributes>
  Look for keywords such as disease/health/condition/status

Strategy D — Supplementary-material tables:
  Read the downloaded XLSX/CSV
  Find sample-level grouping columns
  Attempt to join with the Run Table through Sample Name / Run accession

Strategy E — web search:
  Search for "<BioProject accession> host disease metadata"
  Search for "<paper title> supplementary table 1 patient characteristics"

Strategy F — The paper's Methods section:
  Inspect Methods > Subject recruitment for descriptions of sample naming
  Clues may sometimes be obtained from statements such as "PD patients were labeled as..."
```

#### 3.4 Extraction Outcomes

| Outcome | Decision |
|------|------|
| Groups extracted for all samples | ✅ Generate `extracted_labels.tsv` with fields: sample_id + run_accession + group + covariates... |
| Partial extraction (for example, only the DAT group is known) | ⚠️ Record the counts of extracted and unextracted samples |
| Complete failure to extract groups | ❌ Set `group_labels_missing` and record every strategy attempted |

---

### Level 4: Agreement Between Data Volume and the Paper

**Common trap: the authors uploaded the full cohort, but the paper used only a subset.**

```
Check 1 — Compare sample counts:
  SRA sample count: ____
  Sample count reported by the paper: ____
  Difference: ____%
  
  Difference ≤ 20% → OK
  Difference 20-50% → WARNING
  Difference > 50% → SEVERE

Check 2 — Identify the subset (when SRA contains additional data):
  □ Does the metadata contain a field that can select the subset used in the paper?
     - Does the time column contain the time point described in the paper?
     - Does Library Name contain a cohort identifier?
     - Does Sample Name contain inclusion/exclusion markers?
  □ If no filtering field can be found → set "AUTHOR_OVER_UPLOAD"
     → Even with group labels, it is impossible to determine which samples belong to the paper
     → The decision must be at least PARTIALLY_FEASIBLE

Check 3 — Compare technical parameters:
  Sequencing platform: paper ____ vs SRA ____
  Read length:         paper ____ vs SRA ____
  Region (16S):        paper V3-V4 vs actual ____
  Single/paired-end:   paper PE vs actual ____
```

---

### Level 5: Sample Mappability + sample_mapping.tsv Generation

```
Core question: can sample names in the metadata be matched one-to-one with FASTQ filenames?

sample_mapping.tsv must be written in this format:

  run_accession    sample_name      group
  SRR18063824      PD_patient_01    PD
  SRR18063825      PD_patient_02    PD
  SRR18063826      HC_control_01    HC

Mapping priority:
  1. An SRR accession appears in both the FASTQ filename and the metadata → use the SRR accession directly
  2. Metadata contains a run_accession column → use run_accession as the bridge
  3. Metadata sample_id matches the FASTQ filename prefix → use sample_id directly
  4. SraRunTable is needed as a bridge (Run → Sample Name mapping) → write the mapping table

Mapping validation:
  □ Does every sample in the metadata have a corresponding FASTQ file?
  □ Does every FASTQ file have a corresponding sample in the metadata?
  □ Mapping rate: ____% (should be > 90%)
  □ Unmapped samples: [list]

If the mapping rate is < 90% → record the cause of mapping failure and assign PARTIALLY_FEASIBLE

sample_mapping.tsv is the entry file for the downstream pipeline; template-generator uses it to generate samples.txt.
```

---

## 3. Feasibility Decision

```
FEASIBLE:
  ✅ FASTQ files are accessible (or were provided by the user)
  ✅ Group labels have been extracted and validated
  ✅ Data volume matches the paper, or the subset can be selected through metadata
  ✅ Samples are mappable (sample_mapping.tsv generated successfully)
  ✅ sample_mapping.tsv has been written to 02_data_check/

PARTIALLY_FEASIBLE:
  ✅ FASTQ files are accessible
  ❌ Group labels cannot be extracted
  Or ⚠️ the authors over-uploaded + the subset cannot be identified
  Or ⚠️ some samples cannot be mapped (mapping rate < 90%)
  → Feasible: QC, taxonomic annotation, alpha/beta diversity, functional prediction
  → Blocked: differential abundance, ML, and network analysis (group labels required)
  → If the user provides local metadata → upgrade to FEASIBLE

NOT_FEASIBLE:
  ❌ FASTQ files are completely inaccessible (and were not provided by the user)
  Or ❌ every Level 3 strategy failed + the Level 4 subset is not identifiable
  → Skip directly to report-analyzer
```

---

## 4. Complete Search Chain

### 4.0 Overall Workflow

```
┌─────────────────────────────────────────────────────────────────┐
│  Stage A: Obtain an accession (the only bridge between paper and data) │
│    paper_meta.yaml → NOT_FOUND? → web search → still none → NOT_FEASIBLE │
├─────────────────────────────────────────────────────────────────┤
│  Stage B: Concurrent searches (run together once accession is known) │
│                                                                   │
│  Data side ──────────────────── Metadata side                    │
│  B1: Validate FASTQ with E-utilities   B4: Download SRA Run Table (CSV) │
│  B2: Verify platform/read length/layout B5: Sample BioSample XML │
│  B3: Record download parameters        B6: Journal supplements / figshare │
│       ↓                              ↓                           │
│  Output: FASTQ available + download URL B7: Parse and extract group labels │
│       ↓                              ↓                           │
│       └────→ Ask user to authorize download ──→ Output: sample_mapping.tsv │
│                 ↓                              ↓                  │
│          data-downloader downloads       template-generator consumes │
└─────────────────────────────────────────────────────────────────┘
```

### 4.1 Stage A: Locate the Accession

```
Input: the bioproject_accession field in paper_meta.yaml

Path 1 — BioProject known:
  bioproject_accession = "PRJNA123456"
  → Proceed directly to Stage B

Path 2 — SRR known but BioProject unknown:
  Extract an SRR accession from a user FASTQ filename (for example, SRR18063824)
  → esearch db=sra&term=SRR18063824 → reverse-lookup the BioProject
  → Success → supplement paper_meta.yaml → proceed to Stage B
  → Failure → fall back to the "no accession" path

Path 3 — NOT_FOUND:
  web search 1: "<paper title> SRA BioProject PRJNA accession raw data"
  web search 2: "<paper title> data availability sequencing data repository"
  web search 3: "<DOI> supplementary information data accession"
  → Found → supplement paper_meta.yaml → proceed to Stage B
  → None found → NOT_FEASIBLE (nothing can proceed without an accession)
```

### 4.2 Stage B: Concurrent Searches

#### 4.2.1 Data Side (→ data-downloader)

```
1. E-utilities esearch db=sra&term=<BioProject>
   → Confirm the number of runs, library layout (SE/PE), sequencing platform, and read length
2. Check whether FASTQ files can be downloaded publicly:
   - SRA: prefetch + fastq-dump
   - ENA: direct FTP download (faster)
   - Application required/restricted → NOT_FEASIBLE
3. Record download parameters in data_status.yaml:
   - accession, run_count, platform, layout, read_length
   - Recommended download method (prefer ENA FTP > SRA prefetch)
   → Hand off to data-downloader for the actual download
```

#### 4.2.2 Metadata Side (→ template-generator)

Search each source in the Level 2.2 priority table in order (that table is the sole authoritative source; this section only summarizes the workflow). As soon as a candidate is found, proceed immediately to Level 3 parsing and extraction. Start at priority 1 when the SRA route is available and at priority 3 when it is not. For supplementary materials found outside the SRA route, Level 5 must additionally verify whether sample_id values map to the user's FASTQ filenames.

### 4.3 Handoff to data-downloader

```
data-validator outputs:
  ├── data_status.yaml (accession + run list + basic platform/layout information)
  └── sample_mapping.tsv (group labels + sample-name mapping)

data-downloader reads:
  ├── data_status.yaml → identifies which BioProject to download, how many runs it has, and whether it is PE/SE
  └── Handles the download method itself (SRA Toolkit / ENA FTP / direct URL)
     — including environment creation, format conversion, resumable transfers, and other implementation details

User authorization workflow:
  FEASIBLE + FASTQ not present locally → "Found N runs in [SRA/ENA]. Download them?"
  User confirms → the orchestrator invokes data-downloader
  User declines → skip the download; the user will provide the data
```

---

## 5. Output Files

### data_feasibility_report.md

Must include: results of all five validation levels, the metadata file list and content summary, group-extraction attempts and results, per-step feasibility, and recommended actions.

### data_status.yaml

Machine-readable version with these key fields:
- `action`: validate / validate_metadata
- `feasibility`: FEASIBLE / PARTIALLY_FEASIBLE / NOT_FEASIBLE
- `fastq_provided_by_user`: true/false
- `metadata_provided_by_user`: true/false
- `level_3_group_extraction.success`: true/false
- `level_3_group_extraction.extracted_groups`: {group_name: count}
- `level_4_volume_match.author_over_upload`: true/false
- `level_4_volume_match.subset_identifiable`: true/false
- `level_5_sample_mapping.mapping_rate`: 0-100
- `level_5_sample_mapping.unmapped_samples`: [...]
- `verdict.feasible_steps`: [...]
- `verdict.blocked_steps`: [...]
- `verdict.missing_critical`: [...]

# Basic download information used by data-downloader (required when FEASIBLE)
- `accession`: BioProject / SRA accession (for example, PRJNA123456)
- `run_count`: total number of runs
- `platform`: sequencing platform (for example, Illumina NovaSeq 6000)
- `layout`: SE / PE
- `read_length`: read length (bp)
- `run_accessions`: [SRR18063824, SRR18063825, ...]

### sample_mapping.tsv

Machine-readable TSV used directly as input by template-generator:

```
run_accession	sample_name	group	[optional_covariates...]
```

- `run_accession`: SRR accession or FASTQ filename prefix, used to locate the FASTQ file
- `sample_name`: the sample name used in the paper, used as the sample ID within the pipeline
- If the two are identical (for example, both use the SRR accession), the two columns have the same value
- If covariates are available (age, sex, BMI), append them as additional columns

---

## 7. Return Protocol

```json
{
  "skill": "data-validator",
  "action": "validate_metadata",
  "feasibility": "PARTIALLY_FEASIBLE",
  "fastq_provided": true,
  "metadata_provided": false,
  "fastq_available": true,
  "group_labels_extracted": false,
  "group_extraction_detail": "BioSample Title identifies 10 DAT patients; no PD/HC distinction in 458 existing-therapy samples",
  "author_over_upload": true,
  "subset_identifiable": false,
  "sample_mapping_rate": 100,
  "sample_mapping_unmapped": [],
  "feasible_steps": ["quality_control","taxonomic_profiling_16S","alpha_diversity","beta_diversity","functional_prediction_16S"],
  "blocked_steps": ["differential_abundance","machine_learning","network_analysis"],
  "missing_critical": ["PD_vs_HC_diagnosis_labels"],
  "strategies_tried": ["host_disease_attribute","biosample_title_pattern","sample_name_pattern","supplementary_table"],
  "next_action": "human_decision_required",
  "options": [
    "Contact authors for clinical metadata",
    "Run limited analysis (QC + diversity + PICRUSt2 only)",
    "Abandon and generate INCONCLUSIVE report"
  ]
}
```
