# Module protocol


## 目录

- 核心约定
- 工作目录
- 模块顺序和依赖
- 统一模块结果
- `paper_meta.yaml` 最小 schema
- 文件写入要求
- 编排决策

## 核心约定

九个模块是同一个 Codex skill 的参考流程，不是可动态调用的嵌套 skill。编排器在当前会话中读取对应模块、执行其步骤、写入约定产物，再更新 `session.yaml`。

模块之间只通过 `workdir` 中的文件交换状态。不要依赖隐藏消息、已安装 skill 目录中的可变文件或不存在的专用工具。

## 工作目录

```text
workdir/
├── session.yaml
├── paper_meta.yaml
├── human_decisions.yaml
├── 01_interpretation/
│   ├── claims.md
│   ├── workflow_graph.md
│   ├── step_details.yaml
│   ├── level3_queue.md
│   ├── methods_completeness.md
│   └── writing_clarity.tsv
├── 02_data_check/
│   ├── data_feasibility_report.md
│   ├── data_status.yaml
│   ├── sample_mapping.tsv
│   ├── extracted_labels.tsv
│   ├── metadata_raw/
│   └── download_log.yaml
├── 03_audit_report/
│   ├── audit_report.md
│   └── audit_status.yaml
├── 04_env_check/
│   ├── env_requirements.md
│   └── env_status.yaml
├── 05_commands/
│   ├── _boilerplate.sh
│   └── generated scripts
├── 06_output/
│   ├── .checkpoint.json
│   ├── logs/
│   └── tool outputs
├── 07_report/
│   └── reproduction_report.md
└── .tmp/
```

不存在的阶段目录按需创建；不要预建空目录树。路径写入 YAML/JSON 时优先使用绝对路径，展示给用户时可使用相对 `workdir` 的路径。

## 模块顺序和依赖

```text
workflow-extractor
  -> data-validator
  -> data-downloader (only after explicit approval)
  -> env-manager
  -> template-generator
  -> execution-engine
  -> report-analyzer
```

附加模块：

- `paper-audit`：依赖 workflow-extractor，可独立或与未执行的复现阶段并列进行。
- `batch-surveyor`：复用 workflow-extractor 的自动模式，不进入完整复现链。

允许回环：

- 输入或步骤提取错误：回到 workflow-extractor。
- metadata 或样本映射不足：回到 data-validator。
- 环境/数据库问题：回到 env-manager，再重新生成受影响脚本。
- 脚本参数错误：回到 template-generator。
- 输出缺失或损坏：execution-engine 重新扫描 checkpoint。

## 统一模块结果

每个阶段结束时在会话状态中记录：

```json
{
  "module": "workflow-extractor",
  "status": "ok",
  "data_type": "SMG",
  "summary": {},
  "artifacts": ["01_interpretation/step_details.yaml"],
  "warnings": [
    {"level": "WARNING", "message": "Database version was not reported"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

约束：

- `status`: `ok`, `blocked`, `error`。
- `next_action`: `proceed`, `human_decision_required`, `retry`, `abort`。
- `artifacts`: 相对 `workdir` 的路径。
- `warnings.level`: `INFO`, `WARNING`, `ERROR`。
- `blocking_issues`: 只有确实无法继续时才非空，并说明需要的输入或权限。

不要只在对话里返回 JSON 而遗漏文件状态；结构化结果和实际产物必须一致。

## `paper_meta.yaml` 最小 schema

```yaml
paper_id: "stable identifier"
paper_title: "title"
doi: null
pmid: null
data_type: "16S"
host: "human"
sample_count: null
sequencing_platform: null
paired_end: null
bioproject_accession: null
canonical_steps:
  - step_id: "S01"
    canonical_name: "quality_control"
    source: "paper"
    reason: "Paper-specific evidence"
    phase: "preprocessing"
```

枚举：

- `data_type`: `16S`, `SMG`, `multi_omics`, `metabolomics`, `other`。
- `host`: `human`, `mouse`, `rat`, `plant`, `soil`, `marine`, `other`。
- `source`: `paper`, `code`, `supplement`, `inferred`, `user`。

每个 canonical step 还应在 `step_details.yaml` 中记录工具、版本、参数、数据库、输入、输出、置信度和上游依赖。

## 文件写入要求

- YAML 和 Markdown 使用 UTF-8。
- JSON 使用 UTF-8、双引号和有效语法。
- TSV 固定表头，字段内的换行和制表符必须转义或清理。
- checkpoint、session 和其他状态文件使用临时文件加原子替换。
- 写入产物后重新读取关键字段，确认文件没有截断或语法损坏。
- 用户提供的 PDF、FASTQ 和 metadata 是只读输入；不得原地修改。

## 编排决策

- `ok + proceed`：记录完成并进入下一模块。
- `blocked + human_decision_required`：说明阻塞证据，获取用户输入后继续同一模块。
- `error + retry`：按错误规范重试；相同路径连续失败两次后停止自动回环。
- `abort`：记录失败状态，保留所有中间产物和日志。

`NOT_FEASIBLE` 不等同于程序错误。数据不可获得时跳过环境、脚本和执行阶段，仍调用 report-analyzer 生成“不可验证”的正式报告。
