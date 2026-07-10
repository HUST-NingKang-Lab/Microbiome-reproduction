# 错误分类与重试策略规范


## 目录

- 一、核心原则
- 二、Shell 脚本规范
- 三、四类错误
- 四、重试策略
- 五、错误回环（编排器 自主判断）
- 六、进度检测（基于 log 文件，非绝对时间）
- 七、错误日志
- 八、错误汇总报告

## 一、核心原则

1. **错误检测前置** — 环境和工具的存在性在运行前由 `env-manager` 验证，不等到执行时报 `command not found`
2. **一个样本出错就停** — 不设容错阈值，出错立刻停止
3. **我们的东西我们修，用户的东西问用户** — 自动修复仅限于 skill 创建的环境和文件
4. **不设绝对时间超时** — 靠 log 文件更新时间判断是否卡死
5. **回环由编排器 自主判断** — 不每次问用户
6. **所有命令输出进 log 文件** — 方便定位问题

---

## 二、Shell 脚本规范

### 2.1 每个生成的 .sh 文件必须包含

```bash
#!/bin/bash
#SBATCH --job-name={step_id}_{tool_tag}
#SBATCH --cpus-per-task={cpu}
#SBATCH --mem={mem_gb}G
#SBATCH --output={log_dir}/%x_%j.log

set -euo pipefail

# ====== 路径解析（兼容 sbatch 和 bash） ======
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORKDIR="$(cd "$SCRIPT_DIR/.." && pwd)"
cd "$WORKDIR" || exit 1

# ====== 激活环境 ======
source $(conda info --base)/etc/profile.d/conda.sh
conda activate {environment}

# ====== 日志配置 ======
LOG_DIR="./06_output/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/$(date +%Y%m%d_%H%M%S)_{step_id}_{tool_tag}.log"
exec 1> >(tee -a "$LOG_FILE")
exec 2>&1

echo "========================================"
echo "Step: {step_id} ({canonical_name})"
echo "Tool: {tool_name} v{version}"
echo "Environment: {environment}"
echo "Started at: $(date)"
echo "CPU: {cpu}"
echo "========================================"

# ====== 实际命令 ======
# [命令内容由 template-generator 的 AI 生成]

EXIT_CODE=$?
if [ $EXIT_CODE -eq 0 ]; then
    echo "Step completed successfully at $(date)"
else
    echo "Step failed with exit code $EXIT_CODE at $(date)"
fi
exit $EXIT_CODE
```

### 2.2 sbatch vs bash 运行模式

```
template-generator 生成脚本后:

User chooses execution mode:
  [a] sbatch submit  → sbatch scripts/03_taxonomic_profiling.sh
  [b] bash run       → bash scripts/03_taxonomic_profiling.sh
  [c] output only    → 只生成脚本，用户自行处理

脚本本身是同一份，兼容两种模式:
  - sbatch 模式: #SBATCH 行生效，自动分配资源
  - bash 模式: #SBATCH 行是注释，被忽略
```

### 2.3 CPU 默认值

```
默认: cpu = 1
用户可在运行时指定: --cpu 8
用户指定后写入 paper_meta.yaml，所有 .sh 脚本统一使用
```

---

## 三、四类错误

### 3.1 错误类型

| 类型 | 定义 | 重试 | 需要用户 | 示例 |
|------|------|:--:|:--:|------|
| **RECOVERABLE** | 暂时性错误，可自行恢复 | 3次 | 否 | 网络超时、临时 I/O 错误 |
| **FIXABLE** | 可通过调整参数/资源修复 | 1次 | 视情况 | OOM、磁盘满、缺包、权限 |
| **PARAMETER_ERROR** | 输入/配置错误 | 0次 | 是 | 文件路径错误、参数非法、格式不匹配 |
| **FATAL** | 不可恢复的系统级错误 | 0次 | 是 | segfault、数据库损坏、硬件故障 |

### 3.2 说明：command not found 不会出现

`env-manager` 在运行前通过 `conda env list` 验证所有环境的可用性。
如果环境不存在 → 在 `env-manager` 阶段就创建了，不会走到执行阶段。
因此 `command not found` 不属于我们的错误类型——它是被前置消灭的错误。

### 3.3 识别方式

通过 **退出码 + stderr 模式匹配** 联合识别：

```yaml
error_detection:

  # === RECOVERABLE ===
  recoverable:
    patterns:
      - "Connection refused"
      - "Connection reset"
      - "timed out"
      - "Network is unreachable"
      - "Could not resolve host"
      - "Temporary failure in name resolution"
      - "curl: .* transfer closed"
      - "wget: .* unable to resolve host"
      - "Resource temporarily unavailable"
      - "Download incomplete"
      - "Broken pipe"

  # === FIXABLE ===
  fixable:
    exit_codes: [137]               # SIGKILL (OOM)
    patterns:
      # 资源问题
      - "cannot allocate memory"
      - "MemoryError"
      - "std::bad_alloc"
      - "Killed"                    # OOM killer
      - "No space left on device"
      - "Disk quota exceeded"
      # 包/库缺失 — 仅在 skill 创建的 conda 环境中自动修复
      - "ModuleNotFoundError"
      - "there is no package called"
      - "lib.*cannot open shared object"
      # 权限问题 — 仅在 workdir 下的文件中自动修复
      - "Permission denied"

  # === PARAMETER_ERROR ===
  parameter_error:
    exit_codes: [1, 2]
    patterns:
      - "No such file or directory"
      - "cannot access"
      - "does not exist"
      - "invalid option"
      - "unrecognized arguments"
      - "Invalid value"
      - "out of range"
      - "argument.*required"
      - "expected.*argument"
      - "file format.*not recognized"
      - "unknown file type"
      - "not a valid.*file"
      - "truncated.*file"
      - "unexpected end of file"
      - "Input file.*empty"
      - "0 sequences"

  # === FATAL ===
  fatal:
    exit_codes: [134, 136, 139, 141, 143]
    patterns:
      - "Segmentation fault"
      - "core dumped"
      - "Bus error"
      - "Illegal instruction"
      - "Aborted"
      - "corrupted database"
      - "database.*corrupt"
      - "checksum mismatch"
      - "Assertion.*failed"
      - "internal error"
      - "Please report this bug"
      - "I/O error"
```

### 3.4 模式匹配优先级

```
FATAL > PARAMETER_ERROR > FIXABLE > RECOVERABLE
```

---

## 四、重试策略

### 4.1 样本出错：立即停止

```
一个样本出错 → 立即停止整个步骤，不等其他样本完成

原因:
  - 如果这是一个系统性错误，继续跑其他样本是浪费时间
  - 如果是数据问题，需要用户确认后才能决定是跳过还是修复
  - log 文件已经记录了完整的错误信息
```

### 4.2 RECOVERABLE — 自动重试

```
max_retries: 3
backoff: exponential (1min → 5min → 15min)

on_each_failure:
  - 记录警告到 log 文件
  - 等待 backoff 时间后重试

on_final_failure (3次耗尽):
  - 升级为用户通知
  - 展示: "Step X: 3 retries exhausted. [最后一次错误信息]"
  - 选项: [retry from scratch] [skip step] [abort]
```

### 4.3 FIXABLE — 自动修复边界

```
我们创建的 conda 环境 → 自动修复
  缺包:
    conda activate {env}
    conda install -c conda-forge -c bioconda {missing_package}
    → 重试
  缺系统库:
    conda activate {env}
    conda install -c conda-forge {missing_lib}
    → 重试

我们创建的 workdir 下的文件 → 自动修复
  权限问题:
    chmod -R u+w {workdir}/06_output/
    → 重试

使用者提供的文件/路径 → 询问用户
  raw_data 目录的权限问题:
    → 停止，提示用户检查: "Permission denied on raw data. Check file permissions."
  磁盘满:
    → 停止，提示用户: "Disk full. Please free space and retry."
  OOM (线程调优):
    → 将 cpu 减半，如果用户未指定则默认 cpu=1
    → 如果已是最小值(1)仍 OOM → 停止，提示用户增加内存
    注意: 此处不改用户指定的 cpu 值，只调整运行时的 --nproc/--threads
```

### 4.4 PARAMETER_ERROR — 不重试，诊断后回环

```
on_detection:
  1. 停止当前命令
  2. 从 log 文件提取错误上下文
  3. AI 诊断根因:
     
     文件路径错误 → 可能是上游步骤未完成或输出命名不匹配
     → 编排器 回环到 execution-engine Step 0（重新扫描上游输出）
     
     参数值非法 → 可能是模板生成有问题或 Level 3 决策冲突
     → 编排器 回环到 template-generator（修正参数后重新生成脚本）
     
     文件格式不匹配 → 可能是上游工具产生了非预期格式
     → 编排器 检查 step_details.yaml 中定义的输出格式，对比实际文件
  
  4. 生成诊断报告展示给用户:
     
     "PARAMETER ERROR at Step X [step_name]
      
      Error: [原始错误信息]
      Diagnosis: [AI 诊断的根因]
      Auto-action: [自动回环路径]
      
      Proceed with auto-fix? [Y/n/manual]"
```

### 4.5 FATAL — 不重试

```
on_detection:
  1. 保存完整错误日志
  2. 展示:
     
     "FATAL ERROR at Step X [step_name]
      
      Error: [原始错误信息]
      Exit code: [N]
      
      Options:
        [a] Reinstall environment (env_xxx) and retry
        [b] Use alternative tool [alt]
        [c] Skip step (may break downstream)
        [d] Abort workflow
      
      Your choice:"
```

---

## 五、错误回环（编排器 自主判断）

### 5.1 回环决策表

编排器 收到 execution-engine 的错误返回后，根据以下规则自主决定回环路径，不需要每次问用户：

| 错误类型 | 根因 | 回环路径 |
|---------|------|---------|
| RECOVERABLE (耗尽) | 网络/临时错误 | 不自动回环，询问用户 |
| FIXABLE | OOM | execution-engine 内部调整线程重试 |
| FIXABLE | 我们的环境缺包/库 | env-manager (修复环境) → template-generator (重新生成) → execution-engine |
| FIXABLE | 我们的文件权限 | execution-engine 内部 chmod 重试 |
| FIXABLE | 用户文件/磁盘/权限 | 不自动回环，询问用户 |
| PARAMETER_ERROR | 上游文件缺失 | execution-engine Step 0 (重新扫描) |
| PARAMETER_ERROR | 参数生成错误 | template-generator |
| PARAMETER_ERROR | Level 3 决策冲突 | human_decisions 重新确认 → template-generator |
| FATAL | 工具 segfault | env-manager (重建环境) → template-generator → execution-engine |
| FATAL | 数据库损坏 | env-manager (重下数据库) → execution-engine |

### 5.2 自动回环的例外

以下情况不自动回环，展示给用户确认：
- 同一回环路径已被执行过 2 次仍然失败
- 回环涉及破坏性操作（重建环境会删除旧环境）
- FATAL 类型错误

### 5.3 回环时携带的诊断信息

```json
{
  "skill": "execution-engine",
  "status": "error",
  "error_type": "PARAMETER_ERROR",
  "failed_step": "04_functional_profiling",
  "failed_sample": "sample_023",
  "diagnosis": {
    "root_cause": "Upstream output file not found",
    "missing_file": "species_abundance_metaphlan.tsv",
    "expected_from_step": "03_taxonomic_profiling"
  },
  "auto_loopback": {
    "target_skill": "execution-engine",
    "target_action": "rescan",
    "reason": "重新扫描上游步骤输出，确定文件是否存在"
  }
}
```

---

## 六、进度检测（基于 log 文件，非绝对时间）

### 6.1 不设绝对时间超时

不设 "超过 N 小时就杀死进程"。微生物组分析的步骤时间差异巨大（几分钟到几天），设置固定超时没有意义。

### 6.2 log 文件更新检测

```
检测频率:
  - 运行前 10 分钟: 每 1 分钟检查一次 log 文件更新时间
  - 10 分钟后: 每 1 小时检查一次 log 文件更新时间

检测逻辑:
  
  情况 A: log 文件正常更新
    → 进程在运行，有输出产生
    → 正常，继续等待
  
  情况 B: log 文件在过去 2 个检测周期内无更新
    → 检查进程是否存活:
        if 进程存在:
          → 可能卡在某一步（工具内部计算无输出是正常的）
          → 只记录检测日志，不中断
          → 持续监控（保持当前检测频率）
        if 进程不存在:
          → 进程已退出但 .checkpoint.json 未更新 → crash
          → 走异常恢复流程:
            → 检查 exit code（如果可获取）
            → 检查 .manifest.json 判断哪些样本已完成
            → 标记 checkpoint 中该脚本状态为 "crashed"
            → 展示恢复报告
  
  情况 C: log 文件在过去 6 小时无更新 + 进程存活
    → 长时间无输出，可能卡死
    → 警告用户: "Step X: no output for 6 hours. Process may be stuck."
    → 选项: [continue waiting] [check process] [kill and diagnose]
    → 不自动 kill，等用户决定
```

### 6.3 特殊工具处理

```
某些工具确实长时间无输出（如 MEGAHIT 组装、大规模 BLAST）:
  → 通过检查进程是否存在 + CPU 使用率判断
  → 如果进程存在且 CPU > 0%: 正常运行中
  → 如果进程存在但 CPU = 0% 超过 30 分钟: 可能卡死
  → 如果进程不存在: crash
```

---

## 七、错误日志

### 7.1 日志文件结构

```
workdir/<paper_name>/
├── 05_commands/
│   └── 01_quality_control_fastp.sh
│
├── 06_output/
│   ├── logs/                           # 集中存放所有脚本的运行 log
│   │   ├── 20260525_143000_quality_control_fastp.log
│   │   ├── 20260525_154500_host_decontamination_bowtie2.log
│   │   └── ...
│   ├── .errors.jsonl                   # 全局错误汇总
│   ├── .checkpoint.json                # 全局执行状态
│   └── fastp/                          # tool_tag 目录
│       ├── .manifest.json              # 逐样本状态
│       └── [output files...]
```

### 7.2 .errors.jsonl 格式

每行一条 JSON，追加写入：

```json
{"ts":"2026-05-25T20:15:30","step":"04_func","sample":"sample_023","type":"RECOVERABLE","exit":null,"stderr":"Connection timed out","retry":1,"action":"retry_with_backoff","backoff_s":300}
{"ts":"2026-05-25T20:20:35","step":"04_func","sample":"sample_023","type":"RECOVERABLE","exit":null,"stderr":"Connection timed out","retry":2,"action":"retry_with_backoff","backoff_s":900}
{"ts":"2026-05-25T20:35:40","step":"04_func","sample":"sample_023","type":"RECOVERABLE","exit":null,"stderr":"Connection timed out","retry":3,"action":"exhausted","next":"notify_user"}
```

---

## 八、错误汇总报告

execution-engine 完成后，每个步骤有最终状态：

```
Step 1: quality_control           ✅ Completed (180/180)
Step 2: host_decontamination      ✅ Completed (180/180)
Step 3: taxonomic_profiling       ✅ Completed (180/180)
Step 4: functional_profiling      ⚠️ Completed with recoverable errors
        Recoverable retries: 14/14 successful
Step 5: diversity_analysis        ❌ Failed (FATAL: segfault in vegan::diversity)
        Action taken: user chose to skip
```

这份摘要直接写入最终复现报告的第 5 节（EXECUTION LOG）。
