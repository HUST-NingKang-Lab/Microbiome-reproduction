# paper-audit


## 目录

- 职责
- 触发条件
- 时机
- 输入
- 输出
- 一、PDF 阅读方式
- 二、思路审查（Novelty Assessment）
- 三、干实验审查（Dry Lab Audit）
- 四、湿实验审查（Wet Lab Audit）
- 五、源数据数字审查（Data Forensics Audit）
- 六、整体风险评级
- 七、返回协议

## 职责

对原论文进行全面的批判性审查，评估其学术质量和可信度。不是评估复现结果（那是 report-analyzer 的职责），而是审查论文本身。

四个维度：
- **思路审查**：这篇论文的创新性如何？与已有文献的关系是什么？
- **干实验审查**：生物信息学分析方法和统计方法对不对？
- **湿实验审查**：实验图片是否可信？有无篡改/复用痕迹？
- **源数据数字审查**：源数据文件的数值是否有结构性异常？**仅检查考虑了数据生成方式后仍无法解释的不可能现象，不检查表面的数字模式（首位小数、末位数字等）以避免假阳性。**

四个维度独立审查，最终汇总为一个整体风险评级。

**默认不触发。** 仅在用户明确要求（"审阅"/"审查"/"audit"/"审稿"等）时才启动。运行完成后输出独立审查报告，不影响复现流水线。

---

## 触发条件

```
用户说"审阅" / "审查" / "audit" / "review this paper" / "critique" 等
  → 编排器 调用 paper-audit

其他情况 → 跳过，不自动触发
```

## 时机

workflow-extractor 完成后（需要读取 `01_interpretation/` 的理解结果），与复现流水线并行或独立运行。

---

## 输入

- `workdir` — 读取 `paper_meta.yaml`、`01_interpretation/claims.md`、`01_interpretation/step_details.yaml`
- `pdf_path` — 从 `paper_meta.yaml` 获取原论文 PDF 路径

## 输出

```
03_audit_report/
├── audit_report.md            # 人类可读审查报告
└── audit_status.yaml          # 机器可读状态
```

---

## 一、PDF 阅读方式

**paper-audit 使用 Read 工具（多模态）直接阅读 PDF，不使用 OCR。**

与 workflow-extractor 的区别：

| | workflow-extractor | paper-audit |
|---|---|---|
| **关心什么** | 文字内容（Methods、参数、数字） | 图像内容（图表、胶图、分布） |
| **阅读工具** | OCR / PDF 文本提取 | Read 多模态 |
| **精度要求** | 工具名、版本号精确 | 视觉判断（形状、颜色、条带） |

Read 多模态能让 AI 直接"看"图表、判断条带是否异常、发现 PS 痕迹、识别图片重复使用。OCR 输出对这些视觉信息是完全无用的。

**阅读策略**：
1. 先读论文标题、摘要、Methods 结构 → 了解论文全貌
2. 导航到每个带图的页面，用 Read 看每张主图（正文 Figure，不含 Supplementary）
3. 结合图注理解每张图要展示什么，然后仔细审查视觉内容

---

## 二、思路审查（Novelty Assessment）

### 2.1 目标

判断这篇论文在研究思路上的创新性——它和已有文献的关系是什么？

### 2.2 搜索策略

通过 联网检索 进行多轮深度搜索。每轮搜索结果由 AI 逐一阅读、提取思路、对比相似度。

**搜索 1：方法 + 疾病组合**
```
联网检索: "<核心分析方法> <疾病/表型> microbiome"
```
找到使用同类方法研究同类问题的论文。

**搜索 2：疾病 + 数据类型**
```
联网检索: "<疾病名> <16S/SMG> gut microbiome analysis"
```
了解这个领域的标准分析路径，判断本文是否只是标准流程的简单套用。

**搜索 3：作者历史**
```
联网检索: "<第一作者> <通讯作者> microbiome"
```
检查作者是否在重复发表相同思路的论文（自我重复/切香肠发表）。

**搜索 4：批判性文献**
```
联网检索: "<论文标题关键部分> critique OR comment OR concern OR retract"
```
搜索是否已有学术批评或撤稿记录。

**搜索 5：补充搜索（AI 自主判断是否需要）**
```
联网检索: "<核心科学问题> <数据类型> novel approach"
联网检索: "<BioProject accession> publication"
```
AI 根据前 4 轮的结果决定是否需要更深搜索。找到足够判断相似度 → 停止。

### 2.3 相似度判定

AI 逐篇阅读搜索到的相关论文摘要和 Methods，与目标论文进行思路级对比。对比维度：

| 维度 | 说明 |
|------|------|
| 研究问题 | 是否问的是同一个生物学问题？ |
| 分析方法链 | 整体分析流程是否相同或高度相似？ |
| 数据类型 | 是否使用相同的数据类型（16S/SMG/multi_omics）？ |
| 研究设计 | cohort 设计是否相同（case-control/longitudinal/multi-cohort）？ |
| 结论方向 | 核心发现是否一致？ |

**判定级别**：

| 级别 | 含义 | 条件 |
|------|------|------|
| **Novel** | 未找到高度相似论文 | 思路和方法的组合在已有文献中没有直接对应 |
| **Replication** | 同类思路+同类数据 | 方法链相似、研究问题相同，但数据来源不同（不同的 cohort/地区/人群）——这是合理且有价值的验证性研究 |
| **Extension** | 在原思路基础上加了新维度 | 核心方法相同，但加了新的数据类型（如 16S → multi_omics）、新的分析维度（如加了纵向跟踪）、或新的生物学层面 |
| **Near-duplicate** | 与作者/他人已发表论文高度雷同 | 方法、问题、数据、结论都高度相似——可能存在自我重复发表或缺乏增量贡献 |

### 2.4 输出格式

审查报告中思路审查章节：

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

[AI 对"这篇论文在领域中的位置"的整体判断，说明与最相似论文的本质区别]
```

---

## 三、干实验审查（Dry Lab Audit）

### 3.1 目标

评估论文中生物信息学分析方法和统计方法是否正确、完整、严谨。

### 3.2 审查维度

#### A. Methodological Soundness（硬错误 — 方法层面可以客观判定为错或不合理）

**1. 方法选择合理性**
- 工具/方法是否适合该数据类型？
  - Compositional data 用了 LEfSe/ANCOM → 合理
  - Compositional data 用了普通 t-test/Wilcoxon 不做任何转换 → 不合理
  - 16S 数据用 PICRUSt2 预测功能 → 合理但不等于实测
  - 16S 数据直接用 KEGG 注释 → 不合理（16S 不包含功能基因）
- 分类注释方法是否正确？
  - 16S: DADA2/UNOISE → ASV，或 UPARSE → OTU
  - SMG: MetaPhlAn/Kraken2/mOTUs 等

**2. 统计严谨性**
- 多重检验校正是否报告？
  - 差异分析没有提到 FDR/Bonferroni/BH 校正 → 硬错误
  - 只提 "P<0.05" 没有任何校正 → 硬错误
- 统计检验方法是否报告？
  - "significant differences were observed" 但没说用了什么检验 → 缺失关键信息
- 协变量是否必要但缺失？
  - 有明确批次效应但没有做 batch correction → 方法缺陷
  - case-control 设计但没有控制年龄/性别 → 方法缺陷

**3. 软件/数据库版本**
- 到论文发表时工具是否已退役/已知有严重 bug？
- 数据库版本是否严重过时？
  - 2024 年用 Greengenes 13.8 → 红色信号（已退役多年）
  - 2024 年用 SILVA 123 → 红色信号（已退役）

**4. 工作流逻辑**
- 步骤顺序是否合理？
  - 先做差异分析再过滤低丰度 → 顺序有误
  - 未过滤低丰度直接做所有分析 → 方法缺陷
- 是否缺失必要步骤？
  - SMG 数据但没做 host removal → 缺失（除非有明确理由）
  - 有纵向数据但没使用配对检验 → 方法选择错误
- 推断步骤是否合理？
  - 如果论文做了某分析但 Methods 没提，标记为推断但不扣分

#### B. Reporting Integrity（红色信号 — 不一定是错误，但是值得注意的选择性报告）

**1. p 值分布**
- p 值刚好在 0.05 附近扎堆（0.04-0.049 大量出现）→ 红色信号
- 大量 p 值 = 0.049 的规律性 → 可能的 p-hacking

**2. 效应量缺失**
- 只报告 p 值，完全不报告效应量（logFC/cohen's d/η²）→ 红色信号
- 效应量的方向和大小与 p 值不匹配 → 红色信号

**3. 选择性报告**
- 只展示显著的结果，不显著的不提 → 红色信号
- 多个指标中只挑了显著的那几个展示 → 红色信号
- Methods 列了很多分析，Results 只展示了成功的 → 红色信号

**4. 统计方法与结果不一致**
- Methods 说用了 FDR 校正，但 Results 中 p 值全在 0.04 附近且无 adj.P → 信息不一致
- Methods 说用了非参数检验，但报了 mean±SD → 方法和报告格式不匹配

### 3.3 输出格式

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

[AI 对整体方法严谨性和报告完整性的综合评语]
```

---

## 四、湿实验审查（Wet Lab Audit）

### 4.1 目标

通过直接观察论文中的实验图片，判断图片的真实性、一致性和合理性。

仅审查论文正文的主图（Figures），不审查补充材料（除非用户提供了 supplementary PDF）。

### 4.2 审查方式

**使用 Read 工具（多模态）逐页阅读有图的 PDF 页面。**

阅读流程：
```
1. 从 paper_meta.yaml 获取 pdf_path
2. 逐页 Read PDF，寻找所有 Figure
3. 对每张 Figure:
   a. 识别图类型（柱状图/散点图/PCoA/电泳胶图/显微镜图/热图/Western blot/其他）
   b. 阅读图注，理解该图要展示什么
   c. 仔细观察视觉内容，检查以下维度
   d. 记录发现
```

### 4.3 检查维度

#### A. Image Integrity（Critical — 可能动摇论文可信度的发现）

**1. 图片重复/复用**
- 同一张图出现在不同 Figure 中但标注为不同的实验 → Critical
- 同一张图的不同区域高度相似（翻转/旋转后一致）→ Critical
- 条带在胶图上出现异常重复模式 → Critical

**2. 拼接/篡改痕迹**
- 胶图条带边缘有明显的不连续或拼接痕迹 → Critical
- 背景在不同区域突然变化（明暗、颗粒度不一致）→ Critical
- 数据点/条带与背景之间存在明显的"粘贴"边缘 → Critical
- 肉眼可见的 PS 痕迹（模糊边缘、克隆图章痕迹）→ Critical

**3. 数据与描述方向矛盾**
- 文字/图注说 A > B，但图中显示 B > A → Critical
- 统计显著性标注与视觉数据明显矛盾（标注 "***" 但数据点完全重叠）→ Critical
- 图中数值和文字中引用的数值不一致 → Critical

**4. 数值合理性**
- 相对丰度超过 100% 或出现负值 → Critical
- 坐标轴刻度明显不合理（跳跃、不等距但未说明）→ Critical
- 数值在生物学上完全不可能（如人体肠道菌某种属丰度 = 98%）→ Critical

#### B. Presentation Quality（Advisory — 值得注意但不构成伪造证据）

**1. 误差棒/SD/SE**
- 误差棒异常大（比均值还大几倍）→ 数据变异性极高
- 误差棒异常小（几乎看不见）→ 可能用了 SE 而非 SD，或数据异常集中
- 部分组有误差棒、部分没有 → 报告不完整

**2. 统计标注**
- 显著性标注（*、**、***）与图中视觉趋势不一致 → 细节笔误
- 标注了显著但未说明比较的是哪两组 → 信息缺失

**3. 图像质量问题**
- 图像分辨率低，难以分辨关键细节
- 配色选择导致数据难以解读（如红绿对比色对色盲不友好）
- 坐标轴标签缺失或不清

### 4.4 图像类型专项检查

| 图类型 | 专项检查 |
|--------|---------|
| **柱状图/散点图** | 每个点是否可见（不应该是隐藏的），分布是否合理，误差棒长度 |
| **PCoA/NMDS** | 点是否明显聚团（可能人工修饰），坐标轴百分比是否合理 |
| **电泳胶图** | 条带是否连续自然，Marker 和样本是否在同一胶上，背景一致性 |
| **显微镜/FISH/HE** | 是否有重复使用的区域，荧光通道是否有异常合并 |
| **Western blot** | 条带形状是否自然（异常矩形条带 = 可能粘贴），背景是否均匀 |
| **热图** | 是否有异常整齐的分块（可能人工修饰），颜色 scale 是否合理 |

### 4.5 输出格式

```markdown
## 3. Wet Lab Audit

### Summary
- Total figures examined: 6
- Critical findings: 0
- Advisory findings: 2

### Figure-by-Figure

#### Fig 1: [图注内容]

**Type**: Bar chart
**Assessment**: No critical issues found.

**Advisory**: Error bars extremely small across all groups —
  possibly SE used instead of SD, not stated in figure legend.

#### Fig 3: [图注内容]

**Type**: Electrophoresis gel image
**Assessment**: ⚠️ CRITICAL

**Critical findings**:
- Lane 3 and Lane 7 show identical band patterns (possible band reuse)
- Background texture changes abruptly between Lane 4 and Lane 5

### AI Assessment

[AI 对整体图片质量和可信度的综合评语]
```

---

## 五、源数据数字审查（Data Forensics Audit）

### 5.1 目标和核心原则

审查源数据文件中数值本身的合理性——检测所有可能的数字异常模式，然后由 AI 根据数据的实际生成方式逐项判定。

**核心流程**：

```
检测所有数字模式 → AI 分析该数据的生成背景 → 逐项判定:
  ├─ CONFIRMED:   数据生成方式无法解释此模式 → 真正的异常发现
  ├─ EXPLAINED:   数据生成方式可以完全解释 → 记录解释并排除
  └─ INCONCLUSIVE: 无法确定 → 标记需要人工审查或请求原始数据
```

**关键原则**：

> **对任何数字模式都不预设其为"假阳性"——而是先理解数据是如何生成的，再判断该模式在此特定上下文中是否真的不可能。同样的模式在一种上下文中可能是合理的技术 artifact，在另一种上下文中可能是造假。**

### 5.2 工作流程

#### 阶段 1：识别数据生成背景

在检查源数据文件之前，先对每个数据表回答以下问题：

| 问题 | 信息来源 |
|------|---------|
| 这个数据是用什么仪器/软件生成的？ | 论文 Methods 章节 |
| 数值是直接测量值还是计算值？ | 源数据的结构和精度 |
| 如果是计算值，计算过程是什么？ | 论文 Methods + 已知的标准分析流程 |
| 如果是图像分析值，使用的是哪个软件的哪个功能？ | 论文 Methods |
| 该数据的物理/生物学合理范围是什么？ | 仪器规格 + 领域知识 |
| 该数据的典型变异水平是多少（CV）？ | 已发表的同类实验 |

#### 阶段 2：运行所有检测

对每个数据表运行**所有**以下检测，不预设任何过滤：

**检测 S1：数字字面模式（Digit-Level Patterns）**

| 检查项 | 方法 | 输出 |
|--------|------|------|
| 首位有效数字分布 | Benford's Law (MAD) | MAD 值和偏离程度 |
| 末位小数分布 | Chi² 均匀性检验 | 每个数字的频率 |
| 小数点后第一位分布 | 逐位频率统计 | 每个数字的频率 |
| 末两位数字组合富集 | 100-bin 频率统计 | 显著偏离 1% 预期的组合 |
| 小数位数一致性 | 逐值统计小数位数 | 位数范围、不同位数的比例 |
| 整数/整十/整百值频次 | 计数 | 值=整数/整十的比例 |
| 特定值精确重复次数 | Hash table 全局去重 | 出现 ≥3 次的非零值列表 |
| 跨列/跨条件精确重复 | 跨列 hash table | 同一值在不同列/条件中出现的列表 |

**检测 S2：数据结构模式（Structure-Level Patterns）**

| 检查项 | 方法 | 输出 |
|--------|------|------|
| 数据集等同性 | 逐值 Pearson r + KS test | 与其他数据集的相关系数矩阵 |
| 值范围合理性 | 物理/生物约束检查 | 负值、超范围值 |
| 缺失数据模式 | 逐列缺失率 + 与列位置的 Pearson r | 系统性缺失的特征 |
| 零值分布 | 逐列零值计数 | 零值集中在哪些列 |
| 样本量一致性 | 各列 n 的变异 | n 值差异大的列 |
| 分布形态 | Skewness, kurtosis, 多峰检测 | 每列的偏度/峰度/峰数 |
| 均值-中位数偏离 | Mean/Median 比值 | 显著偏离 1.0 的列 |

**检测 S3：跨实验/跨条件模式（Cross-Group Patterns）**

| 检查项 | 方法 | 输出 |
|--------|------|------|
| 实验间 CV 一致性 | 按 Experiment 分块计算 CV | 各实验 CV 比值 |
| 跨条件方向性 | 检查 inhibitor/agonist 的数值方向 | 方向性矛盾 |
| 技术重复的 CV | 每组 3 个技术重复的 CV | CV 分布 |
| 独立实验间的数据分布相似度 | KS test 两两比较 | 过于相似的实验对 |
| 仪器刻度值跨实验一致 | 距离/时间步长的比较 | 步长 CV |

#### 阶段 3：AI 逐项判定

对阶段 2 输出的每个信号，AI 必须执行以下判定逻辑：

```
对于每个检测到的信号:

  Step 1 — 确定数据类型:
    这个数值来自于: 
      [T1] 仪器直接读数 (NTA、灰度值)
      [T2] 仪器读数的数学运算 (BRET ratio、SRF-RE、fold change)
      [T3] 图像分析软件量化 (ImageJ Total Area/Count/Average Size)
      [T4] 归一化值 (%，fold vs control)
      [T5] 人工/软件计数 (管形成、puncta)
      [T6] 原始连续测量 (ELISA RLU、直接称量)

  Step 2 — 分析生成机制:
    该数据类型的值是如何产生的？有哪些物理/数学约束？
    
    例如 T2 (BRET ratio):
      - 由 Em530 / Em475 除法产生 → 长小数是必然的
      - BRET ratio 落在 0.48-0.61 范围 → 数字集中在特定区间
      - 该范围由传感器的物理性质决定，不是人为选择
    
    例如 T3 (ImageJ Total Area):
      - 由 N_pixels × calibration_factor → 值是离散的（像素整数 × 常量）
      - 不同的细胞可能有相同的总像素数 → Total Area 重复是可能的
      - 但 Count, Average Size, %Area 应该不同 → 可以作为区分标志

  Step 3 — 判定:
    
    → CONFIRMED (真正的异常):
       该模式在数据生成机制下无法被合理说明。
       例如: 两个本应来自不同样品的 NTA 分布在每个 bin 完全相同 (r=1.0)
       判定理由: 不同样品来源 + 不同分离方法 → 不可能产生相同的粒径分布
    
    → EXPLAINED (可被技术解释):
       该模式可以完全由数据生成机制说明。
       例如: BRET ratio 第一位小数以 5 为主
       判定理由: BRET ratio = Em530/Em475, G13-CASE 传感器基线 ≈ 0.54-0.58
                在这个窄范围内, 第一位小数必然是 5 或 6
                33/36 为 5 是传感器物理特性的结果
       写入排除记录: explainer = "BRET ratio physical range", confidence = "high"
    
    → INCONCLUSIVE (无法确定):
       无法通过现有信息判定是否可以由数据生成机制解释。
       例如: Fig 1b 跨列 Total Area 精确重复值
       判定理由: 从原理上像素量化可以产生重复值, 但 6 个值各出现 4 次
                需要检查原始 ImageJ CSV 中 Count/Average Size 等参数是否不同
       建议操作: request_raw_csv

  Step 4 — 如果是 EXPLAINED, 还需反向验证:
    检查是否存在与该解释矛盾的证据。
    
    例如: 如果解释 Total Area 重复是因为"像素量化 + 不同 Count/Average Size",
    那么需要验证: 当前源数据中是否包含 Count/Average Size？如果不包含 → 
    解释虽然技术上合理但无法在当前数据集中验证 → 降级为 INCONCLUSIVE
```

### 5.3 输出格式

```markdown
## 4. Data Forensics Audit

### 4.1 Summary
- Datasets examined: 27 sheets across 12 Excel files
- Total signals detected: 47
- CONFIRMED anomalies: N
- EXPLAINED (excluded): M
- INCONCLUSIVE (needs raw data): K

### 4.2 CONFIRMED Anomalies

#### DF-C1 [CONFIRMED]: 两个 NTA 数据集完全相同
- **Location**: Ext Data Fig.4i vs Ext Data Fig.10c
- **Signal**: Pearson r=1.0000, KS p=1.0000, 每个 bin 的值完全匹配
- **Data type**: T1 (仪器直接读数 - NTA)
- **Why CONFIRMED**: 
  - Claimed sources: Fig.4i = U87 cell culture retractosomes,
    Fig.10c = U87 xenograft tumor small EVs
  - Different sources + different isolation methods → impossible to produce
    identical particle size distributions
  - No known technical mechanism can produce this identity
- **Severity**: DEFINITIVE

### 4.3 EXPLAINED (Excluded from Findings)

以下信号被检测到，但经 AI 分析数据生成机制后被排除。每个信号附有排除理由和置信度。

#### DF-E1: Fig 5b BRET ratio 首位小数 91.7% 为 "5"
- **Signal**: 33/36 BRET values have first decimal digit = 5
- **Data type**: T2 (仪器读数比值)
- **AI 分析**: 
  - BRET = Em530nm/Em475nm, G13-CASE 传感器基线 ≈ 0.54-0.58
  - 论文引用的传感器 (Schihada 2021, Sci Signal) 报告 G13-CASE 
    在 HEK293 细胞中的基线 BRET 约为 0.55-0.60
  - 在此窄范围内, 第一位小数必然以 5 为主 (范围 0.50-0.59)
  - 4 出现 1 次 (0.484): 对应 Migs 激活后 BRET 降低 (G13 招募)
  - 6 出现 2 次 (0.605-0.606): 对应 Migs+DHM 拮抗恢复
  - 所有值在传感器的工作范围内 (0.48-0.61)
- **Excluded because**: BRET ratio constrained by sensor biophysics; 
  digit concentration is a mathematical necessity, not data manipulation
- **Confidence**: HIGH

#### DF-E2: Fig 2c/2f 零值集中在特定组
- **Signal**: GPR64 29/48 (60%) zeros, AT1R 22/53 (42%) zeros, 
  ΔPLL 7/53 (13%) zeros, CTF 14/57 (25%) zeros
- **Data type**: T3 (ImageJ Analyze Particles - Total Area)
- **AI 分析**:
  - ImageJ Analyze Particles 在未检测到任何颗粒时输出 Total Area = 0
  - GPR64 和 AT1R 均缺乏 PLL 域 — 论文的核心主张正是 PLL 域是
    诱导 migrasome 形成的必需结构域
  - 零值集中在预期不应产生 migrasome 的实验组, 与生物学假设一致
  - WT (有 PLL 域) 零值 = 0/54
- **Excluded because**: Zero is the correct software output when no 
  particles are detected; concentration in expected groups confirms 
  biological hypothesis rather than indicating data issues
- **Confidence**: HIGH

#### DF-E3: Fig 1b 跨列 Total Area 精确重复值
- **Signal**: 6 个值 (12.869, 23.761, 6.319, 2.951, 18.987, 9.810) 
  各出现 ≥4 次, 跨不同 GPCR 列
- **Data type**: T3 (ImageJ Analyze Particles - Total Area)
- **AI 分析**:
  - Total Area = N_pixels × (μm/pixel)², 像素数是离散整数
  - 离散像素计数意味着 Total Area 的取值空间是离散的, 非真正连续
  - 不同细胞恰好有相同的总像素数是可能的 (尤其是颗粒数量不多时)
  - 作者回应称 Count, Average Size, %Area, Perimeter 在不同重复值间不同
  - 但当前源数据中只有 Total Area 这一个参数, 无法独立验证
- **Excluded because**: Pixel quantization can produce identical Total 
  Area from different cell images — this is a known feature of ImageJ's 
  discrete pixel counting, not necessarily data duplication
- **Confidence**: MEDIUM (needs raw ImageJ CSV with full 5-parameter output to fully exclude)
- **If verification fails** (Count/Average Size also identical): 
  upgrade to CONFIRMED

#### DF-E4: Fig 5a 线扫描整数值重复
- **Signal**: 整数 10 重复 11 次, 11 重复 9 次, 12 重复 5 次
- **Data type**: T1 (仪器直接读数 - 显微镜灰度值)
- **AI 分析**:
  - ImageJ Plot Profile 沿线段输出每个像素的灰度值
  - 背景区域（细胞外）的像素灰度值均匀 (典型 8-18)
  - 重复的整数值全部在 8-18 的背景范围内
  - 相同的灰度值来自图像中不同的物理坐标, 非数据复用
- **Excluded because**: Uniform background pixels produce identical 
  grayscale values in ImageJ line scans — this is inherent to the 
  measurement method
- **Confidence**: HIGH

#### DF-E5: Fig 5b-5e 小数位数 11-12 位混杂
- **Signal**: 198 个值全部 ≥10 位小数, 11 位和 12 位混杂
- **Data type**: T2 (仪器读数的数学运算)
- **AI 分析**:
  - BRET = mean(Em530_i/Em475_i), 每个 cycle 是两个大整数相除
  - SRF-RE = Firefly/Renilla, 同样是除法
  - 除法产生无限/长小数, 3 cycles 取均值进一步增加位数
  - 不同位数是因为各 cycle 的原始分子分母值不同
- **Excluded because**: Division of instrument readings naturally 
  produces long decimals; mixed precision is expected when inputs vary
- **Confidence**: HIGH

#### DF-E6: Fig 3e PTX 列末两位 "54" 富集
- **Signal**: "54" 作为末两位出现 6/53 (11.3%, 预期 ~1%)
- **Data type**: T3 (ImageJ Analyze Particles - Total Area)
- **AI 分析**:
  - 与 DF-E3 相同原理: Total Area = 离散像素数 × 校准因子
  - 特定的像素数会产生以特定数字结尾的面积值
  - 校准因子 (μm/pixel)² 是常数, 导致某些末尾组合系统性出现
- **Excluded because**: Pixel-to-micron conversion with a fixed 
  calibration factor creates digit-level structure in the output; 
  this is a quantization artifact
- **Confidence**: MEDIUM
- **Note**: If the calibration factor can be confirmed from microscope 
  metadata, confidence would be HIGH

### 4.4 INCONCLUSIVE (Requires Raw Data Verification)

#### DF-I1: Fig 1b 跨列 Total Area 重复值 — 需验证其他 ImageJ 参数
- **Issue**: 当前源数据仅包含 Total Area, 无法验证其他参数是否不同
- **Required**: 原始 ImageJ CSV 输出 (含 Count, Average Size, %Area, Perimeter)
- **Verification logic**:
  - 如果 Count/Average Size 在重复值之间不同 → EXPLAINED (像素巧合)
  - 如果所有 5 个参数完全相同 → CONFIRMED (数据复制)
```

### 5.4 判定总表（供 AI 参考）

以下表格总结了不同数据类型下常见信号的判定倾向。**这些是指导而非规则——每个具体案例仍需 AI 独立分析上下文**。

| 信号 | T1 仪器读数 | T2 仪器比值 | T3 ImageJ量化 | T4 归一化 | T5 计数 | T6 连续测量 |
|------|:----------:|:----------:|:------------:|:--------:|:------:|:---------:|
| 首位小数集中 | → 需看范围 | → 极窄范围时正常 | → 量化效应 | → 无需查 | → 无需查 | → 需查 |
| 末两位富集 | → 量化效应 | → 除法效应 | → 校准因子效应 | → 无需查 | → 无需查 | → 需查 |
| 值精确重复 | → 离散时可能 | → 极窄范围时可能 | → 像素离散可解释 | → 1.0/100%正常 | → 小范围正常 | → 需查 |
| 零值集中 | → 无信号时正常 | → N/A | → 无颗粒时正常 | → N/A | → 可能正常 | → 需查 |
| 长小数 | → 仪器精度 | → 除法必然 | → 转换artifact | → 计算artifact | → N/A | → 仪器精度 |
| 跨实验CV差异大 | → 需查 | → 需查 | → 需查 | → 需查 | → 需查 | → 需查 |
| 数据集等同(r=1.0) | → **确认** | → N/A | → **确认** | → N/A | → N/A | → **确认** |

### 5.5 返回协议扩展

在 paper-audit 的返回 JSON 中：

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

## 六、整体风险评级

### 6.1 汇总规则

四个维度独立评级，然后汇总为 overall_risk。

**各维度评级**：

| 级别 | 思路审查 | 干实验审查 | 湿实验审查 | 源数据审查 |
|------|---------|-----------|-----------|-----------|
| LOW | Novel/Extension | 无硬错误，0-1 个红色信号 | 无 Critical 发现 | 无 DEFINITIVE/STRONG 发现 |
| MEDIUM | Replication | 1-3 个 MODERATE 硬错误 + 少量红色信号 | 0 个 Critical + 少量 Advisory | 1-2 个 STRONG，无 DEFINITIVE |
| HIGH | Near-duplicate | 1+ CRITICAL 硬错误 | 1+ Critical 发现 | 1+ DEFINITIVE，或 ≥3 个 STRONG |
| N/A | — | 纯湿实验/临床论文（无干实验） | 纯计算论文（无湿实验） | 无源数据文件可供审查 |

**汇总规则**：

```
取四个维度中最高（最严重）的级别:

  LOW + LOW + LOW + LOW    → LOW
  LOW + MEDIUM + LOW + LOW → MEDIUM
  LOW + HIGH + LOW + LOW   → HIGH
  HIGH + HIGH + HIGH + HIGH → CRITICAL

特殊情况:

  出现 1 个 CRITICAL 维度 + 其他维度 ≥ MEDIUM → CRITICAL
  出现 2 个 HIGH 维度                         → CRITICAL
  源数据审查出现 DEFINITIVE + 其他维度 ≥ MEDIUM → CRITICAL

  只有 1 个维度有结果（其他 N/A）→ 该维度级别即为 overall_risk
```

### 6.2 判定示例

| 思路 | 干实验 | 湿实验 | 源数据 | Overall |
|------|--------|--------|--------|---------|
| Novel (LOW) | 无硬错误 (LOW) | 无问题 (LOW) | 无发现 (LOW) | **LOW** |
| Replication (MEDIUM) | 老旧数据库 (MEDIUM) | N/A | N/A | **MEDIUM** |
| Near-duplicate (HIGH) | 无校正 (CRITICAL) | N/A | N/A | **CRITICAL** |
| Novel (LOW) | 缺校正 (HIGH) | 条带复用 (HIGH) | N/A | **CRITICAL** |
| Novel (LOW) | 无硬错误 (LOW) | N/A | DEFINITIVE | **CRITICAL** |

---

## 七、返回协议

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

**字段说明**：

| 字段 | 说明 |
|------|------|
| `overall_risk` | LOW / MEDIUM / HIGH / CRITICAL |
| `novelty.level` | Novel / Replication / Extension / Near-duplicate |
| `dry_lab.overall_soundness` | LOW / MODERATE / HIGH concern |
| `wet_lab.overall_integrity` | LOW / HIGH concern (有无 Critical 发现) |
| `analysis_dimensions` | 实际审查了哪些维度 |
| `na_dimensions` | 不适用哪些维度（如纯计算论文 → wet_lab = N/A） |
