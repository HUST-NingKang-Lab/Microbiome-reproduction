# report-analyzer

## Contents

- Responsibilities
- Inputs
- Outputs
- 1. Claims-validation Logic
- 2. Single-tool Verdict Criteria
- 3. Independent Multi-branch Analysis
- 4. Global Verdict Framework
- 5. Difference Classification
- 6. Report Structure (10 Sections)
- Overall Assessment
- 7. Explanation of AI Verdicts
- 8. Return Protocol
- Design Rules

## Responsibilities

Compare reproduction results against the paper's biological claims and generate a reproduction report. Assess each claim against traceable evidence and identify uncertainty and untestable claims.

## Inputs

- `workdir`: absolute path to the working directory (passed through args)
- Read from workdir:
  - `paper_meta.yaml` → data_type, canonical_steps
  - `01_interpretation/claims.md` → Core Claims + Supporting Observations
  - `01_interpretation/step_details.yaml` → tool information for each step
  - `04_env_check/env_status.yaml` → version-fallback records
  - `06_output/` → all reproduction output files
  - `human_decisions.yaml` → Level 3 decision records
  - `06_output/.checkpoint.json` → execution status
- `pool.yaml` → command_hints.output_per_sample (determines output-file paths)

## Outputs

```
07_report/
└── reproduction_report.md
```

---

## 1. Claims-validation Logic

### 1.0 Mandatory Verbatim Quotation from the Paper

Validation of every claim must quote the paper's original wording **verbatim**; do not paraphrase or generalize it.

```
✅ "Paper: 'Roseburia significantly decreased in MDD (MaAsLin2, FDR<0.01)' (Section 3.2)"
❌ "Paper reported decreased abundance of Roseburia in depression"
```

The comparison table in the report must include these two columns:
- **Paper Original**: the paper's literal result (effect direction, statistic, P value, figure number)
- **Our Reproduction**: the reproduction result

### 1.1 Validation Method

For each claim, the AI locates the corresponding output file from its `Verification dimensions`, extracts the relevant data, and performs an item-by-item comparison.

**Validation workflow**:

```
1. Read the claim: Type, Direction, Statistical evidence, Verification dimensions
2. Locate the output file for the corresponding step:
   - differential_abundance → {tool_tag}/diff_abundance_{tool_tag}.tsv
   - alpha_diversity → {tool_tag}/alpha_diversity_{tool_tag}.tsv
   - beta_diversity → {tool_tag}/bray_curtis_{tool_tag}.tsv
   - functional_profiling → {tool_tag}/pathway_abundance_{tool_tag}.tsv
   - machine_learning → {tool_tag}/ml_results_{tool_tag}.tsv
3. Extract the claim-relevant row/metric from the file
4. Compare effect direction, significance, and effect magnitude
5. Assign a verdict
```

### 1.2 Validation Criteria for Different Claim Types

| Claim Type | What to Compare | Key Metrics |
|------------|-----------------|-------------|
| Differential abundance | Between-group difference for specific taxa | logFC direction, adj.P/FDR |
| Diversity | Alpha/Beta diversity | Significance P value, consistency of direction |
| Functional pathway | Abundance difference for a specific pathway | logFC direction, adj.P |
| Machine learning | Classification/prediction performance | AUC, accuracy |
| Negative finding | "No difference" | Whether reproduction also gives P>0.05 |

### 1.3 Special Handling of Negative Findings

When the paper reports "not significant," only two verdicts are possible:
- Reproduction is also not significant → consistent
- Reproduction is significant → inconsistent

Do not additionally analyze direction or effect magnitude because the paper did not originally claim either one.

---

## 2. Single-tool Verdict Criteria

Assign each claim an independent verdict for each tool:

| Verdict | Criterion |
|---------|-----------|
| **CONFIRMED** | Effect direction is consistent + statistically significant (matching the paper's claim) |
| **TREND** | Effect direction is consistent + does not reach statistical significance |
| **CONTRADICTION** | Effect direction is opposite (regardless of significance) |
| **STRONG_CONTRADICTION** | Effect direction is opposite + statistically significant |

---

## 3. Independent Multi-branch Analysis

### 3.1 Core Principles

- **Evaluate each tool independently**; do not create a blended summary
- **Mark the tool used in the paper** (★), but analyze all tools with equal weight
- When the paper does not specify a tool, analyze every path as an equally independent path

### 3.2 Per-claim Comparison-table Format

```markdown
### CC1: Roseburia abundance significantly decreased in MDD

**Paper claim**: Roseburia significantly decreased in MDD patients (MaAsLin2, FDR < 0.05)
**Paper result**: ↓ logFC=-1.5, adj.P=0.003
**Verification step**: differential_abundance

| Analysis Path | Paper Tool | Paper Result | Repro Direction | Repro logFC | Repro adj.P | Verdict |
|---------------|:----------:|-------------|:---------------:|:-----------:|:-----------:|---------|
| MaAsLin2 | ★ | ↓ P<0.01 | ↓ | -1.2 | 0.01 | CONFIRMED |
| DESeq2 | | ↓ P<0.01 | ↓ | -0.9 | 0.04 | CONFIRMED |
| ANCOM-BC | | ↓ P<0.01 | ↓ | -0.3 | 0.25 | TREND |

**Verdict**: CONFIRMED — 3/3 paths show same direction; primary tool (MaAsLin2) confirmed.
```

---

## 4. Global Verdict Framework

### 4.1 Verdict Criteria

Determine the overall verdict from the performance of all CORE claims:

| Global Verdict | Criterion |
|----------------|-----------|
| **REPRODUCED** | Every CORE claim is CONFIRMED across every analysis path |
| **PARTIALLY_REPRODUCED** | Most CORE claims are CONFIRMED, with some TREND verdicts or isolated CONTRADICTION verdicts |
| **NOT_REPRODUCED** | A critical CORE claim has a CONTRADICTION / STRONG_CONTRADICTION verdict |
| **INCONCLUSIVE** | A critical step failed, leaving insufficient data for a verdict |

### 4.2 SUPPORTING Observations

SUPPORTING claims do not contribute to the global verdict, but validate each one individually and record it in the report.

---

## 5. Difference Classification

When reproduction is inconsistent with the paper, assign one of the following categories:

| Category | Meaning | Trigger Condition |
|----------|---------|-------------------|
| **EXPECTED_DIFFERENCE** | Version/database difference | Tool-version fallback or database retirement (for example, SILVA 123→138) |
| **METHODOLOGICAL_AMBIGUITY** | Unclear parameters | The paper did not provide specific parameters, and the reproduction used defaults or Level 3 decision values |
| **POTENTIAL_DISAGREEMENT** | Genuine contradiction | Tools and parameters match, but the results differ |
| **DATA_INSUFFICIENT** | Insufficient data | An intermediate step failed and output is missing |

---

## 6. Report Structure (10 Sections)

### 1. EXECUTIVE SUMMARY
- Final verdict
- Overview of CORE claims (X/X CONFIRMED)
- Summary of key findings

### 2. STUDY METADATA
- Paper title and PMID
- Data type, sample size, and sequencing platform
- Overview of the canonical workflow

### 3. TOOL COMPARISON
- Tools used by the paper at each step vs tools used in the reproduction

```markdown
| Canonical Step | Paper Tool (Ver) | Our Tool (Ver) | Source | DB (Paper) | DB (Our) |
|---------------|-------------------|----------------|--------|------------|----------|
| quality_control | fastp 0.23.4 | fastp 0.23.4 | EXPLICIT | — | — |
| host_decontamination | Not specified | Bowtie2 2.5.4 | INFERRED | — | GRCh38 |
| taxonomic_profiling_SMG | MetaPhlAn 4.0 | MetaPhlAn 4.0.6 | EXPLICIT | — | mpa_latest |
| differential_abundance | MaAsLin2 | MaAsLin2 1.16.0 | EXPLICIT | — | — |
| | — | DESeq2 1.42.0 | PARALLEL | — | — |
| | — | ANCOM-BC 2.4.0 | PARALLEL | — | — |
```

### 4. ANALYSIS BRANCH MAP
- Complete branch diagram (ASCII tree), annotated with:
  - Single-tool paths
  - Parallel tools (analysis phase)
  - Primary tool used in the paper (★)
  - Branch flow (the downstream tool's `__from_{upstream}` relationship)

### 5. CLAIM-BY-CLAIM VERIFICATION
Detailed validation of every CORE claim and SUPPORTING observation, including:

**CORE claims**:
- Verbatim quotation from the paper
- Original result from the paper
- Per-tool reproduction comparison table
- Single-tool verdict + overall commentary
- Difference classification (if applicable)

**Top 20 comparison** (provide additionally for differential-analysis steps):
- Put features referenced by the paper first
- List the top 20 differential features found in the reproduction (sorted by effect size)
- Mark whether each feature is mentioned in the paper

**SUPPORTING observations**:
- Concise item-by-item validation

### 6. BRANCH CONSISTENCY ANALYSIS
Cross-compare every step that has branches:

```markdown
### differential_abundance — 3 tools consistency

| Metric | Value |
|--------|-------|
| Feature directional agreement | 85% (across maaslin2, deseq2, ancombc) |
| Feature significance agreement | 60% (maaslin2: 45 sig, deseq2: 38 sig, ancombc: 28 sig) |
| Note | ANCOM-BC is conservative — fewer significant features expected |

### machine_learning — 2 tools × 3 inputs = 6 paths

| Input From | Tool | AUC (Paper) | AUC (Repro) | Delta |
|------------|------|:----------:|:-----------:|:-----:|
| maaslin2 | siamcat | 0.85 | 0.82 | -0.03 |
| maaslin2 | rf | 0.83 | 0.80 | -0.03 |
| deseq2 | siamcat | 0.85 | 0.79 | -0.06 |
| deseq2 | rf | 0.83 | 0.77 | -0.06 |
| ancombc | siamcat | 0.85 | 0.81 | -0.04 |
| ancombc | rf | 0.83 | 0.78 | -0.05 |
```

### 7. DIFFERENCE ANALYSIS
Summary of all inconsistencies:
- Group by category
- AI interpretation of possible causes
- Distinguish between possible errors in the paper and possible errors in the reproduction

### 8. EXECUTION LOG
- Execution status and runtime for every script
- Error and retry records
- Version-fallback records (from env-manager warnings)

### 9. LEVEL 3 DECISIONS LOG
```markdown
| ID | Step | Parameter | AI Recommended | User Selected | Rationale |
|----|------|-----------|---------------|---------------|-----------|
| Q1 | diff_abundance | prevalence_filter | 10% | 10% | "gut standard" |
| Q2 | diff_abundance | normalization | CLR | CLR | — |
```

### 10. REPRODUCIBILITY ASSESSMENT

```markdown
## Overall Assessment

**Verdict**: PARTIALLY_REPRODUCED

**Summary**:
- 5/7 CORE claims CONFIRMED
- 1/7 TREND
- 1/7 CONTRADICTION (CC5: Bacteroides direction reversed)

**Key Limitations**:
- MetaPhlAn 2.8 → 4.0.6 version fallback (EXPECTED_DIFFERENCE)
- SILVA 123 retired → 138.1 (EXPECTED_DIFFERENCE)
- prevalence_filter used 10% (paper did not specify — METHODOLOGICAL_AMBIGUITY)

**Improvement Suggestions**:
- [If applicable, the AI provides suggestions for improvement]
```

### APPENDIX
- Complete environment list + versions
- Audit trail of parameters used
- Database-version records

---

## 7. Explanation of AI Verdicts

### 7.1 Verdict Principles

- **Show results before interpreting them**: present the comparison data first, then provide the AI verdict
- **Distinguish facts from judgments**: comparison data are facts (present them without interpretation); the verdict is the AI's interpretation (provide reasons)
- **Question both sides**: the reproduction may be inadequate, or the paper itself may contain a problem
- **Let the results stand**: provided the preceding process is correct, report whatever the downstream results show

### 7.2 When Uncertain

When the AI cannot determine the cause, state the uncertainty honestly; do not force an explanation.

### 7.3 Mandatory Data-extraction Constraints

**File paths**:
- Determine exact output-file paths from `command_hints.output_per_sample` in `pool.yaml`
- Do not guess file paths or ignore missing files

**Multi-branch completeness**:
- If a canonical step has multiple tools (such as maaslin2 + deseq2 + ancombc), results from **every** branch must appear in the report
- Do not present only the "best" branch
- Mark the paper's primary tool with ★ and present all other tools equally

**Data comparison**:
- Place the paper's original result and the reproduction result side by side in the same table
- Do not provide only the verdict without showing the underlying comparison data

---

## 8. Return Protocol

```json
{
  "skill": "report-analyzer",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "claims_total": 12,
    "core_claims": 7,
    "supporting_claims": 5,
    "core_confirmed": 5,
    "core_trend": 1,
    "core_contradiction": 1,
    "core_inconclusive": 0,
    "global_verdict": "PARTIALLY_REPRODUCED",
    "difference_expected": 2,
    "difference_methodological": 1,
    "difference_potential": 1,
    "difference_insufficient": 0
  },
  "artifacts": [
    "07_report/reproduction_report.md"
  ],
  "warnings": [],
  "next_action": "proceed"
}
```

---

## Design Rules

- `module-protocol.md` — sub-skill data protocol and return format
- `level3-decisions.md` — Level 3 decision-log format
