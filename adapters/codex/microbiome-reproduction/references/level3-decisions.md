# Level 3 决策点交互规范


## 目录

- 一、核心原则
- 二、什么触发 Level 3？
- 三、决策类型定义
- 四、交互格式
- 五、AI 推荐知识库
- 六、human_decisions.yaml 完整 Schema
- 七、TIER_C 处理（超过 5 个问题）
- 八、回环修改
- 九、与下游模块 的接口

## 一、核心原则

1. **每个 Level 3 问题必须有 AI 推荐** — AI 经过思考给出推荐选项和理由，用户可以直接接受或修改
2. **一次性展示全部问题** — 不逐个提问，用户一次性回答
3. **≤5 个上限** — 超过 5 个标记 TIER_C，Q6+ 自动使用 AI 建议
4. **允许回环修改** — 用户任何时候可以修改之前的决定，系统检测是否需要重新生成

---

## 二、什么触发 Level 3？

核心标准：**没有公认默认值 + 显著影响生物学结论**

| # | 触发场景 | 决策类型 | 示例 |
|---|---------|---------|------|
| 1 | prevalence/abundance filter 阈值未说明 | NUMERIC | "rare taxa removed" 但无阈值 |
| 2 | 归一化方法未说明 | CHOICE | "data were normalized" 但无方法 |
| 3 | 显著性阈值未说明 | CHOICE | "significantly different" 但无 p/q 值 |
| 4 | 批校正方法未说明 | CHOICE | "batch effects were corrected" 但无方法名 |
| 5 | 协变量未列出 | MULTI_CHOICE | "adjusted for covariates" 但未列出 |
| 6 | 多个工具被提及但未说明主方法 | TOOL_SELECT | Results 和 Methods 各提到不同工具 |
| 7 | 组装关键参数缺失 | CHOICE | 不同 k-mer 范围显著影响 MAG 数量 |
| 8 | 菌株分析参数缺失 | NUMERIC | StrainPhlAn marker 选择 |
| 9 | 多组学协方差维度未说明 | NUMERIC | MOFA2 的 K 值 (number of factors) |

---

## 三、决策类型定义

| 类型 | 用户输入方式 | 返回值 | 示例 |
|------|-----------|--------|------|
| **CHOICE** | 选一个选项 (a/b/c) | 选项对应的 value | 归一化方法 |
| **NUMERIC** | 输入一个数值 | 数值 | prevalence=0.10 |
| **BOOLEAN** | 选 yes/no | true/false | 是否过滤 rare taxa |
| **MULTI_CHOICE** | 选多个 (a,b,d) | 多个选项的 value 列表 | 协变量: age, BMI, sex |
| **TOOL_SELECT** | 选一个工具 | 工具名 + 对应 env 名 | MetaPhlAn vs mOTUs |

---

## 四、交互格式

### 4.1 展示模板

所有问题一次性展示：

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

[问题描述]

Paper context: "[原文引用]"

Options:
  [a] Option A
  [b] Option B (AI Recommended)
  [c] Option C
  [d] Custom value

→ AI recommends: [b] Option B
  Why: [1-2 句理由，结合本论文的具体背景]
  Impact if wrong: [简要说明错误选择的生物学影响]

---
[Q2, Q3, ...]
---

Your response:
```

### 4.2 用户回答解析

```python
# 编排器 中的解析逻辑

def parse_user_response(response: str, questions: list) -> dict:
    """
    支持的输入格式:
      "accept all"
      "Q1=b, Q2=a, Q3=0.15"
      "Q1=b (gut standard), Q2=a, Q3=skip"
      "accept all, but Q1=c"
      "explain Q2"
    """
    
    response = response.strip().lower()
    
    # 1. "accept all" 或变体
    if response in ["accept all", "accept", "all", "yes", "y"]:
        return {q.id: q.ai_recommendation.value for q in questions}
    
    # 2. "accept all, but Q1=c, Q3=0.15"
    if response.startswith("accept all"):
        result = {q.id: q.ai_recommendation.value for q in questions}
        # 解析覆盖部分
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

### 4.3 再次提问

如果用户回答不完整或格式无效：

```
3 questions asked, 2 answered.

Unanswered:
  Q2: [问题描述] → AI recommended: [b]

Options:
  [a] Accept AI recommendation for Q2
  [b] Select your own answer for Q2
  [c] Skip Q2 (use AI default)

Your response:
```

---

## 五、AI 推荐知识库

AI 推荐是 Level 3 的核心。每个推荐必须结合论文背景，不能是泛泛的"社区标准"。

### 5.1 内置推荐规则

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

### 5.2 推荐生成流程

```
workflow-extractor 在生成每个 Level 3 问题时:

1. 识别问题类型 (param_name)
2. 查询 ai_recommendation_knowledge[param_name]
3. 根据论文上下文选择最匹配的子规则:
   - host → 影响 prevalence_filter, normalization 推荐
   - data_type → 影响 normalization, batch_correction 推荐
   - study_design → 影响 covariates, tool_selection 推荐
4. 生成推荐 + 理由 + 错误影响说明
5. 写入 level3_queue.md
```

---

## 六、human_decisions.yaml 完整 Schema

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
    
auto_accepted: []                    # Q6+ 如果 >5 个问题
```

---

## 七、TIER_C 处理（超过 5 个问题）

```
当 workflow-extractor 发现 >5 个 Level 3 问题时:

1. 优先级排序:
   HIGH:   直接影响核心 biological claims 的参数
   MEDIUM: 影响分析但有多重合理选择
   LOW:    技术细节，领域内有明显偏好

2. Q1-Q5 (TOP 5):
   → 正常展示，用户必须回答

3. Q6+:
   → 折叠显示，标注 "AUTO-ACCEPTED"
   → 使用 AI 推荐值自动填充
   → 写入 human_decisions.yaml 的 auto_accepted 区域
   → 用户可以在回答中手动覆盖: "Q6=c, Q8=0.95"

4. 展示格式:
   "⚠️ This paper has 8 Level 3 decisions (TIER_C).
    Only the top 5 (by biological impact) require your input.
    
    [展示 Q1-Q5]
    
    --- Auto-accepted (override if needed) ---
    Q6 [LOW]  LEfSe LDA cutoff        → AI: 2.0
    Q7 [LOW]  k-mer range             → AI: default (21,29,39,59,79,99)
    Q8 [LOW]  gene clustering identity → AI: 0.95
    
    To override: include the question ID in your response, e.g. 'Q6=3.0'"
```

---

## 八、回环修改

### 8.1 修改已回答的问题

```
用户: "change Q1 to option c, value 0.20"

编排器:
  1. 读取 human_decisions.yaml
  2. 定位 Q1
  3. 更新 user_decision
  4. 更新 timestamp_modified
  5. 检查: template-generator 是否已经生成脚本？
     - 是 → 提示 "Scripts already generated with Q1=0.10.
            Regenerate from template-generator? [Y/n]"
     - 否 → 静默更新，继续流程
  6. 如果用户确认重新生成:
     → 回环: template-generator → execution-engine
```

### 8.2 新增问题

```
用户: "add decision: change normalization to VST"

编排器:
  1. 检查 normalization 是否已经在 decisions 中
  2. 如果不在 → 追加新决策到 human_decisions.yaml
  3. 标记为 USER_INITIATED (非 workflow-extractor 生成)
  4. 提示可能需要重新生成脚本
```

### 8.3 恢复未完成的决策

```
用户重新连接时:

编排器:
  1. 读取 human_decisions.yaml
  2. 过滤 status != "resolved" 的问题
  3. 如果有未解决的问题:
     "You have N unresolved decisions from the previous session.
      [展示未解决的问题]
      Would you like to answer them now? [Y/n]"
  4. 用户回答 → 更新 human_decisions.yaml
  5. 继续流程
```

---

## 九、与下游模块 的接口

### template-generator 读取方式

```
template-generator 启动时:

1. 读取 step_details.yaml → 获取每个 step 的参数定义
2. 读取 human_decisions.yaml → 获取 Level 3 决策值
3. 对每个 step 的每个参数:
   
   参数来源判定:
     if param.paper_value is not None:
         → 使用 paper_value (Level 1)
     elif param.name in human_decisions:
         → 使用 human_decisions[param.name].resolved_value (Level 3)
     elif param.has_default:
         → 使用 template default (Level 2)
     else:
         → ERROR: 参数无法确定
```

### report-analyzer 读取方式

```
report-analyzer 在报告第 4 节:

4. LEVEL 3 DECISIONS LOG

| ID  | Step | Parameter | AI Recommended | User Selected | Rationale |
|-----|------|-----------|---------------|---------------|-----------|
| Q1  | diff_abundance | prevalence_filter | 10% | 10% | "gut standard" |
| Q2  | diff_abundance | normalization | CLR | CLR | - |
| Q3  | batch_correction | method | MMUPHin | MMUPHin | - |

Auto-accepted:
| Q6  | LEfSe | LDA cutoff | 2.0 | 2.0 | (auto) |
```
