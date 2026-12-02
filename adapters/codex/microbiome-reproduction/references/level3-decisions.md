# Level 3 Decision-Point Interaction Specification

## Contents

- 1. Core Principles
- 2. What Triggers Level 3?
- 3. Decision-Type Definitions
- 4. Interaction Format
- 5. AI Recommendation Knowledge Base
- 6. Complete human_decisions.yaml Schema
- 7. TIER_C Handling (More Than 5 Questions)
- 8. Loopback Modifications
- 9. Interfaces with Downstream Sub-Skills

## 1. Core Principles

1. **Every Level 3 question must include an AI recommendation** — After reasoning about the question, the AI provides a recommended option and rationale; the user may accept or modify it directly
2. **Present all questions at once** — Do not ask them one by one; the user answers them in one response
3. **Limit of ≤5** — If there are more than 5 questions, mark the case TIER_C and automatically use AI recommendations for Q6+
4. **Allow loopback modifications** — The user may change an earlier decision at any time; the system determines whether regeneration is required

---

## 2. What Triggers Level 3?

Core criterion: **No generally accepted default + significant impact on biological conclusions**

| # | Trigger Scenario | Decision Type | Example |
|---|------------------|---------------|---------|
| 1 | prevalence/abundance filter threshold not stated | NUMERIC | "rare taxa removed" with no threshold |
| 2 | Normalization method not stated | CHOICE | "data were normalized" with no method |
| 3 | Significance threshold not stated | CHOICE | "significantly different" with no p/q value |
| 4 | Batch-correction method not stated | CHOICE | "batch effects were corrected" with no method name |
| 5 | Covariates not listed | MULTI_CHOICE | "adjusted for covariates" without listing them |
| 6 | Multiple tools mentioned without identifying the primary method | TOOL_SELECT | Different tools mentioned in Results and Methods |
| 7 | Critical assembly parameter missing | CHOICE | Different k-mer ranges materially affect the number of MAGs |
| 8 | Strain-analysis parameter missing | NUMERIC | StrainPhlAn marker selection |
| 9 | Multi-omics covariance dimensionality not stated | NUMERIC | MOFA2 K value (number of factors) |

---

## 3. Decision-Type Definitions

| Type | User Input | Return Value | Example |
|------|------------|--------------|---------|
| **CHOICE** | Select one option (a/b/c) | Corresponding option value | Normalization method |
| **NUMERIC** | Enter a number | Numeric value | prevalence=0.10 |
| **BOOLEAN** | Select yes/no | true/false | Whether to filter rare taxa |
| **MULTI_CHOICE** | Select multiple options (a,b,d) | List of corresponding option values | Covariates: age, BMI, sex |
| **TOOL_SELECT** | Select one tool | Tool name + corresponding environment name | MetaPhlAn vs mOTUs |

---

## 4. Interaction Format

### 4.1 Presentation Template

Present all questions at once:

```
========================================
LEVEL 3 DECISIONS — Paper: [Title]
========================================

The following N decisions are required before execution can proceed.
AI recommendations are provided for each question.

You can:
  • Reply "accept all" to use all AI recommendations
  • Reply "Q1=b, Q2=0.15, Q3=a" to specify per question
  • Reply "explain Q2" for more detail on a specific question
  • Reply "skip" to leave unanswered (AI defaults will be used)

---

Q1 [Step N: step_name] — TYPE

[Question description]

Paper context: "[Quote from the paper]"

Options:
  [a] Option A
  [b] Option B (AI Recommended)
  [c] Option C
  [d] Custom value

→ AI recommends: [b] Option B
  Why: [1–2 sentences explaining why, grounded in the specific context of this paper]
  Impact if wrong: [Brief explanation of the biological impact of an incorrect choice]

---
[Q2, Q3, ...]
---

Your response:
```

### 4.2 Parsing User Responses

```python
# Parsing logic in the orchestrator

def parse_user_response(response: str, questions: list) -> dict:
    """
    Supported input formats:
      "accept all"
      "Q1=b, Q2=a, Q3=0.15"
      "Q1=b (gut standard), Q2=a, Q3=skip"
      "accept all, but Q1=c"
      "explain Q2"
    """
    
    response = response.strip().lower()
    
    # 1. "accept all" or variants
    if response in ["accept all", "accept", "all", "yes", "y"]:
        return {q.id: q.ai_recommendation.value for q in questions}
    
    # 2. "accept all, but Q1=c, Q3=0.15"
    if response.startswith("accept all"):
        result = {q.id: q.ai_recommendation.value for q in questions}
        # Parse overrides
        overrides = parse_per_question(response.replace("accept all", ""))
        result.update(overrides)
        return result
    
    # 3. "Q1=b, Q2=a, Q3=0.15"
    return parse_per_question(response)

def parse_per_question(text: str) -> dict:
    result = {}
    pattern = r'Q(\d+)\s*=\s*(\S+)'
    for match in re.finditer(pattern, text, re.IGNORECASE):
        q_id = f"Q{int(match.group(1))}"
        value = match.group(2).rstrip(',')
        result[q_id] = value
    return result
```

### 4.3 Follow-Up Question

If the user's response is incomplete or has an invalid format:

```
3 questions asked, 2 answered.

Unanswered:
  Q2: [Question description] → AI recommended: [b]

Options:
  [a] Accept AI recommendation for Q2
  [b] Select your own answer for Q2
  [c] Skip Q2 (use AI default)

Your response:
```

---

## 5. AI Recommendation Knowledge Base

AI recommendations are central to Level 3. Every recommendation must incorporate the paper's context; it cannot be a generic appeal to "community standards."

### 5.1 Built-In Recommendation Rules

```yaml
ai_recommendation_knowledge:

  # === Prevalence Filter ===
  prevalence_filter:
    human_gut:
      value: 0.10
      reason: "Human gut microbiome studies typically use 10-20% prevalence.
              10% is the most common threshold and retains more features for discovery."
      impact_if_wrong: "Too high → miss real biomarkers. Too low → false positives from rare taxa."
    soil:
      value: 0.05
      reason: "Soil microbiomes have higher diversity; 5% prevalence is standard."
    marine:
      value: 0.01
      reason: "Marine samples often have very high diversity; 1-5% is typical."
    skin:
      value: 0.10
      reason: "Skin microbiome studies commonly use 10% prevalence."
    default:
      value: 0.10
      reason: "10% is the most widely used prevalence threshold across microbiome studies."

  # === Normalization ===
  normalization:
    compositional_16S:
      value: "CLR"
      reason: "16S data is compositional. CLR (Centered Log-Ratio) is the most recommended
               method for compositional data and is compatible with most downstream tools."
    compositional_SMG:
      value: "CLR"
      reason: "Metagenomic species abundance is compositional. CLR is standard."
    absolute_abundance:
      value: "TSS"
      reason: "For absolute abundance data (qPCR, flow cytometry), TSS is appropriate."
    deseq2_user:
      value: "VST"
      reason: "DESeq2's built-in normalization (median-of-ratios + VST) is recommended
               when using DESeq2 for differential analysis."
    default:
      value: "CLR"
      reason: "CLR is the most robust general-purpose normalization for compositional data."

  # === Significance Threshold ===
  significance_threshold:
    standard:
      value: 0.05
      reason: "FDR < 0.05 (Benjamini-Hochberg) is the field standard for differential abundance."
    stringent:
      value: 0.01
      reason: "For studies with many comparisons, FDR < 0.01 reduces false positives."
    exploratory:
      value: 0.10
      reason: "Exploratory/discovery studies sometimes use FDR < 0.10 for broader screening."
    default:
      value: 0.05
      reason: "FDR < 0.05 is the universal default in microbiome differential abundance analysis."

  # === Batch Correction ===
  batch_correction:
    microbiome_SMG:
      value: "MMUPHin"
      reason: "MMUPHin is specifically designed for microbiome data. It handles compositional,
               sparse, zero-inflated microbial abundances better than general-purpose tools."
    microbiome_16S:
      value: "MMUPHin"
      reason: "MMUPHin works for both 16S and metagenomic data."
    general:
      value: "ComBat"
      reason: "ComBat (sva package) is a widely-used general-purpose batch correction method."
    multi_batch:
      value: "MMUPHin"
      reason: "MMUPHin handles multiple covariates and batch effects simultaneously."
    default:
      value: "MMUPHin"
      reason: "For microbiome data, MMUPHin is the recommended default."

  # === Covariates ===
  covariates:
    standard_clinical:
      value: ["age", "sex", "BMI"]
      reason: "Age, sex, and BMI are the most common confounders in clinical microbiome studies.
               The paper's Table 1 typically shows these characteristics."
    dietary:
      value: ["age", "sex", "BMI", "diet"]
      reason: "Dietary studies should control for diet as a primary confounder."
    longitudinal:
      value: ["age", "sex", "timepoint"]
      reason: "Longitudinal studies need to account for timepoint as a repeated measure."
    default:
      value: ["age", "sex", "BMI"]
      reason: "Standard clinical covariates. Review the paper's Table 1 for confounders."

  # === Tool Selection ===
  tool_selection_differential_abundance:
    compositional_preference:
      value: "ANCOM-BC"
      reason: "ANCOM-BC is specifically designed for compositional microbiome data and
               controls FDR better than DESeq2 for this data type."
    rnaseq_background:
      value: "DESeq2"
      reason: "DESeq2 is commonly used in microbiome studies, especially by groups with
               RNA-seq background. Valid if proper normalization is applied."
    mixed_model_needed:
      value: "MaAsLin2"
      reason: "MaAsLin2 handles repeated measures and multiple covariates natively."
    default:
      value: "MaAsLin2"
      reason: "MaAsLin2 is the most flexible tool, supporting mixed models, multiple
               covariates, and various normalization methods."

  # === k-mer Range (Assembly) ===
  kmer_range:
    high_complexity:
      value: "21,29,39,59,79,99,119"
      reason: "For complex communities (soil, sediment), wider k-mer range captures more diversity."
    human_gut:
      value: "21,29,39,59,79,99"
      reason: "Standard k-mer range for human gut metagenomes."
    low_complexity:
      value: "21,33,55,77,99"
      reason: "For lower complexity communities, fewer k-mer steps suffice."
    default:
      value: "21,29,39,59,79,99"
      reason: "Default MEGAHIT k-mer range, suitable for most metagenomes."

  # === MOFA2 Factors ===
  mofa2_factors:
    default:
      value: 10
      reason: "Default starting value. MOFA2 will automatically prune irrelevant factors.
               The actual number of relevant factors is determined by variance explained."
```

### 5.2 Recommendation-Generation Workflow

```
When workflow-extractor generates each Level 3 question:

1. Identify the question type (param_name)
2. Query ai_recommendation_knowledge[param_name]
3. Select the best-matching subrule based on the paper's context:
   - host → affects recommendations for prevalence_filter and normalization
   - data_type → affects recommendations for normalization and batch_correction
   - study_design → affects recommendations for covariates and tool_selection
4. Generate the recommendation + rationale + description of the impact of an incorrect choice
5. Write to level3_queue.md
```

---

## 6. Complete human_decisions.yaml Schema

```yaml
paper_id: paper_mdd_jia_2024
total_questions: 3
decisions_made: 3
decisions_unanswered: 0
tier: TIER_A
  # TIER_A: 0-2 questions
  # TIER_B: 3-5 questions
  # TIER_C: >5 questions (Q6+ auto-accepted)
timestamp_created: "2026-05-25 15:30:00"
timestamp_modified: "2026-05-25 16:45:00"
modified_by: "user"                # "user" | "system" (auto-accept)

decisions:
  - question_id: Q1
    step_id: differential_abundance
    parameter_name: prevalence_filter
    parameter_type: NUMERIC
    priority: HIGH                  # HIGH | MEDIUM | LOW
    question: |
      Prevalence filter threshold?
      Paper says: "rare taxa were removed" but no threshold is given.
    paper_context: "After quality control, rare taxa were removed prior to analysis."
    options:
      - id: a
        label: "5% prevalence"
        value: 0.05
      - id: b
        label: "10% prevalence"
        value: 0.10
        recommended: true
      - id: c
        label: "20% prevalence"
        value: 0.20
      - id: d
        label: "Custom"
        value: null
    ai_recommendation:
      option: b
      value: 0.10
      reason: "Standard practice in human gut microbiome studies. 10% is the most common threshold."
      impact_if_wrong: "Too high (>20%): may miss real biomarkers present in subsets. Too low (<5%): may include spurious rare taxa as false positives."
      knowledge_source: "prevalence_filter.human_gut"
    user_decision:
      selected_option: b
      custom_value: null
      resolved_value: 0.10
      rationale: ""
    status: resolved
    resolved_at: "2026-05-25 15:32:00"
    
auto_accepted: []                    # Q6+ if there are >5 questions
```

---

## 7. TIER_C Handling (More Than 5 Questions)

```
When workflow-extractor finds >5 Level 3 questions:

1. Rank by priority:
   HIGH:   Parameters that directly affect core biological claims
   MEDIUM: Affect the analysis but have multiple reasonable choices
   LOW:    Technical details with a clear preference in the field

2. Q1-Q5 (TOP 5):
   → Present normally; the user must answer

3. Q6+:
   → Show in a collapsed section marked "AUTO-ACCEPTED"
   → Fill automatically using AI-recommended values
   → Write to the auto_accepted section of human_decisions.yaml
   → The user may override manually in the response: "Q6=c, Q8=0.95"

4. Display format:
   "⚠️ This paper has 8 Level 3 decisions (TIER_C).
    Only the top 5 (by biological impact) require your input.
    
    [Display Q1-Q5]
    
    --- Auto-accepted (override if needed) ---
    Q6 [LOW]  LEfSe LDA cutoff        → AI: 2.0
    Q7 [LOW]  k-mer range             → AI: default (21,29,39,59,79,99)
    Q8 [LOW]  gene clustering identity → AI: 0.95
    
    To override: include the question ID in your response, e.g. 'Q6=3.0'"
```

---

## 8. Loopback Modifications

### 8.1 Changing an Answered Question

```
User: "change Q1 to option c, value 0.20"

Main skill:
  1. Read human_decisions.yaml
  2. Locate Q1
  3. Update user_decision
  4. Update timestamp_modified
  5. Check: has template-generator already generated scripts?
     - Yes → prompt: "Scripts already generated with Q1=0.10.
            Regenerate from template-generator? [Y/n]"
     - No → update silently and continue the workflow
  6. If the user confirms regeneration:
     → Loop back: template-generator → execution-engine
```

### 8.2 Adding a Question

```
User: "add decision: change normalization to VST"

Main skill:
  1. Check whether normalization is already in decisions
  2. If absent → append the new decision to human_decisions.yaml
  3. Mark as USER_INITIATED (not generated by workflow-extractor)
  4. Explain that scripts may need to be regenerated
```

### 8.3 Resuming Incomplete Decisions

```
When the user reconnects:

Main skill:
  1. Read human_decisions.yaml
  2. Filter questions where status != "resolved"
  3. If unresolved questions exist:
     "You have N unresolved decisions from the previous session.
      [Display unresolved questions]
      Would you like to answer them now? [Y/n]"
  4. User answers → update human_decisions.yaml
  5. Continue the workflow
```

---

## 9. Interfaces with Downstream Sub-Skills

### How template-generator Reads Decisions

```
When template-generator starts:

1. Read step_details.yaml → obtain parameter definitions for every step
2. Read human_decisions.yaml → obtain Level 3 decision values
3. For every parameter of every step:
   
   Determine parameter source:
     if param.paper_value is not None:
         → Use paper_value (Level 1)
     elif param.name in human_decisions:
         → Use human_decisions[param.name].resolved_value (Level 3)
     elif param.has_default:
         → Use template default (Level 2)
     else:
         → ERROR: parameter cannot be determined
```

### How report-analyzer Reads Decisions

```
In Section 4 of the report, report-analyzer writes:

4. LEVEL 3 DECISIONS LOG

| ID  | Step | Parameter | AI Recommended | User Selected | Rationale |
|-----|------|-----------|---------------|---------------|-----------|
| Q1  | diff_abundance | prevalence_filter | 10% | 10% | "gut standard" |
| Q2  | diff_abundance | normalization | CLR | CLR | - |
| Q3  | batch_correction | method | MMUPHin | MMUPHin | - |

Auto-accepted:
| Q6  | LEfSe | LDA cutoff | 2.0 | 2.0 | (auto) |
```
