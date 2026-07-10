# execution-engine


## 目录

- 职责
- 输入
- 输出
- 一、执行流程总览
- 二、Step 0: 启动扫描
- 三、执行模式
- 四、单脚本执行流程
- 五、错误处理与回环
- 六、Checkpoint 管理
- 七、进度监控
- 八、中断处理
- 九、返回协议
- 设计规范

## 职责

按顺序执行 `05_commands/` 下的脚本，管理 checkpoint，处理错误、中断恢复和分支路径调度。全部串行执行，默认 1 核。

## 输入

- `workdir`：工作目录绝对路径（通过 args 传入）
- 从 workdir 读取：
  - `paper_meta.yaml` → paired_end, sample_count
  - `05_commands/*.sh` → 执行脚本列表
  - `06_output/.checkpoint.json` → 恢复时读取
- 用户指定：
  - `raw_data_path` → 原始数据路径（首次运行）
  - `--from <script_key>` → 从指定脚本开始
  - `--cpu N` → CPU 核心数（默认 1）

## 输出

```
06_output/
  .checkpoint.json
  logs/
  {tool_tag}/
    .manifest.json          ← 仅逐样本 CLI 工具
    [output files...]
```

---

## 一、执行流程总览

```
execution-engine 收到 action=execute
         │
         ▼
┌─────────────────────────────────────────────┐
│ Step 0: 启动扫描                            │
│   - 首次运行 → 检测 PE/SE，统计样本数         │
│   - 恢复运行 → 扫描 06_output/，重建状态      │
│   - 确定执行起点                             │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 遍历 05_commands/*.sh (按文件名排序)          │
│   对每个脚本:                                │
│   ├─ 已经是 completed → 跳过                 │
│   ├─ pending/failed/running → 执行           │
│   │   ├─ 执行前: 检查输入文件 + 磁盘空间       │
│   │   ├─ 执行中: 写 checkpoint + .manifest   │
│   │   ├─ 成功: 标记 completed                │
│   │   └─ 失败: 错误分类 → 重试/回环/暂停      │
│   └─ 同 step 多分支 → 顺序执行每个分支         │
└──────────┬──────────────────────────────────┘
           │
           ▼
      返回给编排器
```

---

## 二、Step 0: 启动扫描

### 2.1 首次运行

```
1. raw_data_path 存在:
   → ls raw_data_path 检测:
     - PE/SE: 查找 _R1.fastq.gz / _R2.fastq.gz 配对
     - 样本数: 按 _R1 文件去重计数
   → 写入 paper_meta.yaml: paired_end, sample_count

2. 创建 06_output/ 和 06_output/logs/ 目录

3. 列出 05_commands/*.sh → 初始化 .checkpoint.json
   - 解析脚本名: {step_order}_{canonical_step}_{tool_tag}.sh
   - 解析分支: __from_{upstream_tool}
   - 全部初始状态: pending

4. 从第一个脚本开始执行
```

### 2.2 恢复运行（.checkpoint.json 存在）

```
1. 验证 JSON 格式:
   - python -m json.tool → 格式正确 → 继续
   - 格式错误 → 备份为 .checkpoint.json.corrupt → 重新扫描重建

2. 扫描 06_output/ 下所有 tool_tag 目录:
   for each 目录:
     if .manifest.json 存在:
       → 读取逐样本状态
     else:
       → 检查预期输出文件是否存在

3. 对比 .checkpoint.json 与实际:

   Case A: checkpoint=completed, 目录存在, .manifest 全completed
     → 完整有效，跳过

   Case B: checkpoint=running, .manifest 全completed
     → crash 在写 checkpoint 前 → 自动标记 completed

   Case C: checkpoint=running, .manifest 部分完成
     → 可续跑 → 删除 "running" 样本的输出文件 → 标记回 "pending"

   Case D: checkpoint=completed, 目录不存在
     → LOST_DATA → 标记 pending 重跑

   Case E: checkpoint=running, 进程不存在
     → crash → 按 .manifest 判断（同 B/C）

   Case F: 目录存在但 checkpoint 无记录
     → 防御性补充

4. 自动修复 .checkpoint.json

5. 输入变化检测:
   for each completed script:
     if 上游 completed_at > 本脚本 started_at:
       → 清空目录 → 重置为 pending

6. 找到第一个 status != "completed" 的脚本 → 恢复起点

7. 展示恢复报告，用户确认后继续
```

### 2.3 用户指定起始脚本

```
--from 05_alpha_diversity_vegan

1. 确认该脚本在校验点记录中
2. 检查其 input_from 对应的上游是否 completed
3. 上游 completed → 从该脚本开始
4. 上游未完成 → 提示用户并拒绝
```

---

## 三、执行模式

### 3.1 全部串行

所有脚本按文件名顺序依次执行，默认单核。同一 canonical step 内有多个分支脚本时，按顺序逐一执行。

```
01_quality_control_fastp.sh
02_host_decontamination_bowtie2.sh
03_taxonomic_profiling_SMG_metaphlan.sh
07_differential_abundance_maaslin2.sh
07_differential_abundance_deseq2.sh
07_differential_abundance_ancombc.sh
08_machine_learning_siamcat__from_maaslin2.sh
08_machine_learning_siamcat__from_deseq2.sh
08_machine_learning_siamcat__from_ancombc.sh
08_machine_learning_rf__from_maaslin2.sh
08_machine_learning_rf__from_deseq2.sh
08_machine_learning_rf__from_ancombc.sh
...
```

### 3.2 CPU 核心

- 默认 1 核
- 用户 `--cpu N` 指定后，所有脚本使用该值
- 写入 paper_meta.yaml，template-generator 生成脚本时使用

### 3.3 分支路径

当一个 canonical step 有多个工具（如 differential_abundance 同时有 maaslin2 + deseq2 + ancombc），每个工具产出独立结果到各自的 tool_tag 目录。下游 step 会生成多个分支脚本（`__from_{upstream_tool}`），每个分支使用不同的上游输入。

全部串行，全部分析结果保留，不做结果选择。

---

## 四、单脚本执行流程

### 4.1 执行前检查

```
对每个脚本，执行前:
  ├─ 检查上游输入文件是否存在 (size > 0)
  │   - 不存在 → PARAMETER_ERROR，停止
  ├─ 检查磁盘空间
  │   - 可用 < 预估大小 × 2 → WARNING，暂停等待用户处理
  └─ 更新 .checkpoint.json: status=running, started_at=now
```

### 4.2 逐样本 CLI 工具

```
1. 创建 tool_tag 目录
2. 运行 .sh 脚本
3. 脚本内部逐样本循环
   - 每完成一个样本: 更新 .manifest.json（原子写入 .tmp → mv）
4. 全部完成:
   → .checkpoint.json: status=completed, samples_completed=N
   → .manifest.json: 所有样本 completed
```

### 4.3 R/Python 分析工具

```
1. 创建 tool_tag 目录
2. 运行 .sh 脚本（调用 .R 或 .py）
3. 完成:
   → .checkpoint.json: status=completed
   → 不生成 .manifest.json
```

### 4.4 执行后

```
成功:
  → .checkpoint.json: status=completed, completed_at=now, exit_code=0
  → 继续下一个脚本

失败:
  → .checkpoint.json: status=failed, 记录错误信息
  → 错误分类（见第五节）
```

---

## 五、错误处理与回环

### 5.1 四类错误

| 类型 | 定义 | 重试 | 处理 |
|------|------|:--:|------|
| **RECOVERABLE** | 暂时性错误（网络超时等） | 最多 3 次 | 指数退避重试，最后一次失败 → 通知用户 |
| **FIXABLE** | 可通过调整参数/资源修复 | 1 次 | 先自动修复 → 重试。修复失败 → 通知用户 |
| **PARAMETER_ERROR** | 输入/配置错误 | 0 次 | 诊断根因 → 回环到对应模块 |
| **FATAL** | 不可恢复的系统级错误 | 0 次 | 保存日志 → 展示给用户 → 等待决策 |

### 5.2 错误识别

通过退出码 + stderr 模式匹配联合识别。优先级：FATAL > PARAMETER_ERROR > FIXABLE > RECOVERABLE。

### 5.3 回环路径

| 根因 | 回环目标 |
|------|---------|
| 环境缺失/损坏 | env-manager → template-generator → execution-engine |
| 脚本参数错误 | template-generator → execution-engine |
| Level 3 决策冲突 | 编排器 收集新决策 → template-generator → execution-engine |
| 数据库损坏 | env-manager → execution-engine |

### 5.4 自动回环边界

以下情况不自动回环，展示给用户确认：
- 同一回环路径已执行 2 次仍然失败
- 回环涉及破坏性操作（如重建环境）
- FATAL 类型错误

### 5.5 一个样本出错就停

逐样本工具中任一样本失败 → 立即停止整个脚本，不继续处理后续样本。原因：
- 如果错误是系统性的，继续跑浪费资源
- 如果是数据问题，需用户确认后才能决定

---

## 六、Checkpoint 管理

### 6.1 三文件分工

| 文件 | 位置 | 粒度 | 用途 |
|------|------|:--:|------|
| `.checkpoint.json` | `06_output/` | 脚本级别 | 全局执行状态、时间戳、进度 |
| `.manifest.json` | `06_output/{tool_tag}/` | 样本级别 | 逐样本完成状态（仅 CLI 工具） |
| `.checkpoint.json.tmp` | `06_output/` | — | 原子写入临时文件 |

### 6.2 原子写入

所有 JSON 文件写入流程：
```
1. 写入 .xxx.json.tmp
2. python -m json.tool .xxx.json.tmp 验证格式
3. mv .xxx.json.tmp .xxx.json
```

### 6.3 输入变化检测

不计算 hash。比较时间戳：上游 `completed_at` > 本脚本 `started_at` → 上游被重跑 → 本脚本输出失效 → 重跑。

### 6.4 恢复时的文件清理

manifest 中状态为 "running" 的样本输出直接删除（可能有截断/损坏），重新执行样本。

## 七、进度监控

### 7.1 基于 log 文件

不设绝对时间超时。通过 log 文件更新时间判断进程是否存活：

```
- 运行前 10 分钟: 每 1 分钟检查 log 更新时间
- 10 分钟后: 每 1 小时检查 log 更新时间

检测逻辑:
  log 正常更新 → 正常，继续等待
  log 在 2 个周期内无更新 + 进程存活 → 可能卡住，记录检测日志但不中断
  log 在 6 小时内无更新 + 进程存活 → 警告用户，不自动 kill
  log 无更新 + 进程不存活 → crash，走恢复流程
```

### 7.2 特殊工具

MEGAHIT 组装、大规模比对等工具确实长时间无输出。额外检查 CPU 使用率：
- 进程存在 + CPU > 0% → 正常运行
- 进程存在 + CPU = 0% 超过 30 分钟 → 可能卡死

---

## 八、中断处理

### 8.1 正常中断（Ctrl+C）

```
1. 等待当前子进程完成当前样本
2. 写入 .manifest.json（更新已完成的样本）
3. 当前脚本保持 running 状态
4. 输出中断摘要
```

### 8.2 异常断开（crash/OOM）

```
重新连接后:
  1. 执行 Step 0 扫描 + 自动修复
  2. 展示恢复报告
  3. 用户确认后继续
```

---

## 九、返回协议

```json
{
  "skill": "execution-engine",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 15,
    "scripts_failed": 0,
    "scripts_skipped": 0,
    "total_runtime_hours": 22.5
  },
  "artifacts": [
    "06_output/.checkpoint.json",
    "06_output/fastp/sample_*_fastp_*.fastq.gz",
    "06_output/metaphlan/species_abundance_metaphlan.tsv",
    "06_output/vegan/alpha_diversity_vegan.tsv",
    "06_output/maaslin2/diff_abundance_maaslin2.tsv",
    "06_output/deseq2/diff_abundance_deseq2.tsv",
    "06_output/siamcat/ml_results_siamcat__from_maaslin2.tsv",
    "06_output/siamcat/ml_results_siamcat__from_deseq2.tsv"
  ],
  "warnings": [
    {"level": "INFO", "message": "3 RECOVERABLE errors retried successfully"}
  ],
  "next_action": "proceed"
}
```

### 错误返回

```json
{
  "skill": "execution-engine",
  "status": "error",
  "data_type": "SMG",
  "summary": {
    "scripts_total": 15,
    "scripts_completed": 7,
    "scripts_failed": 1,
    "failed_script": "07_differential_abundance_deseq2",
    "error_type": "PARAMETER_ERROR",
    "diagnosis": "Input file not found: species_abundance_metaphlan.tsv"
  },
  "warnings": [
    {"level": "ERROR", "message": "07_differential_abundance_deseq2 failed"}
  ],
  "next_action": "retry",
  "auto_loopback": {
    "target_skill": "execution-engine",
    "target_action": "rescan",
    "reason": "Re-scan upstream output to verify file existence"
  }
}
```

---

## 设计规范

- `module-protocol.md` — 模块 数据协议、workdir schema、返回格式
- `checkpoint-spec.md` — Checkpoint 文件 Schema、恢复逻辑、边界情况
- `error-handling.md` — 错误分类、重试策略、回环决策
