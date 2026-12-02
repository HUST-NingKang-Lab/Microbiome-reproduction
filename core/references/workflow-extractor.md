# workflow-extractor

## Contents

- Responsibilities
- Inputs
- Outputs
- 0. OCR Text Extraction (Mandatory First Step for Every Paper)
- 1. Reading-source Selection (After OCR)
- 2. Methods Completeness Assessment
- Overall Specification Tier: MOSTLY_SPECIFIED
- Gap Inventory
- Gap Detection Map
- Tier Justification
- Writing Clarity Assessment
- Impact on Level 3
- 3. Step Mapping: AI-led + pool.yaml Constraints
- 4. Handling Tool Relationships
- 5. Handling Methods vs Results Inconsistencies
- ⚠️ Conflict: taxonomic_profiling tool mismatch
- 6. Inference Rules: Flexible AI Inference
- 7. Complete step_details.yaml Schema
- 8. Biological Claims Extraction
- CORE CLAIMS
- SUPPORTING OBSERVATIONS
- 9. Handling Supplementary Materials
- Supplementary Materials Detected
- 10. Level 3 Decision Queue
- 12. Design Rules
- Configuration File References
- extract_auto Return Protocol

## Responsibilities

Extract the canonical workflow and biological claims from a paper PDF and generate a complete execution plan. This is the most critical step in the entire reproduction workflow—**record a source location for each key step and core claim, and mark missing parameters explicitly. Revisit indexed pages when a field is unresolved.**

Two actions are available:

- `extract`: interactive mode (default). Ask the user Level 3 questions, notify the user when supplementary-material references are detected, and produce the complete output.
- `extract_auto`: automatic mode (called by batch-surveyor). The AI automatically selects the recommended answer to each Level 3 question and records it as `AUTO_RESOLVED`; when supplementary materials were not provided, mark them `SUPPLEMENTARY_UNAVAILABLE`. Do not show a dialog, pause, or ask the user. Return concise JSON instead of writing the complete files.

## Inputs

- `pdf_path`: absolute path to the paper PDF (passed through args)
- `workdir`: absolute path to the working directory (passed through args)
- Optional `supplementary_pdf_path`: path to the supplementary-material PDF

## Outputs

```
01_interpretation/
├── claims.md                  # The paper's biological claims (CORE + SUPPORTING)
├── workflow_graph.md          # Canonical workflow DAG (human-readable)
├── step_details.yaml          # Details for each step (tools, versions, parameters, databases, confidence)
├── level3_queue.md            # Queue of Level 3 decision questions
├── methods_completeness.md    # Methods completeness assessment (gap inventory + Specification Tier + Clarity summary)
└── writing_clarity.tsv        # Machine-readable Writing Clarity data (for cross-paper statistical analysis)
```

Also write `paper_meta.yaml` (global metadata).

---

## 0. OCR Text Extraction (Mandatory First Step for Every Paper)

### 0.1 When to Run

Obtain usable source text before analysis. Reuse validated text for the same PDF fingerprint and extraction settings, including text supplied by the batch coordinator. Index page locations on the structural pass, then revisit relevant Methods, tables, legends and Results. Use the PDF itself for visual evidence.

### 0.2 Procedure

```
1. Attempt to read the full PDF (using the Read tool)
   → If PDF text can be extracted → proceed directly to the three-pass reading (skip OCR)
   → If the PDF is scanned (every page displays "[Unsupported Image]" or text cannot be extracted)
      → run the OCR pipeline

2. OCR pipeline (scanned PDF):
   Step 1: pdftoppm -png -r 300 <pdf_path> <workdir>/pages/page
   Step 2: for each page-*.png: conda run -n env_tesseract tesseract <png> <png_base> -l eng
   Step 3: cat page-*.txt > "<paper_title>.txt"
   → Use the OCR-generated txt as the text source and begin the three-pass reading

3. Validate OCR output quality:
   - Verify that the generated txt contains > 500 lines (basic quality threshold)
   - Verify that it contains recognizable section headings such as Methods and Results
   - If OCR output is insufficient (<100 lines or entirely garbled) → UNPROCESSABLE

4. Handle UNPROCESSABLE:
   - Generate paper_meta.yaml with status=UNPROCESSABLE
   - Record the reason for failure
   - Ask the user to provide a readable version of the PDF
```

### 0.3 Required Environment

- **env_tesseract**: `conda create -n env_tesseract -c conda-forge tesseract -y`
- **pdftoppm**: system utility (poppler-utils) that must be preinstalled
- env-manager checks both before the pipeline begins

### 0.4 Output Files

```
workdir/
├── pages/                   # PNG pages (temporary; may be deleted after OCR)
│   ├── page-01.png
│   ├── page-01.txt
│   └── ...
└── <paper_title>.txt        # Merged, complete OCR text
```

---

## 1. Reading-source Selection (After OCR)

### 1.0 Source-file Selection Strategy

**Core principle: The PDF is the sole authoritative source. OCR text serves as the content carrier for the AI's reading and comprehension.**

```
1. PDF text can be extracted directly → use the PDF directly (source=PDF_TEXT)
2. PDF is scanned → use the txt file extracted by the OCR pipeline in 0.2 (source=OCR_TXT)
3. OCR fails → UNPROCESSABLE
```

### 1.1 First Pass: Structural Scan

**Purpose**: quickly establish a global understanding of the paper.

**Input**: full PDF text (preferred) or TXT text (fallback when the PDF is unreadable)
**Outputs**:
- Paper type (16S / SMG / multi_omics / metabolomics / other)
- Host/environment type (human / mouse / rat / soil / marine / ...)
- Sample size, sequencing platform, single-end/paired-end status
- Section structure (Methods subsections, Results subsections, and whether supplementary materials are referenced)
- BioProject / SRA / GEO / ENA accession (extracted from the Data Availability section)
- Initial `paper_meta.yaml` skeleton

**Procedure**:
- Read the Abstract first for an overview
- Scan all section/subsection headings
- Skim the opening paragraph of every section
- Identify Methods subsections related to data analysis
- Check for references such as "Supplementary", "Table S", or "Figure S"

### 1.2 Second Pass: Precise Extraction (Methods + Tables + Figure Legends)

**Purpose**: extract the complete analysis workflow from the Methods and related materials.

**Input**: complete Methods text, all tables, and figure legends
**Outputs**:
- Draft `step_details.yaml`
- Tool list (names, versions, parameters)
- Database list (names, versions, sources)
- Draft `level3_queue.md`

**Reading priorities**:

1. **Read the complete Methods closely**
   - "DNA extraction" / "Library preparation" → determine the sequencing strategy (pure wet-lab steps may be skipped)
   - Subsections such as "Bioinformatics analysis" / "Computational analysis" / "Data processing" → analyze sentence by sentence
   - Extract the tool name, version, non-default parameters, and databases for every analysis step
   - Watch for "as previously described [42]" → supplement it using AI knowledge (do not trace the original cited text)

2. **Read tables closely**
   - Find tables containing keywords such as "software" / "tool" / "version" / "database"
   - These tables are often the authoritative source for tools and versions
   - When the PDF tool cannot parse a table's structure, the AI analyzes the raw text directly

3. **Read figure legends closely**
   - Figure titles and legends often mention analysis methods and statistics
   - Example: "PCoA of Bray-Curtis distances (PERMANOVA, P=0.02)"

### 1.3 Third Pass: Cross-validation + Claims Extraction (Results)

**Purpose**: validate workflow completeness, extract biological claims, and identify Methods/Results inconsistencies.

**Input**: complete Results text + outputs from the first two passes
**Outputs**:
- `claims.md`
- List of Methods/Results conflicts
- Confidence adjustments
- Updated `level3_queue.md`

**Checklist**:

1. **Cross-validate tools**
   - For every tool mentioned in Methods → is there evidence of its use in Results?
   - For every tool name appearing in Results → is it described in Methods?
   - If there is an inconsistency → handle it by stage (see Section 3)

2. **Extract claims** (see Section 7 for details)
   - For every statistically supported finding → determine whether it is a CORE or SUPPORTING claim
   - Negative findings (null results) are also important claims

### 1.4 Determine the Data Type

After the first-pass structural scan, `data_type` must be assigned one of the following values:

| data_type | Meaning | Typical Features |
|-----------|---------|------------------|
| `16S` | 16S rRNA amplicon sequencing | V3-V4/V4 region, OTU/ASV, QIIME/mothur/DADA2 |
| `SMG` | Shotgun metagenomics/metatranscriptomics | Whole-genome/whole-transcriptome sequencing, MetaPhlAn/Kraken2/HUMAnN, assembly |
| `multi_omics` | Multi-omics | Microbiome + metabolomics/proteomics/immunology/MRI or other multiple data layers |
| `metabolomics` | Metabolomics only | Metabolite measurements only; no sequencing data |
| `other` | Nonstandard microbiome study | MR (Mendelian Randomization)/GWAS/genetics/literature review/purely computational study |

**Important**:
- Classify strictly according to the paper's actual methods. Do not default to SMG merely because the title contains "microbiome".
- **Classify metatranscriptomics as SMG**: its analysis pipeline (QC→host/rRNA removal→taxonomic annotation→diversity→differential analysis→functional annotation) closely matches SMG and uses the same toolchain (MetaPhlAn/HUMAnN/vegan, etc.); from a reproduction perspective, there is no essential difference.

### 1.5 Handling Non-microbiome Papers

If the paper does not contain microbiome sequencing data (for example, a purely MR study, GWAS, or genetic-correlation analysis):

```
1. Set data_type to "other"
2. In paper_meta.yaml, canonical_steps must still list the paper's analysis steps
3. Extract claims normally in claims.md
4. Add the following note to level3_queue.md:
   "This paper contains no microbiome sequencing data and is a [MR/GWAS/genetics] study. The core pipeline of the current skill cannot reproduce this type of analysis. To proceed with reproduction, confirm whether usable microbiome sequencing data are available."
5. Downstream sub-skills (env-manager, template-generator) handle steps of type "other" specially
```

### 1.6 The Step `reason` Must Contain Paper-specific Information

The `reason` field of every canonical step **must contain specific information from the paper**; generic templates are prohibited.

```
✅ Good reasons:
   "Trimmomatic v0.39 used for adapter trimming and quality filtering (Methods 2.3)"
   "MetaPhlAn 4.0 used for taxonomic profiling with default parameters"
   "Human gut metagenomics requires host DNA removal — paper did not describe this step (INFERRED)"

❌ Bad reasons (generic templates; prohibited):
   "Raw sequencing data requires quality filtering"
   "Taxonomic profiling assigns microbial identities"
   "Alpha diversity measures within-sample microbial diversity"
```

### 1.7 Data Availability Extraction: BioProject / SRA Accession

**This is the only bridge between the paper and the raw data. Do not skip it.**

#### 1.7.1 Extraction Strategy

```
1. Locate the Data Availability / Data Accessibility / Data Deposition section in the main text
   → Search for accession patterns:
     BioProject: PRJNA[0-9]+
     SRA:        SRP[0-9]+ / SRX[0-9]+ / SRR[0-9]+
     GEO:        GSE[0-9]+
     ENA:        PRJEB[0-9]+ / ERP[0-9]+
     DDBJ:       PRJDB[0-9]+
     CNGB:       CNP[0-9]+ / CNA[0-9]+

2. Found in the main text → record the accession → write it to paper_meta.yaml → stop

3. Not found in the main text → check whether the user provided a supplementary-material PDF
   ├── Supplement provided → search its Data Availability section
   │                         → found → record it → write it to paper_meta.yaml → stop
   │                         → not found → continue to step 4
   └── No supplement provided → continue to step 4

4. Not found in either the main text or supplementary materials → write to paper_meta.yaml:
   bioproject_accession: "NOT_FOUND"
   → data-validator will use web search as a fallback
```

#### 1.7.2 Extraction Priority

When multiple accessions appear, use the following priority:

| Priority | Accession Type | Reason |
|----------|----------------|--------|
| 1 | BioProject (PRJNA) | One accession covers all runs and can be used directly with SRA Run Selector |
| 2 | SRA Study (SRP) | Equivalent to BioProject and directly queryable |
| 3 | GEO (GSE) | Focuses on expression matrices, but some microbiome studies deposit data in GEO |
| 4 | ENA (PRJEB) | European mirror equivalent to BioProject |
| 5 | Individual SRR/SRX | Requires a reverse lookup of the parent BioProject, adding one step |

#### 1.7.3 Handling the Absence of an Accession

```
If no accession is found in either the main text or supplementary materials:
  → write bioproject_accession: "NOT_FOUND" to paper_meta.yaml
  → data-validator will trigger web search as a fallback
  → if web search also finds nothing → NOT_FEASIBLE
```

#### 1.7.4 Special Notes

- **Some papers cite GEO although the actual data are in SRA**: GEO stores expression matrices, whereas SRA stores raw sequencing data. Prefer SRA/BioProject when downloading FASTQ files.
- **Multiple BioProjects**: some multi-cohort studies may deposit cohorts separately. Record all accessions, separated by `;`.
- **Application-required/restricted access**: examples include dbGaP (phs) and EGA (EGAS). Append `[RESTRICTED]` to the accession; data-validator will classify it as NOT_FEASIBLE.

---

## 2. Methods Completeness Assessment

### 2.0 Design Rationale

**This is not a scoring system.** Do not use numeric scores or percentages because:
- The impact of two MINOR gaps is far smaller than that of one CRITICAL gap, so they cannot be added or subtracted meaningfully
- Papers with more steps inherently have more "opportunities" to contain gaps, making counts unfair
- The actual impact of a gap cannot be quantified before execution

Instead, use a three-level structure—**Gap Type × Severity → Specification Tier**. Tell the user directly how completely the paper reports its Methods and what kind of gap each one is.

Write the assessment to `01_interpretation/methods_completeness.md`. It **does not participate in downstream execution** and is for the user's reference only.

### 2.1 Gap Types

During the three reading passes, the AI checks every canonical step for the following gap types:

| Gap Type | Meaning | Detection Signal |
|----------|---------|------------------|
| `MISSING_STEP` | Results/Figures clearly show that a step was performed, but Methods never mentions it | A figure contains a PCoA but Methods has no "beta diversity" section; Results contains a rarefaction curve but Methods does not describe rarefaction |
| `UNNAMED_TOOL` | A step is mentioned, but the tool used is not named | "we performed quality filtering"—fastp/trimmomatic is not specified |
| `CUSTOM_CODE` | Custom/in-house scripts were used and no public code is available | "custom Perl script", "in-house pipeline", or an untraceable "as previously described [42]" |
| `CONTRADICTORY` | Contradiction within Methods or between Methods and Results | Methods says "reads trimmed to 100bp" while a Results table says 150bp; Methods says PE while a Results header says SE |
| `UNVERSIONED` | A tool is named but its version is absent | "we used fastp"—version 0.23.4 is not given |
| `UNSPECIFIED_DB` | A reference database is mentioned but its version cannot be determined | "aligned to KEGG"—the KEGG release is not given |
| `UNSPECIFIED_PARAM` | The tool and version are provided, but a key parameter is missing or vague | "trimmed reads" without a trim length/threshold; "default parameters were used" when there is no accepted industry-wide default |
| `BOUNDARY_UNCLEAR` | The analysis boundary is ambiguous and upstream dependencies are not defined | "aligned to the 11.4M gene catalog from [ref]"—the construction of that catalog is not described; is reproducing the catalog itself in scope? |

**Additional checks** (run at the end of the three reading passes):

```
1. Code-availability check (mandatory search):
   → web search "<paper title> github code" (search even when the main text does not mention code)
   → Does the Code Availability / Data Availability section mention a GitHub repository?
   If found (declared in the paper or discovered through web search):
     → Record the repository URL
     → Inspect the README, script filenames, and lines containing key parameters
     → Include repository content in the four-element Clarity Assessment
     → Even if the main text omits a version, conda install xxx=1.2.3 in a GitHub script counts as "version provided"
   If the paper states "available upon request" → mark an INFO gap
   If nothing is found → mark an INFO gap

2. Supplementary-material reference check:
   Does the main text refer to methodological details in supplementary tables/appendices?
   For example, "detailed parameters are provided in Supplementary Table S2"
   → Record this as a potential information source and ask the user to provide the supplementary materials
```

### 2.2 Determine Severity

| Severity | Criterion | Included Gap Types |
|----------|-----------|--------------------|
| **CRITICAL** | Blocks tool selection or workflow reconstruction | `MISSING_STEP`, `UNNAMED_TOOL`, `CUSTOM_CODE`, `CONTRADICTORY` |
| **MODERATE** | The tool is known, but a version/database/parameter is missing and may affect exact reproduction | `UNVERSIONED`, `UNSPECIFIED_DB`, `BOUNDARY_UNCLEAR` |
| **MINOR** | Small ambiguity that does not affect the main reproduction | `UNSPECIFIED_PARAM` (parameters with little impact) |
| **INFO** | Information worth noting that does not affect reproduction | `CODE_AVAILABLE` (positive; public code exists), empty/incomplete GitHub repository |

### 2.3 Specification Tier

Determine the completeness of the paper's Methods from the severity and number of all gaps:

```
FULLY_SPECIFIED:
  - Zero CRITICAL gaps
  - Zero MODERATE gaps
  → Tools, versions, and key parameters are all specified
  → No Level 3 decision is needed; scripts can be generated directly

MOSTLY_SPECIFIED:
  - Zero CRITICAL gaps
  - 1–3 independent MODERATE gaps
  → All tools are named, but some tool or database versions are missing
  → A small number of Level 3 questions

PARTIALLY_SPECIFIED:
  - 1–3 CRITICAL gaps, or ≥4 MODERATE gaps
  → Some tools are unnamed, or versions are missing on a broad scale
  → Many Level 3 decisions are needed

MINIMALLY_SPECIFIED:
  - ≥4 CRITICAL gaps
  → Multiple workflow steps are described only vaguely, or no analysis details are provided
  → Automatic reproduction is nearly impossible
```

**Note**: MINOR and INFO gaps do not affect the Tier. Even multiple `UNSPECIFIED_PARAM` gaps should not lower MOSTLY to PARTIALLY.

**Upgrade effect of a code repository**: if the paper provides a complete public code repository (and web search confirms that it exists and has content), the Tier may be improved:
- Code repository present + originally PARTIALLY_SPECIFIED → upgrade to MOSTLY_SPECIFIED (the code fills tool/parameter gaps)
- Code is claimed but the repository is empty → mark an `INFO` gap; do not upgrade

### 2.4 Output File: methods_completeness.md

```markdown
# Methods Completeness Assessment — <paper_title>

## Overall Specification Tier: MOSTLY_SPECIFIED

**Summary**: The paper's Methods are generally complete. Tool names are explicitly provided for all analysis steps; two tools lack version numbers and one parameter is described ambiguously. There are no CRITICAL gaps.

## Gap Inventory

### CRITICAL
*None*

### MODERATE

| ID | Step | Gap Type | Detail | Source | Resolution |
|----|------|----------|--------|--------|------------|
| G1 | quality_control | UNVERSIONED | The paper says "we used fastp" but does not provide a version | Methods 2.3 | → Trigger Level 3 Q1 |
| G2 | taxonomic_profiling | UNSPECIFIED_DB | "aligned to mOTU reference" does not specify the mOTU version | Methods 2.5 | → Trigger Level 3 Q2 |

### MINOR

| ID | Step | Gap Type | Detail | Source |
|----|------|----------|--------|--------|
| G3 | alpha_diversity | UNSPECIFIED_PARAM | "Shannon index was calculated"—whether the data were rarefied is not stated | Methods 2.7 |

### INFO

| ID | Note |
|----|------|
| I1 | Code Availability: the paper states "code available at https://github.com/xxx"—the repository exists and contains files |

## Gap Detection Map

Each gap was detected during one of the three reading passes:

| Pass | Gaps Detected |
|------|--------------|
| 1st (structure scan) | — |
| 2nd (Methods extraction) | G1, G2, G3 |
| 3rd (cross-validation) | — |

## Tier Justification

- CRITICAL gaps: 0 → OK
- MODERATE gaps: 2 (G1, G2) → within MOSTLY_SPECIFIED range (≤3)
- → **MOSTLY_SPECIFIED**

## Writing Clarity Assessment

### Per-Step Grades

| Step | Tool | Version | Parameters | DB | Grade | Key Gaps |
|------|:----:|:-------:|:----------:|:--:|:-----:|----------|
| quality_control | ✓ | ✓ | ✓ | N/A | **A** | — |
| host_decontamination | ✓ | ✓ | ✗ | ✗ | **B** | Parameters + DB unspecified |
| taxonomic_profiling | ✓ | ✗ | ✓ | ✗ | **C** | Version + DB not reported |
| differential_abundance | ✗ | ✗ | ✗ | ✗ | **D** | Tool unnamed |
| functional_prediction | — | — | — | — | **F** | Not described in Methods |

### Distribution

```
A: 6/10   B: 1/10   C: 1/10   D: 1/10   F: 1/10
```

### Assessment

[AI assessment of overall writing quality, focused on actionability]

### Data Sources

| Source | Contributed to Clarity |
|--------|----------------------|
| Paper Methods | 7 steps |
| GitHub repo | 2 steps (host_decontamination, machine_learning) |
| Supplementary tables | 0 (not provided) |

## Impact on Level 3

G1 and G2 trigger Level 3 questions for tool version and database version selection.
```

### 2.5 Special-case Handling

**Papers with no analysis details**:
```
If Methods contains no bioinformatics-analysis section at all (for example, a purely wet-lab study or purely clinical statistics):
  → data_type = "other"
  → Specification Tier = MINIMALLY_SPECIFIED
  → Add "No bioinformatics analysis described" to the Gap Inventory
  → Do not stop the workflow, but warn the user
```

**Papers in which every step is NOT_IN_POOL**:
```
If the paper's analysis steps use tools/methods absent from pool.yaml:
  → Still assess Methods completeness (the assessment dimensions do not change)
  → In the Gap Inventory, mark every NOT_IN_POOL step as "tool not in pool"
  → This is not a Methods gap; it is a gap in pool coverage
  → Do not include it in the Tier calculation
```

---

### 2.6 Writing Clarity Assessment

#### Objective

Assess the **actionability** of the paper's Methods: given the paper and all materials the authors have made public (main text, supplementary materials, GitHub), can a competent bioinformatician determine how to perform every step without contacting the authors?

**Assess only the authors' writing quality, not time-related factors**:
- Included in this assessment: Were tool names provided? Were version numbers provided? Were parameters provided? Are the steps complete?
- Excluded from this assessment: retired databases and unavailable software versions (these are time-related factors discovered by env-manager)

#### Information Boundary

The location of the information does not matter; include it if it appears anywhere in author-provided materials:

| Information Source | How It Is Included |
|--------------------|--------------------|
| Main paper | Extracted during the three-pass reading |
| STAR Methods / methods table | Extracted during the three-pass reading |
| Supplementary materials | Included if the user provides a supplementary PDF |
| GitHub repository | Proactively found with web search during the additional check (already run in Section 2.1) |
| Data Availability section | Extracted during the three-pass reading |

**Important**: `conda install fastp=0.23.4` in a GitHub repository script counts as "tool and version both provided"—where the information appears does not matter; only whether it is available matters.

#### Four-element Check

For each canonical step, check the following four elements:

| # | Element | Meaning | Example |
|---|---------|---------|---------|
| 1 | **Tool identity** | The tool/software/package used is known | fastp / MetaPhlAn / vegan |
| 2 | **Tool version** | The tool's version number is known | fastp 0.23.4 / MetaPhlAn 4.0 |
| 3 | **Key parameters** | Non-default parameters are described | min_quality=20, prevalence=10% |
| 4 | **Reference database** | The database and its version are stated (when the step depends on a database) | SILVA 138, KEGG Release 102 |

**Rules for checking elements**:
- Check element 4 (database) only when the step depends on a database. Skip it for steps with no database dependency (such as alpha_diversity) and mark it N/A
- Threshold for element 3 (key parameters): only non-default parameters need to be provided. If the paper says "default parameters were used" → treat the element as provided (the authors explicitly declared use of defaults)
- If the tool itself has no meaningful version concept (for example, some R package functions such as `vegan::diversity`), mark the version element N/A
- **Command-line parameters and version numbers in GitHub scripts are equivalent to descriptions in the main text**—they have exactly the same effect

#### Step-level Determination

| Grade | Meaning | Criterion |
|-------|---------|-----------|
| **A — Fully actionable** | It can be followed directly; nothing needs to be guessed | All applicable elements are present |
| **B — Mostly actionable** | The tool and version are known, but some parameters or database information is missing | Tool identity + version ✓; other elements have gaps |
| **C — Barely actionable** | The tool is known, but its version is not | Tool identity ✓; version ✗ |
| **D — Nearly unactionable** | The general analysis is known, but the tool is not | Tool identity ✗ |
| **F — Missing** | Results/Figures clearly show the analysis, but Methods never mentions it | MISSING_STEP |

**N/A**: mark an element not applicable when the step does not require it (for example, no database dependency → database element N/A).

**Determination examples**:

| Step | Tool Identity | Version | Parameters | Database | Grade |
|------|:---:|:---:|:---:|:---:|:---:|
| quality_control | fastp ✓ | 0.23.4 ✓ | --qualified_quality_phred 20 ✓ | N/A | **A** |
| taxonomic_profiling | MetaPhlAn ✓ | ✗ | "default parameters" ✓ | mpa_latest ✗ | **C** |
| host_decontamination | Bowtie2 ✓ | 2.5.4 ✓ | ✗ | GRCh38 ✗ | **B** |
| differential_abundance | ✗ (only the fact that differential analysis was performed is known) | ✗ | ✗ | N/A | **D** |
| functional_prediction | — | — | — | — | **F** (MISSING_STEP) |

#### Paper-level Distribution Summary

**Do not calculate a weighted total score.** The grade for each step is determined by its weakest element (one key missing element is enough); summarize the paper as a distribution:

```
Writing Clarity Distribution:
  A: 5/10   B: 2/10   C: 2/10   D: 0/10   F: 1/10
```

This distribution is more informative than an abstract overall score:
- More A grades = the authors wrote very clearly
- More C+D+F grades = reproduction requires substantial inference
- Any F grade = a step is entirely absent from Methods

#### Relationship to the Gap Inventory and Specification Tier

| Assessment | Purpose | Audience |
|------------|---------|----------|
| **Gap Inventory** | Drive Level 3 decisions and mark specific missing information | Internal pipeline |
| **Specification Tier** | Determine Methods completeness and how many Level 3 questions are required | Internal pipeline |
| **Writing Clarity** | Assess authorial writing quality and support future comparisons across papers/journals | External analysis |

All three use the same data source (the gap-detection results) but present it from different perspectives.

#### Outputs

1. **`methods_completeness.md`** — includes a Writing Clarity summary section
2. **`step_details.yaml`** — adds a `clarity_grade` field to the flags for each step
3. **`writing_clarity.tsv`** — standalone machine-readable file for statistical analysis across papers

**`writing_clarity.tsv` format** (TSV; one row per step):

```
journal	step	canonical_name	tool_identity	tool_version	parameters	database	grade	data_sources
Cell	quality_control	quality_control	TRUE	TRUE	TRUE	NA	A	paper
Cell	host_decontamination	host_decontamination	TRUE	TRUE	FALSE	FALSE	B	github
Cell	taxonomic_profiling_SMG	taxonomic_profiling	TRUE	FALSE	TRUE	FALSE	C	paper
Cell	differential_abundance	differential_abundance	FALSE	FALSE	FALSE	NA	D	paper
Cell	functional_prediction_16S	functional_prediction	FALSE	FALSE	FALSE	FALSE	F	
```

**Field descriptions**:

| Field | Description |
|-------|-------------|
| `journal` | Journal name, obtained from `paper_meta.yaml` or PDF metadata |
| `step` | step_id (for example, `quality_control`) |
| `canonical_name` | Canonical step name in pool.yaml |
| `tool_identity` | TRUE = tool name provided; FALSE = not provided |
| `tool_version` | TRUE = version provided; FALSE = not provided; NA = the tool has no version concept |
| `parameters` | TRUE = non-default parameters are provided (or use of defaults is explicitly declared); FALSE = parameters are missing |
| `database` | TRUE = database + version provided; FALSE = database information missing; NA = no database dependency |
| `grade` | A / B / C / D / F |
| `data_sources` | Primary information source: `paper` / `github` / `supplementary` / empty (no information found) |

**Obtaining the `journal` field**:
- Prefer journal metadata extracted from the PDF
- If the PDF has no journal metadata → write `unknown`
- This field appears first in the header and has the same value in every row

**Statistical usage**:
```bash
# Summarize the A/B/C/D/F distribution by journal
cat */writing_clarity.tsv | awk '{print $1,$8}' | sort | uniq -c | ...

# Summarize by canonical step
awk '{print $3,$8}' */writing_clarity.tsv | sort | uniq -c | ...
```

---

## 3. Step Mapping: AI-led + pool.yaml Constraints

**Core principle: The AI determines which canonical step corresponds to each analysis step through semantic understanding of the paper's context, but canonical_name must be selected from the tools section of pool.yaml.**

### 3.0 canonical_name Value Rules (Mandatory)

```
canonical_name must equal a key that exists in the tools section of pool.yaml.

Canonical step keys available in pool.yaml:
  quality_control, host_decontamination,
  taxonomic_profiling_16S, taxonomic_profiling_SMG,
  functional_profiling, functional_prediction_16S,
  metagenomic_assembly, gene_prediction, gene_clustering, gene_annotation,
  alpha_diversity, beta_diversity,
  differential_abundance, machine_learning,
  batch_correction, strain_profiling,
  network_analysis, multi_omics_integration,
  functional_enrichment

If a paper step cannot be matched to any pool key:
  → Set canonical_name to NOT_IN_POOL
  → Explain the purpose of that step in reason
  → Downstream sub-skills will skip NOT_IN_POOL steps

If a paper step can match multiple pool keys (for example, either taxonomic_profiling_16S or taxonomic_profiling_SMG):
  → Select the correct variant based on data_type
  → 16S data → taxonomic_profiling_16S
  → SMG data → taxonomic_profiling_SMG
```

### 3.1 Step-classification Principle: By Data Transformation, Not Tool Name

**Core principle: one step = one independent transformation of the data.** The criterion is not "which tool was used," but "what did the data change from and into?"

```
Raw reads →(QC)→ clean reads →(ASV inference/OTU clustering)→ feature table →(taxonomic annotation)→ taxon-abundance table →(diversity)→ diversity index →(differential analysis)→ significant taxa
```

**Specific rules:**

1. **ASV/OTU inference ≠ taxonomic annotation**:
   - DADA2, deblur, UNOISE, UPARSE, and similar tools perform "sequence denoising/chimera removal/clustering," transforming reads into an ASV/OTU table
   - QIIME2 feature-classifier, RDP Classifier, Kraken2, and MetaPhlAn "assign taxonomic labels to sequences/ASVs," transforming an ASV table into a taxonomically annotated abundance table
   - Even when DADA2 is invoked through a QIIME2 plugin, it remains an ASV-inference step, not a Taxonomy step
   - Databases such as SILVA/GreenGenes serve only the taxonomic-annotation step and are unrelated to ASV inference

2. **Expand platform tools by function**:
   - QIIME2 / mothur are platforms that contain multiple independent data transformations
   - If the paper describes DADA2 denoising in QIIME2 → count it as an ASV-inference step
   - If the same paper describes taxonomic classification in QIIME2 → count it as a separate Taxonomy step
   - The two steps have different inputs and outputs and must be counted separately

3. **Do not treat internal dependencies as independent steps**:
   - Tool A internally invokes tool B as an engine → tool B is not an independent step
   - MetaPhlAn internally invokes Bowtie2 → do not count Bowtie2 separately
   - Detection signal: the paper says only "we used MetaPhlAn" and does not independently describe Bowtie2's parameters and inputs/outputs

4. **General decision process** (applicable to any unfamiliar combination of tools):
   ```
   Ask three questions:
     Q1: What transformation does this tool apply to the data? (What is the input, and what does the output become?)
     Q2: Is this transformation the same type of operation as the preceding transformation, or a different one?
     Q3: If different, does it have an independent input, independent parameters, and an independent output?
   
   If all three parts of Q3 are "yes" → make it an independent step
   If Q2 is "the same type" → the operations may be merged (for example, FastQC+MultiQC are both quality assessment)
   If the tool is only the internal engine of another tool → do not make it an independent step
   ```

### 3.3 Tool Names Are Only Supporting Evidence

The names of tools used in the paper are the starting point for mapping, but the same tool may serve different purposes:

```
"we used Bowtie2 to align reads to the human genome"       → host_decontamination
"MetaPhlAn uses Bowtie2 internally for marker alignment"   → do not list as a separate step (internal dependency)
```

The AI must distinguish **independent analysis steps** from **internal tool dependencies**.

---

## 4. Handling Tool Relationships

### 4.1 Analysis Stage vs Data-processing Stage

| Stage Type | Included Steps | Multiple-tool Strategy | Conflict Strategy |
|------------|----------------|------------------------|-------------------|
| **Data processing** | quality_control, host_decontamination, taxonomic_profiling, functional_profiling, assembly, gene_prediction, gene_clustering, gene_annotation | **Strictly one-to-one**: select only one primary tool for each step | Multiple tools appear → ask a Level 3 question and provide an AI recommendation |
| **Data analysis** | alpha_diversity, beta_diversity, differential_abundance, machine_learning, batch_correction, strain_profiling, multi_omics_integration | **May run in parallel**: multiple tools may coexist | Methods/Results inconsistency → run all tools and present a comparison in the report |

**Reason**: output from a data-processing stage becomes downstream input and cannot be split; analysis stages consume few resources (tokens and time), so the cost of running them in parallel is manageable.

### 4.2 One Tool Across Multiple Steps

The same tool may serve different canonical steps in different contexts:

- Bowtie2 → host_decontamination (independent removal of host reads) or an internal dependency (invoked by MetaPhlAn)
- QIIME2 → platform-level tool that must be expanded into quality_control + taxonomic_profiling_16S + alpha_diversity + beta_diversity
- MEGAHIT → can only be assembly, never another step

The AI decides by combining **the context of the paper's description** with **tool_metadata in pool.yaml**.

#### 4.2.1 Rules for Expanding Platform-level Tools

For platform-level tools such as QIIME2, mothur, and metaWRAP, the AI must determine which canonical steps their internal functions represent and expand them into multiple independent steps.

```yaml
# Example tool_metadata in pool.yaml
QIIME2:
  type: platform
  expands_to:
    - quality_control        # DADA2 / deblur
    - taxonomic_profiling_16S  # feature-classifier
    - alpha_diversity        # diversity plugin
    - beta_diversity         # diversity plugin

metaWRAP:
  type: platform
  internal_tools: [CheckM, MEGAHIT, CONCOCT, MaxBin2, MetaBAT2]
  note: "Do not list internal tools as separate steps in the canonical workflow"
```

### 4.3 Do Not List Internal Dependencies as Separate Steps

If a tool's role in the paper is to act as an **internal dependency** of another tool, do not list it as a separate step:

- MetaPhlAn internally invokes Bowtie2 → not an independent host_decontamination step
- metaWRAP internally invokes CheckM → not an independent step
- HUMAnN internally invokes DIAMOND → not an independent gene_annotation step

The AI must determine whether the tool is invoked explicitly by the user as an analysis step or invoked passively by another tool.

---

## 5. Handling Methods vs Results Inconsistencies

### 5.1 Detection

During the third reading pass, the AI explicitly compares:
1. All tool names appearing in Methods
2. All tool names appearing in Results + Figure Legends
3. Compute the diff and mark inconsistencies

### 5.2 Handle by Stage

**Data-processing inconsistency → Level 3 question with an AI recommendation:**

```markdown
## ⚠️ Conflict: taxonomic_profiling tool mismatch

| Source | Tool |
|--------|------|
| Methods (Section 2.4) | MetaPhlAn 4.0 |
| Results (Figure 2A) | Kraken2/Bracken |

**AI Recommendation**: Use MetaPhlAn 4.0 (Methods)
**Reasoning**: MetaPhlAn is the primary tool described in Methods and figure legends
may use "Kraken2" loosely. MetaPhlAn is the more likely intended tool for species-level
profiling in this context.

**Select**: [ ] MetaPhlAn 4.0 (AI recommended) / [ ] Kraken2 / [ ] Both
```

**Data-analysis inconsistency → run all tools and compare them in the report:**

Generate scripts for both tools; execution-engine runs all variants sequentially, and report-analyzer presents a comparison of the results.

### 5.3 Analyses Present in Results but Absent from Methods

If Results contains clear evidence of an analysis method (for example, a LEfSe plot or random-forest ROC) that Methods never describes:
- **Data-analysis stage** → add it directly, mark it `source: INFERRED`, and use default parameters
- **Data-processing stage** → ask the user through Level 3 whether to add it

---

## 6. Inference Rules: Flexible AI Inference

**Core principle: Based on the paper's sample type, experimental design, data source, and core claims, the AI flexibly infers which steps are required even though the paper does not mention them. Do not rely on a hardcoded rule table.**

### 6.1 Inference Dimensions

When making inferences, the AI must consider the following dimensions:

| Dimension | Examples | Impact |
|-----------|----------|--------|
| Sample type | Feces / skin / oral cavity / blood / tissue / soil / marine | Host-DNA proportion differs enormously and affects the host_decontamination inference |
| Host type | human / mouse / rat / pig / primate / livestock / none | Whether host DNA must be removed |
| Data type | 16S / SMG / multi_omics / metabolomics | Determines the set of candidate analysis steps |
| Experimental design | case-control / longitudinal / cross-sectional / multi-cohort | Affects inference of differential and diversity analyses |
| Core claims | The paper's principal findings | Determines which analyses are necessary supporting steps |

### 6.2 Inference Examples (Non-exhaustive; AI Decides)

- `quality_control`: always infer as required for raw sequencing data
- `host_decontamination`: decide from the combination of host + sample type + data type (fecal SMG usually has <1% host DNA, but community practice still removes it; skin SMG often has >90% host DNA, so removal is mandatory; 16S generally does not require it because of primer specificity; soil/marine samples do not require it)
- `taxonomic_profiling`: core step in microbiome research; infer it whenever sequencing data are present
- `alpha_diversity` / `beta_diversity`: infer based on the paper's core claims. If the claims do not concern diversity at all, these steps need not be inferred
- `differential_abundance`: infer when the design includes group comparisons
- `functional_profiling`: infer for SMG data when the paper discusses function-related findings
- `gene_prediction`: infer when assembly is present
- `functional_enrichment`: infer when functional_profiling is present and there are between-group differences

### 6.3 Source Labels

Every inferred step must be labeled as one of the following:
- `source: INFERRED` — not mentioned in the paper, but required by data-processing logic
- `source: EXPLICIT` — explicitly described in the paper's Methods
- `source: NOT_MENTIONED_OPTIONAL` — neither mentioned nor required; generate a script but do not run it (the user may enable it)

---

## 7. Complete step_details.yaml Schema

### 8.1 Field Descriptions

```yaml
steps:
  - step_id: quality_control             # Canonical step ID (maps to pool.yaml)
    canonical_name: quality_control
    source: EXPLICIT                     # EXPLICIT | INFERRED | NOT_MENTIONED_OPTIONAL
    confidence: HIGH                     # HIGH | MEDIUM | LOW
    phase: data_processing               # data_processing | data_analysis

    # --- Tool information ---
    tools:
      primary:
        name: fastp
        version: "0.23.4"
        version_source: EXPLICIT         # EXPLICIT | INFERRED | NOT_SPECIFIED
      parallel: []                       # List of tools that may run in parallel during the analysis stage

    # --- Parameter information (extract only non-default parameters explicitly stated in the paper) ---
    parameters:
      - name: "--qualified_quality_phred"
        value: "20"
        type: integer
        source: EXPLICIT
        citation_context: "bases with a quality score below 20 were trimmed"

      - name: "--length_required"
        value: "75"
        type: integer
        source: EXPLICIT
        citation_context: "reads shorter than 75 bp were discarded"

    # If the paper says "using default parameters" → leave parameters: [] empty

    # --- Database dependencies ---
    databases:
      - name: human_GRCh38               # Maps to a key in databases.yaml
        version_source: NOT_SPECIFIED    # EXPLICIT | DEFAULT | NOT_SPECIFIED
        version_used: null               # Version specified by the paper; null = use the default in databases.yaml
        citation_context: "reads were aligned to the human reference genome (GRCh38)"

    # --- Inputs and outputs ---
    inputs:
      - from_step: null                  # null = raw_data; otherwise use a step_id
        expected_files: "*.fastq.gz"
        mode: PE                         # PE | SE | either
    outputs:
      - file_pattern: "{sample}_fastp_R1.fastq.gz"
        content_type: "quality-filtered paired-end reads"
      - file_pattern: "{sample}_fastp_R2.fastq.gz"
        content_type: "quality-filtered paired-end reads"

    # --- Execution metadata ---
    execution:
      estimated_cpu: 4
      estimated_memory_gb: 8
      estimated_runtime_per_sample_min: 10
      requires_gpu: false
      parallelizable: true               # Multiple samples can run in parallel
      stage: data_processing             # data_processing | data_analysis

    # --- Paper citation context ---
    paper_context:
      methods_quote: "Raw reads were quality filtered using fastp v0.23.4 with default parameters"
      methods_section: "2.3 Quality control and host decontamination"
      results_mentions: []
      confidence: HIGH

    # --- Issue flags ---
    flags:
      has_methods_results_conflict: false
      missing_version: false
      triggered_level3: false
      is_parallel_analysis: false
      is_nested_tool: false              # true = this tool is a dependency of another tool; do not list it as an independent step
      clarity_grade: A                   # Writing Clarity Assessment: A/B/C/D/F
```

### 8.2 Confidence Determination

| Confidence | Condition | Handling |
|------------|-----------|----------|
| **HIGH** | The paper explicitly gives the tool name + version + parameters | Accept directly; do not ask |
| **MEDIUM** | The paper names the tool but its version/parameters are vague, or the step is AI-inferred | Accept normally and record a warning |
| **LOW** | The paper's description is ambiguous, an unresolvable Methods/Results conflict exists, or the tool is supplied only from AI knowledge | **Trigger Level 3 confirmation** |

Keep the confidence threshold permissive: trigger Level 3 only when there is genuine uncertainty. Most inferred steps remain MEDIUM even when no version is available and do not require a question.

---

## 8. Biological Claims Extraction

### 8.1 Two-level Classification

| Level | Meaning | Requirement |
|-------|---------|-------------|
| **CORE** | Central claim directly related to the paper's title/abstract and supported statistically. If overturned, the paper's conclusion is undermined. | Must be verified |
| **SUPPORTING** | Supporting observation or descriptive/exploratory finding. Discrepancies may have a reasonable explanation. | Verify when possible |

Do not extract BACKGROUND statements (domain knowledge such as "SCFAs are produced by gut bacteria").

### 8.2 Classification Dimensions

| Dimension | CORE | SUPPORTING |
|-----------|:----:|:----------:|
| Directly related to the paper's title/abstract | ✅ | Indirectly related |
| Has a statistical test (P/FDR/effect size) | ✅ Usually | Possibly |
| Has an effect direction (increase/decrease, positive/negative) | ✅ | ✅ |
| Can be verified quantitatively from the data | ✅ | ✅ |
| Appears in the central Results sections | ✅ | ✅ |
| Appears in the Introduction/Discussion | Rarely | Occasionally |

### 8.3 Negative Findings Are Equally Important

Null results in the paper must also be extracted as claims:

> "No significant difference was observed in genus-level beta diversity between groups"

If reproduction yields a significant difference → this is an important inconsistency signal and must be highlighted in red in the report.

### 8.4 Extraction Format

```markdown
## CORE CLAIMS

### CC1: [Short title]
- **Statement**: [Original sentence from the paper or concise paraphrase]
- **Type**: CORE
- **Statistical evidence**: [Statistical method, P value, effect size]
- **Direction**: [Effect direction]
- **Related figures**: [Figure X, Table Y]
- **Verification dimensions**: [Canonical step(s) that must be verified]

## SUPPORTING OBSERVATIONS

### SO1: [Short title]
- **Statement**: [Original sentence from the paper or concise paraphrase]
- **Type**: SUPPORTING
- **Statistical evidence**: [Statistical method]
- **Direction**: [Effect direction]
- **Related figures**: [Figure X]
- **Verification dimensions**: [Step(s) that must be verified]
```

### 8.5 Quantity

Set no upper limit. Extract every claim present. A typical microbiome paper usually has 5–15 CORE claims and several SUPPORTING observations.

---

## 9. Handling Supplementary Materials

### 9.1 Default Behavior

Skip supplementary materials. However, during the first-pass structural scan, detect references in the main text to supplementary content (such as "Supplementary Table S1" or "Figure S3") and notify the user in the output:

```markdown
## Supplementary Materials Detected

The paper references the following supplementary content:
- Supplementary Table S1: Sample metadata
- Supplementary Table S3: Full differential abundance results
- Figure S1-S5: Additional analyses

If any of these contain workflow-relevant information (tool parameters, 
database versions, analysis methods), consider providing the supplementary 
PDF for a more complete extraction.
```

### 9.2 After the User Provides Supplementary Materials

- **Non-conflicting parameter additions** (for example, a parameter absent from the main text appears in the supplement) → merge directly without asking
- **Conflicting critical steps** (for example, the main text says MetaPhlAn 4 while the supplement says Kraken2) → AI recommendation + user confirmation
- **New steps introduced by the supplement** (for example, functional analysis absent from the main text appears in the supplement) → add directly to the workflow

---

## 10. Level 3 Decision Queue

Collect questions requiring human decisions during extraction and write them to `level3_queue.md`.

### 10.1 Trigger Conditions

- A step has LOW confidence
- Methods/Results tool conflict (data-processing stage)
- A choice among multiple tools cannot be resolved
- Supplementary materials conflict with the main text
- A tool is missing at the data-processing stage (the paper mentions the step, but the AI cannot determine which tool it maps to)

### 10.2 Output Format

Follow the interactive format in `level3-decisions.md`. Every question must include an AI-recommended answer.

---

## 12. Design Rules

- module-protocol.md — sub-skill data protocol, workdir schema, and return format
- level3-decisions.md — Level 3 decision-interaction format

## Configuration File References

- pool.yaml — tool-version pool, canonical-step definitions, tool_metadata
- databases.yaml — reference-database path configuration

---

## extract_auto Return Protocol

Return this concise JSON only when `action=extract_auto` (for parsing by batch-surveyor). `action=extract` returns the standard SUB_SKILL_PROTOCOL.md format.

```json
{
  "paper_meta": {
    "paper_id": "smith_2023", "pmid": "PMC12345678",
    "title": "Gut microbiome alterations in MDD",
    "doi": "10.1038/s41586-023-xxxxx", "year": 2023, "journal": "Nature",
    "host": "human", "data_type": "SMG", "sample_count_reported": 180,
    "sequencing_platform": "Illumina NovaSeq 6000", "paired_end": true,
    "bioproject_accession": "PRJNA123456", "accession_type": "BioProject",
    "accession_url": "https://www.ncbi.nlm.nih.gov/bioproject/PRJNA123456"
  },
  "workflow": {
    "total_steps": 7,
    "summary": "QC(fastp)→Taxonomy(MetaPhlAn4)→Alpha→Beta→Diff(MaAsLin2)",
    "has_diff_abundance": true, "has_ml": false, "has_functional": true
  },
  "assessment": {
    "specification_tier": "MOSTLY_SPECIFIED",
    "gap_profile": "C:0 M:2(host_removal tool unnamed,MetaPhlAn unversioned) m:1(filtering params missing) / 7 steps",
    "tools_profile": "total:7 versioned:4 unversioned:3",
    "databases_profile": "total:2 versioned:1 unversioned:1",
    "clarity_profile": "A:2 B:3 C:1 D:1 F:0 / 7 steps",
    "tier_justification": "0 critical + 2 moderate → MOSTLY_SPECIFIED"
  },
  "data": {
    "summary": "PRJNA123456 | BioProject | 180 runs Illumina NovaSeq PE150",
    "github_found": false, "github_url": ""
  },
  "claims": {
    "summary": "7 claims (2 CORE + 5 SUPPORTING)"
  },
  "level3": {
    "profile": "tool_choice:0 version:2 params:1 / 7 steps",
    "questions_summary": "Q1: fastp version not specified | Q2: mOTU DB version not specified"
  },
  "reproducibility_verdict": "Data (PRJNA) and tools mostly complete, 2 missing versions, full reproduction feasible",
  "status": "ok", "error": null
}
```

Field descriptions:

| Field | Source | Description |
|-------|--------|-------------|
| `paper_meta.*` | Main-text extraction + filename | Extract host from the Methods sample description; use NONE rather than NOT_FOUND for accession_type |
| `workflow.*` | step_details.yaml | Textual summary of the analysis pipeline |
| `assessment.*` | methods_completeness.md | Express all counts as densities/descriptions with the total number of steps as denominator |
| `data.*` | Data Availability section | One-sentence description of data availability |
| `claims.*` | claims.md | Textual claim count |
| `level3.*` | level3_queue.md | Level 3 density description |
| `reproducibility_verdict` | AI synthesis | One English sentence summarizing reproducibility |
| `status` / `error` | Overall | ok, or error + error type |
