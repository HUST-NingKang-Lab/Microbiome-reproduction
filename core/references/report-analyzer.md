# report-analyzer


## 目录

- 职责
- 输入
- 输出
- 一、Claims 验证逻辑
- 二、单工具判定标准
- 三、多分支独立分析
- 四、全局判定框架
- 五、差异分类
- 六、报告结构（10 节）
- 七、AI 判定说明
- 八、返回协议
- 设计规范

## 职责

比对复现结果与论文的 biological claims，生成复现报告。逐条依据可定位证据判断，如实呈现不确定性和不可验证项。

## 输入

- `workdir`：工作目录绝对路径（通过 args 传入）
- 从 workdir 读取：
  - `paper_meta.yaml` → data_type, canonical_steps
  - `01_interpretation/claims.md` → Core Claims + Supporting Observations
  - `01_interpretation/step_details.yaml` → 每步工具信息
  - `04_env_check/env_status.yaml` → 版本降级记录
  - `06_output/` → 所有复现输出文件
  - `human_decisions.yaml` → Level 3 决策记录
  - `06_output/.checkpoint.json` → 执行状态
- `pool.yaml` → command_hints.output_per_sample（确定输出文件路径）

## 输出

```
07_report/
└── reproduction_report.md
```

---

## 一、Claims 验证逻辑

### 1.0 强制引用论文原文

每条 claim 的验证必须**逐字引用**论文原文，不可改写或泛化。

```
✅ "Paper: 'Roseburia significantly decreased in MDD (MaAsLin2, FDR<0.01)' (Section 3.2)"
❌ "Paper reported decreased abundance of Roseburia in depression"
```

报告中的对比表必须包含两列：
- **Paper Original**：论文原文的字面结果（效应方向、统计量、P 值、Fig 编号）
- **Our Reproduction**：复现结果

### 1.1 验证方式

对每条 claim，AI 根据其 `Verification dimensions` 找到对应输出文件，提取数据，逐条对比。

**验证流程**：

```
1. 读 claim: Type, Direction, Statistical evidence, Verification dimensions
2. 找到对应 step 的输出文件:
   - differential_abundance → {tool_tag}/diff_abundance_{tool_tag}.tsv
   - alpha_diversity → {tool_tag}/alpha_diversity_{tool_tag}.tsv
   - beta_diversity → {tool_tag}/bray_curtis_{tool_tag}.tsv
   - functional_profiling → {tool_tag}/pathway_abundance_{tool_tag}.tsv
   - machine_learning → {tool_tag}/ml_results_{tool_tag}.tsv
3. 从文件中提取 claim 相关的行/指标
4. 对比: 效应方向、显著性、效应量级
5. 给出判定
```

### 1.2 不同类型 claim 的验证要点

| Claim 类型 | 对比内容 | 关键指标 |
|-----------|---------|---------|
| 差异丰度 | 特定 taxa 的组间差异 | logFC 方向、adj.P/FDR |
| 多样性 | Alpha/Beta diversity | 显著性 P 值、方向上的一致性 |
| 功能通路 | 特定 pathway 的丰度差异 | logFC 方向、adj.P |
| 机器学习 | 分类/预测性能 | AUC、accuracy |
| 负向结果 | "没有差异" | 复现是否也 P>0.05 |

### 1.3 负向结果特殊处理

论文说"不显著"时，判定只有两种：
- 复现也不显著 → 一致
- 复现显著 → 不一致

不额外分析方向或效应量，因为论文原始就未 claim 这些。

---

## 二、单工具判定标准

每条 claim 对每个工具独立判定：

| 判定 | 条件 |
|------|------|
| **CONFIRMED** | 效应方向一致 + 统计显著（与论文 claim 匹配） |
| **TREND** | 效应方向一致 + 未达显著性 |
| **CONTRADICTION** | 效应方向相反（无论显著与否） |
| **STRONG_CONTRADICTION** | 效应方向相反 + 统计显著 |

---

## 三、多分支独立分析

### 3.1 核心原则

- **每个工具独立判定**，不做混合汇总
- **标记论文使用的工具**（★），但所有工具等权重分析
- 论文未指定工具时，每个路径同等独立分析

### 3.2 逐 claim 对比表格式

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

## 四、全局判定框架

### 4.1 判定标准

基于所有 CORE claims 的表现综合判定：

| 全局判定 | 标准 |
|---------|------|
| **REPRODUCED** | 所有 CORE claims 在所有分析路径上均为 CONFIRMED |
| **PARTIALLY_REPRODUCED** | 大部分 CORE claims 为 CONFIRMED，部分 TREND 或个别 CONTRADICTION |
| **NOT_REPRODUCED** | 关键 CORE claims 出现 CONTRADICTION / STRONG_CONTRADICTION |
| **INCONCLUSIVE** | 关键步骤执行失败，数据不足无法判定 |

### 4.2 SUPPORTING observations

SUPPORTING claims 不纳入全局判定，但逐条验证并记录在报告中。

---

## 五、差异分类

复现与论文不一致时，归入以下类别：

| 类别 | 含义 | 触发条件 |
|------|------|---------|
| **EXPECTED_DIFFERENCE** | 版本/数据库差异 | 工具版本降级、数据库退役（如 SILVA 123→138） |
| **METHODOLOGICAL_AMBIGUITY** | 参数不明确 | 论文未提供具体参数，我们使用了默认值或 Level 3 决策值 |
| **POTENTIAL_DISAGREEMENT** | 真正的矛盾 | 工具和参数一致，但结果不同 |
| **DATA_INSUFFICIENT** | 数据不足 | 中间步骤失败，输出缺失 |

---

## 六、报告结构（10 节）

### 1. EXECUTIVE SUMMARY
- 最终判定
- CORE claims 概览（X/X CONFIRMED）
- 关键发现摘要

### 2. STUDY METADATA
- 论文标题、PMID
- 数据类型、样本量、测序平台
- Canonical workflow 概览

### 3. TOOL COMPARISON
- 论文每一步用了什么工具 vs 我们用了什么工具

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
- 完整的分支路径图（ASCII tree），标注：
  - 单工具路径
  - 并行工具（analysis phase）
  - 论文使用的主工具（★）
  - 分支流向（下游工具的 `__from_{upstream}` 关系）

### 5. CLAIM-BY-CLAIM VERIFICATION
每条 CORE claim 和 SUPPORTING observation 的详细验证，包含：

**CORE claims**：
- 论文原文引用
- 论文原始结果
- 复现逐工具对比表
- 单工具判定 + 综合评语
- 差异分类（如有）

**Top 20 comparison**（差异分析步骤额外提供）：
- 论文引用到的 feature 放在前面
- 复现发现的 top 20 差异 feature 列表（按效应量排序）
- 标注论文是否提及

**SUPPORTING observations**：
- 简要的逐条验证

### 6. BRANCH CONSISTENCY ANALYSIS
每个有分支的 step 的交叉对比：

```markdown
### differential_abundance — 3 tools consistency

| Metric | Value |
|--------|-------|
| Feature 方向一致率 | 85% (across maaslin2, deseq2, ancombc) |
| Feature 显著性一致率 | 60% (maaslin2: 45 sig, deseq2: 38 sig, ancombc: 28 sig) |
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
所有不一致点的汇总：
- 按类别分组
- AI 解读可能的原因
- 区分论文可能做错 vs 我们可能做错

### 8. EXECUTION LOG
- 每个脚本的执行状态、运行时间
- 错误和重试记录
- 版本降级记录（来自 env-manager 的 warnings）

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
- [如适用，AI 给出改进建议]
```

### APPENDIX
- 完整环境列表 + 版本
- 使用参数审计追踪
- 数据库版本记录

---

## 七、AI 判定说明

### 7.1 判定原则

- **先看结果后解释**：先呈现对比数据，再给出 AI 判定
- **区分事实和判断**：对比数据是事实（只呈现），判定是 AI 的解释（有理由）
- **怀疑是双向的**：可能是我们没有复现好，也可能是论文本身的问题
- **结果就是结果**：只要前面过程没错，后面呈现什么就是什么

### 7.2 不确定时

AI 无法确定原因时如实说明，不强行解释。

### 7.3 数据提取强制约束

**文件路径**：
- 必须从 `pool.yaml` 的 `command_hints.output_per_sample` 确定准确的输出文件路径
- 不得猜测文件路径或跳过文件不存在的情况

**多分支完整性**：
- 如果一个 canonical step 有多个工具（如 maaslin2 + deseq2 + ancombc），**所有**分支的结果都必须呈现在报告中
- 不得只呈现"最好"的那个分支
- 论文使用的主工具标记 ★，其他工具等同展示

**数据对比**：
- 论文原文结果和复现结果必须在同一张表中并列
- 不得只写判定结论而不展示原始对比数据

---

## 八、返回协议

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

## 设计规范

- `module-protocol.md` — 模块 数据协议、返回格式
- `level3-decisions.md` — Level 3 决策日志格式
