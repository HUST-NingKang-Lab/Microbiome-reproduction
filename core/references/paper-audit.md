# paper-audit

## Contents

- Responsibilities
- Trigger Conditions
- Timing
- Inputs
- Outputs
- 1. How to Read the PDF
- 2. Conceptual Audit (Novelty Assessment)
- 1. Novelty Assessment
- 3. Dry Lab Audit
- 2. Dry Lab Audit
- 4. Wet Lab Audit
- 3. Wet Lab Audit
- 5. Data Forensics Audit
- 4. Data Forensics Audit
- 6. Overall Risk Rating
- 7. Return Protocol

## Responsibilities

Conduct a comprehensive critical review of the original paper and assess its academic quality and credibility. This does not evaluate reproduction results (which is the responsibility of report-analyzer); it audits the paper itself.

Four dimensions:
- **Conceptual audit**: How novel is the paper? What is its relationship to the existing literature?
- **Dry-lab audit**: Are the bioinformatics and statistical methods correct?
- **Wet-lab audit**: Are the experimental images credible? Are there signs of manipulation or reuse?
- **Source-data numerical audit**: Do numeric values in source-data files show structural anomalies? **Check only impossible phenomena that remain unexplained after accounting for how the data were generated; do not inspect superficial digit patterns (first decimal digit, terminal digits, etc.) in isolation, to avoid false positives.**

Audit the four dimensions independently, then aggregate them into one overall risk rating.

**Not triggered by default.** Start only when the user explicitly requests it (for example, "review," "audit," or "critique"). After completion, produce an independent audit report that does not affect the reproduction pipeline.

---

## Trigger Conditions

```
User says "review" / "audit" / "review this paper" / "critique" / etc.
  → Main skill invokes paper-audit

All other cases → skip; do not trigger automatically
```

## Timing

Run after workflow-extractor completes (the interpretation results in `01_interpretation/` are required), either in parallel with or independently of the reproduction pipeline.

---

## Inputs

- `workdir` — Read `paper_meta.yaml`, `01_interpretation/claims.md`, and `01_interpretation/step_details.yaml`
- `pdf_path` — Obtain the original paper's PDF path from `paper_meta.yaml`

## Outputs

```
03_audit_report/
├── audit_report.md            # Human-readable audit report
└── audit_status.yaml          # Machine-readable state
```

---

## 1. How to Read the PDF

**paper-audit reads the PDF directly with the Read tool (multimodal); it does not use OCR.**

Difference from workflow-extractor:

| | workflow-extractor | paper-audit |
|---|---|---|
| **Primary concern** | Textual content (Methods, parameters, numbers) | Visual content (plots, gel images, distributions) |
| **Reading tool** | OCR / PDF text extraction | Multimodal Read |
| **Precision requirement** | Exact tool names and version numbers | Visual judgment (shapes, colors, bands) |

Multimodal Read lets the AI directly "see" plots, judge whether bands are anomalous, detect image-editing traces, and recognize reused images. OCR output is completely useless for this visual information.

**Reading strategy**:
1. First read the title, abstract, and Methods structure → understand the paper as a whole
2. Navigate to every page containing a figure and use Read to examine each main figure (Figures in the main text, excluding Supplementary figures)
3. Use each figure legend to understand what the figure is intended to show, then inspect the visual content carefully

---

## 2. Conceptual Audit (Novelty Assessment)

### 2.1 Objective

Assess the novelty of the paper's research concept—what is its relationship to the existing literature?

### 2.2 Search Strategy

Conduct multiple rounds of in-depth searching through web search. The AI reads each result, extracts its central idea, and compares conceptual similarity.

**Search 1: Method + disease combination**
```
web search: "<core_analysis_method> <disease/phenotype> microbiome"
```
Find papers that use similar methods to study similar questions.

**Search 2: Disease + data type**
```
web search: "<disease_name> <16S/SMG> gut microbiome analysis"
```
Understand standard analytical paths in this field and determine whether this paper merely applies a standard pipeline without meaningful adaptation.

**Search 3: Author history**
```
web search: "<first_author> <corresponding_author> microbiome"
```
Check whether the authors have repeatedly published papers built around the same idea (self-duplication/salami slicing).

**Search 4: Critical literature**
```
web search: "<key_part_of_paper_title> critique OR comment OR concern OR retract"
```
Search for existing academic criticism or retraction records.

**Search 5: Supplementary search (AI decides autonomously whether it is needed)**
```
web search: "<core_scientific_question> <data_type> novel approach"
web search: "<BioProject accession> publication"
```
Based on the results of the first four rounds, the AI decides whether deeper searching is necessary. Stop once enough evidence has been found to assess similarity.

### 2.3 Similarity Assessment

The AI reads the abstracts and Methods of each relevant paper found and compares them conceptually with the target paper. Comparison dimensions:

| Dimension | Description |
|-----------|-------------|
| Research question | Do the papers ask the same biological question? |
| Analysis-method chain | Is the overall analysis workflow identical or highly similar? |
| Data type | Do they use the same data type (16S/SMG/multi_omics)? |
| Study design | Is the cohort design the same (case-control/longitudinal/multi-cohort)? |
| Direction of conclusions | Are the core findings consistent? |

**Assessment levels**:

| Level | Meaning | Criteria |
|-------|---------|----------|
| **Novel** | No highly similar paper found | The combination of concept and methods has no direct counterpart in the existing literature |
| **Replication** | Similar concept + similar data | The method chain and research question are similar, but the data source differs (a different cohort/region/population)—a reasonable and valuable validation study |
| **Extension** | Adds a new dimension to an existing concept | The core method is the same, but a new data type (e.g., 16S → multi_omics), a new analysis dimension (e.g., longitudinal follow-up), or a new biological level is added |
| **Near-duplicate** | Highly similar to a paper previously published by the authors or others | Methods, question, data, and conclusions are all highly similar—possibly self-duplicate publication or a lack of incremental contribution |

### 2.4 Output Format

Conceptual-audit section of the audit report:

```markdown
## 1. Novelty Assessment

**Overall**: Replication

### Search Summary
| Round | Query | Results | Relevant |
|-------|-------|---------|----------|
| 1 | "<method> <disease> microbiome" | 45 | 3 |
| 2 | "<disease> 16S gut microbiome" | 67 | 5 |
| 3 | "<authors> microbiome" | 12 | 2 |
| 4 | critique/comment search | 3 | 0 |

### Similar Papers

| PMID/DOI | Title | Similarity | Key Difference |
|----------|-------|-----------|---------------|
| PMID:12345 | ... | High | Same method, different cohort |
| PMID:67890 | ... | Medium | Same disease, different data type |

### AI Analysis

[AI's overall judgment of where this paper sits in the field, explaining its essential difference from the most similar paper]
```

---

## 3. Dry Lab Audit

### 3.1 Objective

Assess whether the paper's bioinformatics and statistical methods are correct, complete, and rigorous.

### 3.2 Audit Dimensions

#### A. Methodological Soundness (Hard Errors — Methods that can be judged objectively incorrect or unreasonable)

**1. Appropriateness of method selection**
- Is the tool/method appropriate for the data type?
  - LEfSe/ANCOM applied to compositional data → reasonable
  - Ordinary t-test/Wilcoxon applied to compositional data without any transformation → unreasonable
  - PICRUSt2 used to predict function from 16S data → reasonable, but not equivalent to direct measurement
  - Direct KEGG annotation of 16S data → unreasonable (16S does not contain functional genes)
- Is the taxonomic-annotation method correct?
  - 16S: DADA2/UNOISE → ASV, or UPARSE → OTU
  - SMG: MetaPhlAn/Kraken2/mOTUs, etc.

**2. Statistical rigor**
- Is multiple-testing correction reported?
  - Differential analysis with no mention of FDR/Bonferroni/BH correction → hard error
  - Only "P<0.05" with no correction of any kind → hard error
- Is the statistical test reported?
  - "significant differences were observed" without stating which test was used → critical information missing
- Are necessary covariates omitted?
  - Clear batch effects with no batch correction → methodological flaw
  - Case-control design without adjustment for age/sex → methodological flaw

**3. Software/database versions**
- Had the tool been retired or was it known to have a serious bug by the publication date?
- Is the database version seriously outdated?
  - Use of Greengenes 13.8 in 2024 → red flag (retired for years)
  - Use of SILVA 123 in 2024 → red flag (retired)

**4. Workflow logic**
- Is the order of steps reasonable?
  - Differential analysis before filtering low-abundance features → incorrect order
  - Performing all analyses without filtering low-abundance features → methodological flaw
- Are required steps missing?
  - SMG data with no host removal → missing step (unless explicitly justified)
  - Longitudinal data analyzed without a paired test → incorrect method selection
- Are inferential steps reasonable?
  - If the paper performs an analysis that is not mentioned in Methods, mark it as inferred but do not penalize it

#### B. Reporting Integrity (Red Flags — Not necessarily errors, but noteworthy selective-reporting choices)

**1. p-value distribution**
- p-values cluster just below 0.05 (many values from 0.04–0.049) → red flag
- A regular pattern with many p-values equal to 0.049 → possible p-hacking

**2. Missing effect sizes**
- Reports only p-values and no effect sizes at all (logFC/Cohen's d/η²) → red flag
- Direction or magnitude of effect sizes does not correspond to p-values → red flag

**3. Selective reporting**
- Shows only significant results and omits nonsignificant ones → red flag
- Among multiple metrics, presents only the significant ones → red flag
- Methods lists many analyses, but Results presents only the successful ones → red flag

**4. Inconsistency between statistical methods and results**
- Methods says FDR correction was used, but Results contains p-values clustered near 0.04 and no adj.P → inconsistent information
- Methods says a nonparametric test was used, but reports mean±SD → mismatch between method and reporting format

### 3.3 Output Format

```markdown
## 2. Dry Lab Audit

### Methodological Soundness

| # | Step | Issue | Severity | Detail |
|---|------|-------|----------|--------|
| E1 | diff_abundance | No multiple testing correction | CRITICAL | Paper reports "P<0.05" without FDR/Bonferroni |
| E2 | taxonomic_profiling | Outdated database | MODERATE | Uses Greengenes 13.8 (retired since 2022) |

### Reporting Integrity

| # | Signal | Detail |
|---|--------|--------|
| R1 | Effect size missing | All differential abundance results report only P values, no logFC |
| R2 | Selective reporting | 5 diversity indexes mentioned in Methods, only Shannon shown in Results |

### AI Assessment

[AI's integrated assessment of overall methodological rigor and reporting completeness]
```

---

## 4. Wet Lab Audit

### 4.1 Objective

Determine the authenticity, consistency, and plausibility of the experimental images by inspecting them directly in the paper.

Audit only main figures in the paper's main text, not supplementary materials (unless the user provides a supplementary PDF).

### 4.2 Audit Method

**Use the Read tool (multimodal) to inspect each PDF page containing figures.**

Reading workflow:
```
1. Obtain pdf_path from paper_meta.yaml
2. Read the PDF page by page and locate every Figure
3. For each Figure:
   a. Identify the figure type (bar plot/scatter plot/PCoA/electrophoresis gel/microscopy image/heatmap/Western blot/other)
   b. Read the legend to understand what the figure is intended to show
   c. Carefully inspect the visual content using the dimensions below
   d. Record findings
```

### 4.3 Inspection Dimensions

#### A. Image Integrity (Critical — Findings That May Undermine the Paper's Credibility)

**1. Image duplication/reuse**
- The same image appears in different Figures but is labeled as a different experiment → Critical
- Different regions within the same image are highly similar (including after flipping/rotation) → Critical
- Bands in a gel image show anomalous repeated patterns → Critical

**2. Signs of splicing/manipulation**
- Gel-band boundaries show clear discontinuities or splicing traces → Critical
- Background changes abruptly between regions (inconsistent brightness/granularity) → Critical
- Data points/bands have clear pasted edges against the background → Critical
- Visible image-editing traces (blurred edges, clone-stamp artifacts) → Critical

**3. Contradiction between data and description**
- Text/legend says A > B, but the figure shows B > A → Critical
- Statistical-significance annotation clearly contradicts the visible data (marked "***" but data points overlap completely) → Critical
- Values in the figure do not match values cited in the text → Critical

**4. Numerical plausibility**
- Relative abundance exceeds 100% or is negative → Critical
- Axis tick marks are clearly unreasonable (jumps or unequal spacing without explanation) → Critical
- Values are biologically impossible (for example, abundance of a particular genus in the human gut = 98%) → Critical

#### B. Presentation Quality (Advisory — Worth Noting but Not Evidence of Fabrication)

**1. Error bars/SD/SE**
- Error bars are extremely large (several times the mean) → very high data variability
- Error bars are extremely small (almost invisible) → SE may have been used instead of SD, or the data may be unusually concentrated
- Some groups have error bars while others do not → incomplete reporting

**2. Statistical annotation**
- Significance marks (*, **, ***) do not match the visible trend → minor labeling error
- Significance is marked, but the groups being compared are not identified → missing information

**3. Image-quality issues**
- Image resolution is too low to distinguish critical details
- Color choices make the data difficult to interpret (for example, red-green contrast that is not colorblind-friendly)
- Axis labels are missing or unclear

### 4.4 Figure-Type-Specific Checks

| Figure Type | Specific Checks |
|-------------|-----------------|
| **Bar/scatter plot** | Whether every point is visible (points should not be hidden), whether the distribution is plausible, error-bar length |
| **PCoA/NMDS** | Whether points cluster conspicuously (possibly manually altered), whether axis percentages are plausible |
| **Electrophoresis gel** | Whether bands appear continuous and natural, whether Marker and samples are on the same gel, background consistency |
| **Microscopy/FISH/HE** | Whether regions are reused, whether fluorescence channels have been merged anomalously |
| **Western blot** | Whether band shapes appear natural (abnormally rectangular bands = possible pasting), whether background is uniform |
| **Heatmap** | Whether blocks are anomalously regular (possibly manually altered), whether the color scale is appropriate |

### 4.5 Output Format

```markdown
## 3. Wet Lab Audit

### Summary
- Total figures examined: 6
- Critical findings: 0
- Advisory findings: 2

### Figure-by-Figure

#### Fig 1: [Figure-legend text]

**Type**: Bar chart
**Assessment**: No critical issues found.

**Advisory**: Error bars extremely small across all groups —
  possibly SE used instead of SD, not stated in figure legend.

#### Fig 3: [Figure-legend text]

**Type**: Electrophoresis gel image
**Assessment**: ⚠️ CRITICAL

**Critical findings**:
- Lane 3 and Lane 7 show identical band patterns (possible band reuse)
- Background texture changes abruptly between Lane 4 and Lane 5

### AI Assessment

[AI's integrated assessment of overall image quality and credibility]
```

---

## 5. Data Forensics Audit

### 5.1 Objective and Core Principle

Audit the plausibility of the numeric values themselves in source-data files—detect every possible numerical anomaly pattern, then have the AI evaluate each one according to how the data were actually generated.

**Core workflow**:

```
Detect all numeric patterns → AI analyzes how the data were generated → classify each signal:
  ├─ CONFIRMED:    The data-generation mechanism cannot explain this pattern → genuine anomalous finding
  ├─ EXPLAINED:    The data-generation mechanism fully explains it → record the explanation and exclude it
  └─ INCONCLUSIVE: Cannot determine → flag for manual review or request raw data
```

**Key principle**:

> **Do not presume that any numerical pattern is a "false positive." First understand how the data were generated, then determine whether that pattern is genuinely impossible in this specific context. The same pattern may be a reasonable technical artifact in one context and evidence of fabrication in another.**

### 5.2 Workflow

#### Stage 1: Identify the Data-Generation Context

Before inspecting the source-data files, answer the following questions for each data table:

| Question | Information Source |
|----------|--------------------|
| Which instrument/software generated these data? | Paper's Methods section |
| Are the values direct measurements or calculated values? | Structure and precision of the source data |
| If calculated, what was the calculation? | Paper's Methods + known standard analysis workflows |
| If derived from image analysis, which function in which software was used? | Paper's Methods |
| What is the physically/biologically plausible range? | Instrument specifications + domain knowledge |
| What is the typical level of variation (CV) for this data type? | Published experiments of the same type |

#### Stage 2: Run All Checks

Run **all** of the following checks on every data table, without applying any a priori filter:

**Check S1: Digit-Level Patterns**

| Item | Method | Output |
|------|--------|--------|
| Leading-significant-digit distribution | Benford's Law (MAD) | MAD value and degree of deviation |
| Terminal decimal-digit distribution | Chi² uniformity test | Frequency of each digit |
| First digit after the decimal point | Per-position frequency count | Frequency of each digit |
| Enrichment of terminal two-digit combinations | 100-bin frequency count | Combinations significantly deviating from the expected 1% |
| Consistency of decimal precision | Count decimal places value by value | Range of decimal places and proportion at each precision |
| Frequency of integer/round-ten/round-hundred values | Count | Proportion of values that are integers/multiples of ten |
| Exact repetition count for specific values | Global deduplication with a hash table | List of nonzero values appearing ≥3 times |
| Exact repetition across columns/conditions | Cross-column hash table | List of the same values appearing in different columns/conditions |

**Check S2: Structure-Level Patterns**

| Item | Method | Output |
|------|--------|--------|
| Dataset identity | Value-by-value Pearson r + KS test | Correlation matrix across datasets |
| Plausibility of value ranges | Physical/biological constraint checks | Negative and out-of-range values |
| Missing-data patterns | Per-column missingness + Pearson r with column position | Features of systematic missingness |
| Zero-value distribution | Per-column zero counts | Columns in which zeros are concentrated |
| Sample-size consistency | Variation in n across columns | Columns with substantially different n values |
| Distribution shape | Skewness, kurtosis, multimodality detection | Skewness/kurtosis/number of modes per column |
| Mean–median deviation | Mean/Median ratio | Columns that deviate substantially from 1.0 |

**Check S3: Cross-Experiment/Cross-Condition Patterns**

| Item | Method | Output |
|------|--------|--------|
| Consistency of CV across experiments | Calculate CV by Experiment block | CV ratios across experiments |
| Directionality across conditions | Check numerical direction for inhibitor/agonist conditions | Directional contradictions |
| CV of technical replicates | CV for each group of 3 technical replicates | CV distribution |
| Distribution similarity across independent experiments | Pairwise KS tests | Experiment pairs that are overly similar |
| Instrument-scale consistency across experiments | Compare distance/time step sizes | Step-size CV |

#### Stage 3: AI Classifies Every Signal

For every signal produced in Stage 2, the AI must apply the following decision logic:

```
For each detected signal:

  Step 1 — Determine the data type:
    The value comes from:
      [T1] Direct instrument reading (NTA, grayscale value)
      [T2] Mathematical operation on instrument readings (BRET ratio, SRF-RE, fold change)
      [T3] Quantification by image-analysis software (ImageJ Total Area/Count/Average Size)
      [T4] Normalized value (%, fold vs control)
      [T5] Manual/software count (tube formation, puncta)
      [T6] Raw continuous measurement (ELISA RLU, direct weighing)

  Step 2 — Analyze the generation mechanism:
    How are values of this data type produced? What physical/mathematical constraints apply?
    
    Example, T2 (BRET ratio):
      - Produced by dividing Em530 / Em475 → long decimals are inevitable
      - BRET ratio falls in the 0.48–0.61 range → values concentrate in a specific interval
      - This range is determined by the sensor's physical properties, not manual selection
    
    Example, T3 (ImageJ Total Area):
      - Produced by N_pixels × calibration_factor → values are discrete (integer pixels × a constant)
      - Different cells can have the same total pixel count → repeated Total Area values are possible
      - But Count, Average Size, and %Area should differ → these can serve as discriminators

  Step 3 — Classify:
    
    → CONFIRMED (genuine anomaly):
       The pattern cannot be reasonably explained by the data-generation mechanism.
       Example: two NTA distributions claimed to come from different samples are identical in every bin (r=1.0)
       Rationale: different sample sources + different isolation methods → cannot yield identical particle-size distributions
    
    → EXPLAINED (technically explained):
       The pattern is fully explained by the data-generation mechanism.
       Example: BRET ratio first decimal digit is predominantly 5
       Rationale: BRET ratio = Em530/Em475; G13-CASE sensor baseline ≈ 0.54–0.58
                  Within this narrow range, the first decimal digit must be 5 or 6
                  33/36 values beginning with 5 result from the sensor's physical properties
       Write an exclusion record: explainer = "BRET ratio physical range", confidence = "high"
    
    → INCONCLUSIVE (cannot determine):
       Available information cannot establish whether the data-generation mechanism explains the pattern.
       Example: exact cross-column Total Area repetitions in Fig 1b
       Rationale: pixel quantization can in principle produce repeated values, but 6 values each appear 4 times
                  The raw ImageJ CSV must be checked to determine whether Count/Average Size and other parameters differ
       Recommended action: request_raw_csv

  Step 4 — If EXPLAINED, also perform reverse validation:
    Check whether any evidence contradicts the explanation.
    
    Example: if repeated Total Area values are explained by "pixel quantization + different Count/Average Size,"
    verify whether Count/Average Size are present in the current source data. If absent →
    the explanation is technically plausible but cannot be verified in the current dataset → downgrade to INCONCLUSIVE
```

### 5.3 Output Format

```markdown
## 4. Data Forensics Audit

### 4.1 Summary
- Datasets examined: 27 sheets across 12 Excel files
- Total signals detected: 47
- CONFIRMED anomalies: N
- EXPLAINED (excluded): M
- INCONCLUSIVE (needs raw data): K

### 4.2 CONFIRMED Anomalies

#### DF-C1 [CONFIRMED]: Two NTA Datasets Are Identical
- **Location**: Ext Data Fig.4i vs Ext Data Fig.10c
- **Signal**: Pearson r=1.0000, KS p=1.0000; values in every bin match exactly
- **Data type**: T1 (direct instrument reading—NTA)
- **Why CONFIRMED**:
  - Claimed sources: Fig.4i = U87 cell culture retractosomes,
    Fig.10c = U87 xenograft tumor small EVs
  - Different sources + different isolation methods → impossible to produce
    identical particle size distributions
  - No known technical mechanism can produce this identity
- **Severity**: DEFINITIVE

### 4.3 EXPLAINED (Excluded from Findings)

The following signals were detected but excluded after the AI analyzed the data-generation mechanisms. Each signal includes an exclusion rationale and confidence level.

#### DF-E1: 91.7% of First Decimal Digits in Fig 5b BRET Ratios Are "5"
- **Signal**: 33/36 BRET values have first decimal digit = 5
- **Data type**: T2 (ratio of instrument readings)
- **AI analysis**:
  - BRET = Em530nm/Em475nm; G13-CASE sensor baseline ≈ 0.54–0.58
  - The sensor cited by the paper (Schihada 2021, Sci Signal) reports a G13-CASE
    baseline BRET of approximately 0.55–0.60 in HEK293 cells
  - Within this narrow range, the first decimal digit must predominantly be 5 (range 0.50–0.59)
  - 4 appears once (0.484): corresponds to lower BRET after Migs activation (G13 recruitment)
  - 6 appears twice (0.605–0.606): corresponds to antagonistic recovery with Migs+DHM
  - All values are within the sensor's operating range (0.48–0.61)
- **Excluded because**: BRET ratio constrained by sensor biophysics;
  digit concentration is a mathematical necessity, not data manipulation
- **Confidence**: HIGH

#### DF-E2: Zeros in Fig 2c/2f Concentrate in Specific Groups
- **Signal**: GPR64 29/48 (60%) zeros, AT1R 22/53 (42%) zeros,
  ΔPLL 7/53 (13%) zeros, CTF 14/57 (25%) zeros
- **Data type**: T3 (ImageJ Analyze Particles—Total Area)
- **AI analysis**:
  - ImageJ Analyze Particles outputs Total Area = 0 when no particles are detected
  - GPR64 and AT1R both lack a PLL domain—the paper's central claim is precisely that the PLL domain is required to induce migrasome formation
  - Zeros concentrate in experimental groups expected not to produce migrasomes, consistent with the biological hypothesis
  - WT (with PLL domain) zeros = 0/54
- **Excluded because**: Zero is the correct software output when no
  particles are detected; concentration in expected groups confirms
  biological hypothesis rather than indicating data issues
- **Confidence**: HIGH

#### DF-E3: Exact Cross-Column Total Area Repetitions in Fig 1b
- **Signal**: 6 values (12.869, 23.761, 6.319, 2.951, 18.987, 9.810)
  each appear ≥4 times across different GPCR columns
- **Data type**: T3 (ImageJ Analyze Particles—Total Area)
- **AI analysis**:
  - Total Area = N_pixels × (μm/pixel)²; pixel count is a discrete integer
  - Discrete pixel counts mean that the possible Total Area values are discrete rather than truly continuous
  - Different cells can happen to have the same total pixel count (especially when particle counts are low)
  - The authors responded that Count, Average Size, %Area, and Perimeter differ among repeated Total Area values
  - However, the current source data contain only Total Area, so this cannot be independently verified
- **Excluded because**: Pixel quantization can produce identical Total
  Area from different cell images—this is a known feature of ImageJ's
  discrete pixel counting, not necessarily data duplication
- **Confidence**: MEDIUM (needs raw ImageJ CSV with full 5-parameter output to fully exclude)
- **If verification fails** (Count/Average Size also identical):
  upgrade to CONFIRMED

#### DF-E4: Repeated Integer Values in Fig 5a Line Scan
- **Signal**: Integer 10 appears 11 times, 11 appears 9 times, and 12 appears 5 times
- **Data type**: T1 (direct instrument reading—microscopy grayscale value)
- **AI analysis**:
  - ImageJ Plot Profile outputs the grayscale value of every pixel along a line segment
  - Pixel grayscale values in background regions (outside cells) are uniform (typically 8–18)
  - All repeated integer values fall within the background range of 8–18
  - Identical grayscale values come from different physical coordinates in the image, not data reuse
- **Excluded because**: Uniform background pixels produce identical
  grayscale values in ImageJ line scans—this is inherent to the
  measurement method
- **Confidence**: HIGH

#### DF-E5: Mixed 11–12 Decimal Places in Fig 5b–5e
- **Signal**: All 198 values have ≥10 decimal places, with a mix of 11 and 12 decimal places
- **Data type**: T2 (mathematical operation on instrument readings)
- **AI analysis**:
  - BRET = mean(Em530_i/Em475_i); each cycle divides two large integers
  - SRF-RE = Firefly/Renilla, also a division
  - Division produces nonterminating/long decimals; averaging 3 cycles further increases precision
  - Decimal precision varies because each cycle has different raw numerator and denominator values
- **Excluded because**: Division of instrument readings naturally
  produces long decimals; mixed precision is expected when inputs vary
- **Confidence**: HIGH

#### DF-E6: Enrichment of Terminal "54" in the Fig 3e PTX Column
- **Signal**: "54" appears as the terminal two digits in 6/53 values (11.3%, expected ~1%)
- **Data type**: T3 (ImageJ Analyze Particles—Total Area)
- **AI analysis**:
  - Same principle as DF-E3: Total Area = discrete pixel count × calibration factor
  - Specific pixel counts produce area values ending in specific digits
  - The calibration factor (μm/pixel)² is constant, causing some terminal combinations to occur systematically
- **Excluded because**: Pixel-to-micron conversion with a fixed
  calibration factor creates digit-level structure in the output;
  this is a quantization artifact
- **Confidence**: MEDIUM
- **Note**: If the calibration factor can be confirmed from microscope
  metadata, confidence would be HIGH

### 4.4 INCONCLUSIVE (Requires Raw Data Verification)

#### DF-I1: Cross-Column Total Area Repetitions in Fig 1b—Other ImageJ Parameters Must Be Verified
- **Issue**: Current source data contain only Total Area, so it is impossible to verify whether other parameters differ
- **Required**: Original ImageJ CSV output (including Count, Average Size, %Area, Perimeter)
- **Verification logic**:
  - If Count/Average Size differ among repeated values → EXPLAINED (pixel coincidence)
  - If all 5 parameters are identical → CONFIRMED (data duplication)
```

### 5.4 Classification Summary Table (AI Reference)

The following table summarizes the typical classification tendency for common signals under different data types. **These are guidelines, not rules—each case still requires independent, context-specific AI analysis.**

| Signal | T1 Instrument Reading | T2 Instrument Ratio | T3 ImageJ Quantification | T4 Normalized | T5 Count | T6 Continuous Measurement |
|--------|:---------------------:|:-------------------:|:------------------------:|:-------------:|:--------:|:-------------------------:|
| Concentrated first decimal digit | → Check the range | → Normal for an extremely narrow range | → Quantization effect | → No need to investigate | → No need to investigate | → Investigate |
| Enriched terminal two digits | → Quantization effect | → Division effect | → Calibration-factor effect | → No need to investigate | → No need to investigate | → Investigate |
| Exact repeated values | → Possible when discrete | → Possible for an extremely narrow range | → Explainable by discrete pixels | → 1.0/100% is normal | → Normal within a narrow range | → Investigate |
| Concentrated zero values | → Normal when there is no signal | → N/A | → Normal when no particles are detected | → N/A | → Possibly normal | → Investigate |
| Long decimals | → Instrument precision | → Inevitable from division | → Conversion artifact | → Calculation artifact | → N/A | → Instrument precision |
| Large cross-experiment CV differences | → Investigate | → Investigate | → Investigate | → Investigate | → Investigate | → Investigate |
| Identical datasets (r=1.0) | → **CONFIRMED** | → N/A | → **CONFIRMED** | → N/A | → N/A | → **CONFIRMED** |

### 5.5 Return-Protocol Extension

In the paper-audit return JSON:

```json
{
  "data_forensics": {
    "datasets_examined": 27,
    "signals_detected": 47,
    "confirmed": [
      {
        "id": "DF-C1",
        "severity": "DEFINITIVE",
        "location": "Ext Data Fig.4i vs Fig.10c",
        "signal": "Two NTA datasets are identical (r=1.0, KS p=1.0)",
        "data_type": "T1",
        "ai_analysis": "Different sample sources + different isolation methods → impossible to produce identical size distributions",
        "confidence": "HIGH"
      }
    ],
    "explained": [
      {
        "id": "DF-E1",
        "signal": "BRET first decimal 91.7% = 5",
        "data_type": "T2",
        "explanation": "G13-CASE baseline BRET 0.54-0.58 constrains first decimal to 5",
        "confidence": "HIGH"
      }
    ],
    "inconclusive": [
      {
        "id": "DF-I1",
        "signal": "Cross-column identical Total Area values",
        "needs": "Original ImageJ CSV with all 5 parameters",
        "verification_logic": "If Count/Average Size differ → EXPLAINED; if identical → CONFIRMED"
      }
    ],
    "overall_integrity": "SEVERE_CONCERN"
  }
}
```

---

## 6. Overall Risk Rating

### 6.1 Aggregation Rules

Rate the four dimensions independently, then aggregate them into overall_risk.

**Ratings for each dimension**:

| Level | Conceptual Audit | Dry Lab Audit | Wet Lab Audit | Source-Data Audit |
|-------|------------------|---------------|---------------|-------------------|
| LOW | Novel/Extension | No hard errors; 0–1 red flag | No Critical findings | No DEFINITIVE/STRONG findings |
| MEDIUM | Replication | 1–3 MODERATE hard errors + a small number of red flags | 0 Critical findings + a small number of Advisory findings | 1–2 STRONG findings, no DEFINITIVE |
| HIGH | Near-duplicate | 1+ CRITICAL hard error | 1+ Critical finding | 1+ DEFINITIVE, or ≥3 STRONG |
| N/A | — | Pure wet-lab/clinical paper (no dry lab) | Purely computational paper (no wet lab) | No source-data files available for audit |

**Aggregation rules**:

```
Take the highest (most severe) of the four dimension ratings:

  LOW + LOW + LOW + LOW    → LOW
  LOW + MEDIUM + LOW + LOW → MEDIUM
  LOW + HIGH + LOW + LOW   → HIGH
  HIGH + HIGH + HIGH + HIGH → CRITICAL

Special cases:

  One CRITICAL dimension + any other dimension ≥ MEDIUM → CRITICAL
  Two HIGH dimensions                                    → CRITICAL
  DEFINITIVE finding in source-data audit + any other dimension ≥ MEDIUM → CRITICAL

  Only one dimension has a result (all others N/A) → that dimension's level is overall_risk
```

### 6.2 Classification Examples

| Concept | Dry Lab | Wet Lab | Source Data | Overall |
|---------|---------|---------|-------------|---------|
| Novel (LOW) | No hard errors (LOW) | No issues (LOW) | No findings (LOW) | **LOW** |
| Replication (MEDIUM) | Outdated database (MEDIUM) | N/A | N/A | **MEDIUM** |
| Near-duplicate (HIGH) | No correction (CRITICAL) | N/A | N/A | **CRITICAL** |
| Novel (LOW) | Missing correction (HIGH) | Band reuse (HIGH) | N/A | **CRITICAL** |
| Novel (LOW) | No hard errors (LOW) | N/A | DEFINITIVE | **CRITICAL** |

---

## 7. Return Protocol

```json
{
  "skill": "paper-audit",
  "status": "ok",
  "data_type": "16S",
  "overall_risk": "MEDIUM",

  "novelty": {
    "level": "Replication",
    "most_similar_paper": "PMID:12345",
    "similarity_summary": "Same method (16S + LEfSe) applied to PD microbiome, different cohort"
  },

  "dry_lab": {
    "hard_errors": [
      {"severity": "MODERATE", "step": "taxonomic_profiling", "issue": "Greengenes 13.8 retired"}
    ],
    "red_flags": [
      {"signal": "effect_size_missing", "detail": "All differential results report only P values"}
    ],
    "overall_soundness": "MODERATE"
  },

  "wet_lab": {
    "figures_examined": 6,
    "critical_findings": [],
    "advisory_findings": [],
    "overall_integrity": "LOW"
  },

  "data_forensics": {
    "datasets_examined": 0,
    "definitive_findings": [],
    "strong_findings": [],
    "deliberately_excluded_signals": [],
    "overall_integrity": "LOW"
  },

  "analysis_dimensions": ["novelty", "dry_lab", "wet_lab", "data_forensics"],
  "na_dimensions": [],
  "next_action": "proceed"
}
```

**Field descriptions**:

| Field | Description |
|-------|-------------|
| `overall_risk` | LOW / MEDIUM / HIGH / CRITICAL |
| `novelty.level` | Novel / Replication / Extension / Near-duplicate |
| `dry_lab.overall_soundness` | LOW / MODERATE / HIGH concern |
| `wet_lab.overall_integrity` | LOW / HIGH concern (whether any Critical finding exists) |
| `analysis_dimensions` | Dimensions actually audited |
| `na_dimensions` | Dimensions not applicable (for example, purely computational paper → wet_lab = N/A) |
