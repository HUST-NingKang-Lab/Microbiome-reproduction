# Checkpoint 与恢复机制规范


## 目录

- 一、设计目标
- 二、目录结构
- 三、核心文件 Schema
- 四、状态机
- 五、输入变化检测
- 六、恢复扫描
- 七、边界情况处理
- 八、正常中断 vs 异常断开
- 九、跳步执行

## 一、设计目标

1. **每步可恢复** — 任何步骤中断后可以从该步继续
2. **部分完成可续跑** — 逐样本工具中断后续跑剩余样本
3. **分支路径可追溯** — 多工具分支出多条路径，每条路径独立追踪
4. **状态自愈** — 恢复时自动检测不一致并修复
5. **参数可审计** — 每步记录实际使用的参数

---

## 二、目录结构

```
06_output/
  .checkpoint.json                     ← 全局工作流状态（脚本粒度）
  .checkpoint.json.tmp                 ← 原子写入的临时文件
  logs/                                ← 运行日志
    ├── 20260526_143000_fastp.log
    └── ...
  fastp/
    .manifest.json                     ← 逐样本完成状态
    sample_01_fastp_R1.fastq.gz
    sample_01_fastp_R2.fastq.gz
    ...
  bowtie2/
    .manifest.json
    ...
  metaphlan/
    .manifest.json
    species_abundance_metaphlan.tsv
  maaslin2/
    diff_abundance_maaslin2.tsv
  deseq2/
    diff_abundance_deseq2.tsv
  siamcat/
    ml_results_siamcat__from_maaslin2.tsv
    ml_results_siamcat__from_deseq2.tsv
```

**`.status` 文件已删除**——`.checkpoint.json` 已经精确到脚本级别追踪状态，不需要在目录里放冗余标志。

**`.manifest.json` 仅逐样本 CLI 工具需要**——R/Python 分析工具处理整个队列表，不需要逐样本追踪。

---

## 三、核心文件 Schema

### 3.1 .checkpoint.json（全局状态，脚本粒度）

```json
{
  "workflow_id": "paper_xxx",
  "status": "running",
  "current_script": "08_machine_learning_siamcat__from_deseq2",
  "started_at": "2026-05-26 14:00:00",
  "updated_at": "2026-05-26 19:30:00",
  "paired_end": true,
  "sample_count": 180,

  "scripts": {
    "01_quality_control_fastp": {
      "status": "completed",
      "tool_tag": "fastp",
      "canonical_step": "quality_control",
      "branch_from": null,
      "input_from": null,
      "script_path": "05_commands/01_quality_control_fastp.sh",
      "samples_completed": 180,
      "samples_total": 180,
      "started_at": "2026-05-26 14:00:00",
      "completed_at": "2026-05-26 15:45:00",
      "exit_code": 0
    },
    "07_differential_abundance_maaslin2": {
      "status": "completed",
      "tool_tag": "maaslin2",
      "canonical_step": "differential_abundance",
      "branch_from": null,
      "input_from": "metaphlan",
      "script_path": "05_commands/07_differential_abundance_maaslin2.sh",
      "started_at": "2026-05-26 17:00:00",
      "completed_at": "2026-05-26 17:15:00",
      "exit_code": 0
    },
    "07_differential_abundance_deseq2": {
      "status": "completed",
      "tool_tag": "deseq2",
      "canonical_step": "differential_abundance",
      "branch_from": null,
      "input_from": "metaphlan",
      "script_path": "05_commands/07_differential_abundance_deseq2.sh",
      "started_at": "2026-05-26 17:15:00",
      "completed_at": "2026-05-26 17:32:00",
      "exit_code": 0
    },
    "08_machine_learning_siamcat__from_maaslin2": {
      "status": "completed",
      "tool_tag": "siamcat",
      "canonical_step": "machine_learning",
      "branch_from": "maaslin2",
      "input_from": "maaslin2",
      "script_path": "05_commands/08_machine_learning_siamcat__from_maaslin2.sh",
      "started_at": "2026-05-26 17:32:00",
      "completed_at": "2026-05-26 17:55:00",
      "exit_code": 0
    },
    "08_machine_learning_siamcat__from_deseq2": {
      "status": "running",
      "tool_tag": "siamcat",
      "canonical_step": "machine_learning",
      "branch_from": "deseq2",
      "input_from": "deseq2",
      "script_path": "05_commands/08_machine_learning_siamcat__from_deseq2.sh",
      "started_at": "2026-05-26 17:55:00"
    }
  }
}
```

**字段说明**：

| 字段 | 说明 |
|------|------|
| `status` | 全局状态: running / completed / failed / interrupted |
| `current_script` | 当前正在执行的脚本 key |
| `branch_from` | 该脚本所属的上游分支（同 tool_tag 多分支时区分） |
| `input_from` | 输入数据来自哪个上游 tool_tag |
| `samples_completed` / `samples_total` | 仅逐样本工具填写，分析脚本不填 |

### 3.2 .manifest.json（逐样本状态，仅 CLI 工具）

```json
{
  "script_key": "01_quality_control_fastp",
  "tool_tag": "fastp",
  "total_samples": 180,
  "completed_samples": 23,
  "updated_at": "2026-05-26 14:38:15",
  "samples": {
    "sample_001": {
      "status": "completed",
      "output_files": ["sample_001_fastp_R1.fastq.gz", "sample_001_fastp_R2.fastq.gz"],
      "file_sizes": {"sample_001_fastp_R1.fastq.gz": 5245678, "sample_001_fastp_R2.fastq.gz": 5189234},
      "completed_at": "2026-05-26 14:28:00"
    },
    "sample_002": {
      "status": "running",
      "started_at": "2026-05-26 14:38:00"
    },
    "sample_003": {
      "status": "pending"
    }
  }
}
```

**样本状态值**：`pending` | `running` | `completed` | `failed`

**R/Python 分析脚本不生成 .manifest.json**——它们处理合并后的队列丰度表，无逐样本概念。

---

## 四、状态机

```
                    ┌─────────┐
                    │ pending │
                    └────┬────┘
                         │ 开始执行
                         ▼
                    ┌─────────┐
              ┌─────│ running │─────┐
              │     └────┬────┘     │
              │          │          │
         crash/OOM   成功完成    执行失败
              │          │          │
              ▼          ▼          ▼
         (保持running) ┌──────────┐ ┌────────┐
         + partial     │ completed│ │ failed │
         manifest      └──────────┘ └───┬────┘
                                        │
                                  修复后重跑/重试
                                        │
                                        ▼
                                   ┌─────────┐
                                   │ running │ (重新执行)
                                   └─────────┘

特殊情况:
  - running + 所有样本完成 → 自动修复为 completed (crash 在写 checkpoint 前)
  - completed + 上游被重跑 → 状态重置为 pending
  - failed + 用户跳过 → 标记为 skipped
```

### 执行流程

```
Script 开始:
  1. 更新 .checkpoint.json: status=running, started_at=now
  2. 创建该 tool_tag 目录（如不存在）
  3. 执行脚本（输出到该 tool_tag 目录）
  4. 成功: 更新 .checkpoint.json: status=completed, completed_at=now, exit_code=0
  5. 失败: 更新 .checkpoint.json: status=failed, 记录错误日志
  6. Crash: 状态保持 running（恢复时检测到异常）
```

---

## 五、输入变化检测

不使用 `input_hash`（SHA256）。用更简单的**时间戳比较**：

```
恢复时，对每个 pending 脚本:
  读取其 input_from 对应的上游脚本的 completed_at
  if 上游 completed_at > 本脚本 started_at:
    → 上游被重跑过，本脚本输出无效
    → 清空该 tool_tag 目录中该分支的输出文件
    → 重置状态为 pending，重新执行
```

---

## 六、恢复扫描

execution-engine 启动时（无论是正常开始还是中断恢复）：

### 6.1 Step 0 扫描流程

```
1. 检查 .checkpoint.json 是否存在:
   - 不存在 → 首次运行，创建新的
   - 存在 → 验证 JSON 格式
     - 格式错误 → 备份为 .checkpoint.json.corrupt → 重新扫描重建

2. 扫描 06_output/ 下所有 tool_tag 目录:
   for each dir in 06_output/:
     if dir 有 .manifest.json:
       → 读取逐样本状态
     else:
       → 检查预期输出文件是否存在

3. 对比 .checkpoint.json 中的记录与实际情况:

   Case A: checkpoint=completed, 目录存在, .manifest 全 completed
     → 完整有效，跳过

   Case B: checkpoint=running, 目录存在, .manifest 全 completed
     → crash 发生在写 checkpoint 之前
     → 自动标记为 completed

   Case C: checkpoint=running, 目录存在, .manifest 部分完成
     → 部分完成，可续跑剩余样本
     → 将状态为 "running" 的样本输出删除（可能有损坏文件），标记回 "pending"

   Case D: checkpoint=completed, 目录不存在
     → LOST_DATA: 输出文件丢失，需重跑该脚本

   Case E: checkpoint=running, 进程不存活
     → crash
     → 按 .manifest 判断完整性（同 Case B/C）

   Case F: 目录存在但 checkpoint 中无记录
     → 防御性处理：检查输出文件完整性，补充记录

4. 自动修复 .checkpoint.json 中的不一致

5. 确定恢复点:
   → 找到第一个 status != "completed" 的脚本
   → 展示恢复报告给用户确认
```

### 6.2 恢复报告示例

```
[Scanning output directory...]

Script                                          Status
01_quality_control_fastp                        ✅ Completed (180/180)
02_host_decontamination_bowtie2                 ✅ Completed (180/180)
03_taxonomic_profiling_SMG_metaphlan            ✅ Completed (180/180)
07_differential_abundance_maaslin2              ✅ Completed
07_differential_abundance_deseq2                ⚠️ Partial (23/180 — crash, 23 samples lost)
08_machine_learning_siamcat__from_maaslin2      ✅ Completed
08_machine_learning_siamcat__from_deseq2        ❌ Not started
...

Auto-fixes applied:
  - deseq2: 23 "running" samples → cleared & reset to "pending"

Resume from: 07_differential_abundance_deseq2 (157/180 samples remaining)

Proceed with resume? [Y/n/change step]
```

---

## 七、边界情况处理

### 7.1 文件截断检测

crash 后恢复时，.manifest 中状态为 "running" 的样本输出可能有损坏文件。恢复时**直接删除这些样本的输出文件**，重新执行该样本。不做文件完整性检测（如 md5），直接删除重跑更安全。

### 7.2 磁盘空间监控

每个 step 执行前检查可用磁盘空间：

```bash
AVAILABLE=$(df -m "$WORKDIR" | tail -1 | awk '{print $4}')
REQUIRED=$((ESTIMATED_SIZE_MB * 2))   # 2倍安全余量
if [ "$AVAILABLE" -lt "$REQUIRED" ]; then
    echo "WARNING: Insufficient disk space (available: ${AVAILABLE}MB, needed: ${REQUIRED}MB)"
    echo "Pausing workflow."
    # 标记当前脚本仍为 pending，不执行
    # 返回 blocking_issues 给编排器
fi
```

### 7.3 .checkpoint.json 损坏

启动时先验证 JSON 格式：

```bash
python -m json.tool .checkpoint.json > /dev/null 2>&1
if [ $? -ne 0 ]; then
    mv .checkpoint.json .checkpoint.json.corrupt
    # 重新扫描 06_output/ 重建 checkpoint
fi
```

### 7.4 .checkpoint.json 写入原子性

```
写入流程:
  1. 写入 .checkpoint.json.tmp
  2. python -m json.tool .checkpoint.json.tmp > /dev/null (验证格式)
  3. mv .checkpoint.json.tmp .checkpoint.json (原子操作)
  4. 如果 mv 失败 → 保留 .tmp → 下次启动时检测到 .tmp 存在 → 检查其内容 → 优先恢复
```

`.manifest.json` 同样适用原子写入。

---

## 八、正常中断 vs 异常断开

### 8.1 正常中断（Ctrl+C）

```
检测到 SIGINT/SIGTERM:
  → 等待当前子进程完成当前样本
  → 写入 .manifest.json（更新已完成样本）
  → 当前脚本保持 running 状态
  → 输出中断摘要:
    "Workflow interrupted at 07_differential_abundance_deseq2
     Steps completed: 5/8 scripts
     Current partial: 65/180 samples"
```

### 8.2 异常断开（crash/OOM/断网）

```
重新连接后:
  → 执行 Step 0 扫描 + 自动修复（第五节）
  → 展示恢复报告
  → 用户确认后继续
```

---

## 九、跳步执行

```
用户: --from 05_alpha_diversity_vegan

execution-engine:
  1. 确定目标脚本: 05_alpha_diversity_vegan
  2. 检查其 input_from 对应的上游脚本是否 completed
  3. 上游 completed → 验证输入文件存在
     → 可以开始
  4. 上游未 completed → 提示用户:
     "Cannot start from 05_alpha_diversity_vegan.
      Required upstream: 03_taxonomic_profiling_SMG_metaphlan (status: running, 23/180)
      Run upstream first, or use --from with an earlier script."
```
