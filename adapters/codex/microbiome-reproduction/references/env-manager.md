# env-manager


## 目录

- 职责
- 输入
- 输出
- 一、环境命名规范
- 二、核心流程
- 三、环境检测与匹配
- 四、环境创建（Recipe 执行）
- 五、安装失败处理（conda → mamba → AI 动态分析）
- 六、R/Python 共享环境
- 七、数据库管理
- 八、工具验证
- 九、环境状态报告
- 十、返回协议
- 设计规范
- 配置文件参考

## 职责

管理 conda 环境的检查、创建、验证，以及参考数据库的下载和配置。从 `step_details.yaml` 读取工具需求，从 `pool.yaml` 读取 recipe 和数据库信息，输出完整的环境状态报告。

**核心原则：`conda env list` 只用于发现候选环境；环境可用性必须由工具版本和最小健康检查确认。recipe 是环境创建的默认方案，执行前需用户授权。**

## 输入

- `workdir`：工作目录绝对路径（通过 args 传入）
- 从 workdir 读取：
  - `paper_meta.yaml` → 获取 `data_type`、`canonical_steps`
  - `01_interpretation/step_details.yaml` → 获取每步需要的工具、版本、数据库
- 参考文件：
  - `pool.yaml` → 环境的 recipe 命令 + 工具元数据
  - `databases.yaml` → 默认数据库列表

## 输出

```
04_env_check/
├── env_requirements.md    # 人类可读环境需求报告
└── env_status.yaml        # 机器可读环境状态
```

---

## 一、环境命名规范

### 1.1 格式

```
env_<tool>_<major>_<minor>

示例：
  env_metaphlan_4_0       # MetaPhlAn 4.0.6
  env_fastp_0_23          # fastp 0.23.4
  env_qiime2_2024_2       # QIIME2 2024.2
  env_r_microbiome_4_3    # R 4.3 + microbiome packages
```

### 1.2 版本号与环境名的关系

数据处理工具的版本号**必须与环境名精确对应**：
- `env_fastp_0_23` → fastp 主版本 0.23.x
- 环境名中的版本号提取为 major.minor：`0_23` → `0.23`

### 1.3 解析规则

从 `conda env list` 的输出中识别以 `env_` 前缀命名的环境，解析出工具名和版本。R 共享环境（`env_r_microbiome_4_3`）通过环境名中是否包含 `r_microbiome` 来识别。

---

## 二、核心流程

```
env-manager 收到 action=check
         │
         ▼
┌─────────────────────────────────────────────┐
│ 1. 读取输入                                  │
│    - paper_meta.yaml                        │
│    - 01_interpretation/step_details.yaml    │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 2. 解析每个 step 需要的工具+版本              │
│    - canonical_name == NOT_IN_POOL → 跳过      │
│    - 有版本 → 精确匹配（如 MetaPhlAn 4.0）    │
│    - 无版本 → pool.yaml 默认版本              │
│    - 工具不在 pool → AI 搜索 conda/mamba      │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 3. 对每个工具：检查环境是否存在               │
│    conda env list | grep env_<tool>_X_Y     │
│                                             │
│    ├─ 存在 → 验证工具可用性                   │
│    │   ├─ standalone 工具 → --version        │
│    │   └─ db-dependent 工具 → 检查数据库绑定  │
│    │                                        │
│    └─ 不存在 → 执行 recipe 创建              │
│        ├─ 成功 → 验证（同上）                 │
│        └─ 失败 → AI 介入分析（见第五节）       │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 4. 数据库检查                               │
│    - 整理所有 step 需要的数据库               │
│    - 判断类型：runtime_path / pre_bind /     │
│      self_install（见第七节）                │
│    - 检查是否存在 + 文件大小                  │
│    - 论文版本 ≠ 默认 → AI 查找下载地址        │
└──────────┬──────────────────────────────────┘
           │
           ▼
┌─────────────────────────────────────────────┐
│ 5. 生成报告                                 │
│    - 04_env_check/env_requirements.md       │
│    - 04_env_check/env_status.yaml           │
│    - 汇总 warnings + blocking_issues        │
└──────────┬──────────────────────────────────┘
           │
           ▼
      返回给编排器
```

---

## 三、环境检测与匹配

### 3.1 扫描现有环境

```bash
conda env list
```

从输出中提取所有 `env_` 前缀的环境名。这是唯一的数据来源，不维护独立注册表。

### 3.2 按场景匹配

**场景 1：环境已存在**

```
论文需要: MetaPhlAn 4.0
conda env list → env_metaphlan_4_0 存在
→ 直接使用，零操作
```

**场景 2：环境不存在，pool.yaml 有 recipe**

```
论文需要: MetaPhlAn 4.0
conda env list → 无 env_metaphlan_4_0
pool.yaml environments.env_metaphlan_4_0.recipe → 存在
→ 执行 recipe 创建环境（见第四节）
```

**场景 3：论文指定了 pool 中不存在的工具/版本**

```
论文需要: MetaPhlAn 3.0（pool 只有 4.0）
步骤:
  1. AI 搜索 conda search metaphlan=3.0 是否可用
  2. 可用 → AI 生成 recipe 创建 env_metaphlan_3_0
  3. 不可用 → 版本降级（场景 4）
```

**场景 4：conda 无该版本 → 降级**

```
论文需要: MetaPhlAn 2.8
conda search metaphlan=2.8 → 不可用
→ AI 判断降级到 pool 默认版 4.0.6
→ 使用 env_metaphlan_4_0
→ 记录 warning: "MetaPhlAn 2.8 not available, using 4.0.6"
```

**场景 5：论文未指定版本**

```
论文: "MetaPhlAn was used"（无版本）
→ 使用 pool.yaml 中 MetaPhlAn 默认版本: 4.0.6
→ 目标环境: env_metaphlan_4_0
→ 按场景 1/2 处理
```

**场景 6：新工具不在 pool 中**

```
论文: "ToolX was used"
pool.yaml → ToolX 不在 tools 中
→ AI 搜索 conda search toolx
→ 可用 → AI 生成 recipe + 环境名 + 建议更新 pool.yaml
→ 不可用 → AI 判断是否有替代工具
```

---

## 四、环境创建（Recipe 执行）

### 4.1 Recipe 来源

所有环境的安装命令来自 `pool.yaml` 的 `environments` section：

```yaml
environments:
  env_fastp_0_23:
    recipe: "conda create -n env_fastp_0_23 -c bioconda -c conda-forge fastp=0.23.4 multiqc=1.21 -y"
```

### 4.2 Recipe 执行规则

- **数据处理工具**：版本精确写死，与环境名匹配。如 `fastp=0.23.4`（不是 `fastp>=0.23`）
- **R/Python 共享环境**：基础环境（r-base / python）写主版本号，包不写死版本，让包管理器自行处理兼容性
- Recipe 是死命令，env-manager 拿到后直接执行
- 新工具（场景 6）的 recipe 由 AI 查询 conda 后生成，但必须遵守 4.4 的约束

### 4.3 安装失败处理

详见第五节。

### 4.4 Recipe 生成强制约束

AI 生成环境 recipe 时，以下规则不可违反：

**版本规则**：
- 数据处理工具：版本精确固定。`fastp=0.23.4`，禁止 `fastp>=0.23`
- R/Python 共享环境：基础版本固定（`python=3.11`），包不写死版本
- 环境名和工具版本必须对应：`env_fastp_0_23` → `fastp=0.23.4`

**Channel 规则**：
- 优先 `-c bioconda -c conda-forge`
- 不得使用 `-c defaults` 作为主 channel
- 工具仅在特定 channel 时（如 qiime2）才使用专用 channel

**禁止在 recipe 中包含**：
- 数据库下载/安装命令（属于 env-manager 第七节数据库管理）
- 交互式确认（必须有 `-y`）
- 系统级包（`apt install`、`yum install`）

---

## 五、安装失败处理（conda → mamba → AI 动态分析）

### 5.1 流程

```
Recipe 执行失败
  │
  ├─ 1. conda 重试（原命令再跑一次）
  │     ↓ 失败
  ├─ 2. mamba create（同样包，用 mamba 解依赖）
  │     ↓ 失败
  ├─ 3. AI 介入分析错误日志
  │     - 分析是依赖冲突、glibc 不兼容、channel 不存在等问题
  │     - 根据具体错误类型尝试针对性修复
  │     - 可自行决定修复策略（不限步骤数）
  │     ↓ 修复失败
  └─ 4. 提示用户手动干预
        - 展示完整错误日志
        - 展示 AI 已尝试的修复步骤
        - 建议可能的解决方向
```

### 5.2 AI 分析的常见方向（提示，非硬性步骤）

- 依赖冲突 → 调整包版本或放宽约束
- channel 缺失 → 搜索正确的 channel
- glibc 版本不兼容 → 尝试降级相关包或使用旧版 conda-forge
- Python/R 版本不兼容 → 调整基础环境版本

这些只是 AI 排查的提示方向，AI 需要根据实际错误动态决定策略，不是必须执行的步骤清单。

### 5.3 最终仍失败

```
展示:
  - 所有尝试的完整日志
  - 建议备选工具（来自 pool.yaml 中该 step 的 alternatives）
  - 询问用户: 切换到备选工具 / 手动修复 / 跳过此步骤
```

---

## 六、R/Python 共享环境

### 6.1 策略：家庭桶

`env_r_microbiome_4_3` 和 `env_ml_python_3_11` 是两个共享环境，预装尽可能多的常用包。

### 6.2 包安装规则

- **检查关键版本**：确认 R/Python 主版本、关键包版本和最小导入/加载测试
- **记录解析版本**：未锁死 package 版本时，把实际解析到的版本写入 `env_status.yaml`
- **验证兼容性**：不能仅假设 CRAN、Bioconductor、Conda 或 pip 会自动得到兼容组合

### 6.3 运行时缺包

execution-engine 执行脚本时如果发现某个 R 包未安装：
1. AI 检测错误信息
2. 提出补包命令和影响，取得用户授权后再安装
3. 如果装不上（依赖冲突等），AI 判断是否需要创建独立环境

### 6.4 包不兼容处理

当多个包冲突无法在同一环境共存时：
- AI 分析不兼容原因
- 建议为冲突的包创建独立环境
- 询问用户确认后创建

---

## 七、数据库管理

### 7.1 三种数据库类型

| 类型 | 名称 | 说明 | 示例 | env-manager 操作 |
|------|------|------|------|-----------------|
| Type 1 | `runtime_path` | 工具运行时指定路径 | human_GRCh38, silva | 确保文件存在 + 校验大小 |
| Type 2 | `pre_bind` | 需要绑定命令注册 | checkm_data, gtdb | 下载 → 执行 bind_command → 验证 |
| Type 3 | `self_install` | 工具自带安装命令 | metaphlan_db, kraken2 | 运行工具内置安装命令 |

### 7.2 数据库版本选择

```
论文指定了数据库版本：
  ├─ 与默认版相同 → 直接使用
  ├─ 不同但可下载 → AI 查找下载地址并下载
  └─ 已退役/不可下载 → AI 判断能否用默认版替代，记录版本降级

论文未指定：
  → 使用 databases.yaml 默认版本
```

### 7.3 下载和校验

- **URL 查找**：AI 负责查找下载地址（访问测试连通性）
- **大小校验**：下载后比较文件大小与 databases.yaml 中的 `size` 字段
- **大小不对**：提示用户，不自动重试
- **下载中断**：大文件中断由用户手动重新下载，env-manager 不支持断点续传

### 7.4 路径配置

- `db_root` 在 databases.yaml 中配置，支持用户修改
- 每个数据库可以单独覆盖路径
- Type 2 数据库下载完成后，env-manager 执行绑定命令（如 `checkm data setRoot`）

---

## 八、工具验证

### 8.1 两类验证方式

**Standalone 工具**（fastp, Bowtie2, MetaPhlAn 等）：
```bash
conda run -n env_xxx <tool> --version
```
→ 返回 0 且输出包含版本号 = 通过
→ 不需要数据库即可验证

**数据库依赖工具**（CheckM, GTDB-Tk 等）：
- 必须先下载和绑定数据库
- 绑定后才能进行功能验证
- 验证方式不是 `--version`，而是运行一个轻量的功能测试（如 `checkm data setRoot` 后检查返回码）

### 8.2 验证失败处理

- 环境存在但工具无法运行 → AI 分析原因
- 可能是环境损坏 → 尝试 `conda env update` 或重建

---

## 九、环境状态报告

### 9.1 env_requirements.md（人类可读）

```markdown
# Environment Requirements — <paper_id>

## Summary
- Total environments needed: 8
- Ready: 7
- To be created: 1
- Fallback: 1

## Environments
| Environment | Status | Tool | Version | Action |
|-------------|--------|------|---------|--------|
| env_fastp_0_23 | ✅ Ready | fastp | 0.23.4 | None |
| env_metaphlan_4_0 | ✅ Ready | MetaPhlAn | 4.0.6 | None |
| env_metaphlan_2_8 | ⚠️ Fallback | MetaPhlAn | 2.8→4.0.6 | Using env_metaphlan_4_0 |
| env_kraken2_2_1 | 🔧 Create | Kraken2 | 2.1.3 | conda create from recipe |

## Databases
| Database | Status | Size | Action |
|----------|--------|------|--------|
| metaphlan_db | ✅ Ready | 15 GB | None |
| kraken2_standard | ❌ Missing | 47 GB | Download via kraken2-build |
| silva_138 | ⚠️ Fallback | 500 MB | SILVA 123 retired, using 138.1 |

## Warnings
- MetaPhlAn 2.8 → 4.0.6 fallback (version not available via conda)
- SILVA 123 retired → 138.1 (taxonomy may differ)
```

### 9.2 env_status.yaml（机器可读）

```yaml
paper_id: paper_xxx
checked_at: "2026-05-26 16:00:00"

environments:
  env_fastp_0_23:
    status: ready
    action: none
    version: "0.23.4"

  env_metaphlan_4_0:
    status: ready
    action: none
    version: "4.0.6"

databases:
  metaphlan_db:
    status: ready
    type: self_install
    path: /data/databases/metaphlan/mpa_latest

  kraken2_standard:
    status: missing
    type: self_install
    path: /data/databases/kraken2/standard
    size_gb: 47

summary:
  total_envs_needed: 8
  envs_ready: 7
  envs_created: 0
  envs_fallback: 1
  total_dbs_needed: 4
  dbs_ready: 3
  dbs_missing: 1
  total_download_size_gb: 47
  disk_available_gb: 300
```

---

## 十、返回协议

```json
{
  "skill": "env-manager",
  "status": "ok",
  "data_type": "SMG",
  "summary": {
    "total_envs_needed": 8,
    "envs_ready": 7,
    "envs_created": 0,
    "envs_fallback": 1,
    "fallback_details": [
      {
        "tool": "MetaPhlAn",
        "paper_version": "2.8",
        "used_version": "4.0.6",
        "reason": "Version 2.8 not available via conda"
      }
    ],
    "total_dbs_needed": 4,
    "dbs_ready": 3,
    "dbs_missing": 1,
    "total_download_size_gb": 47,
    "disk_available_gb": 300
  },
  "artifacts": [
    "04_env_check/env_requirements.md",
    "04_env_check/env_status.yaml"
  ],
  "warnings": [
    {"level": "WARNING", "message": "MetaPhlAn 2.8 → 4.0.6 fallback"},
    {"level": "INFO", "message": "kraken2_standard DB needs download (~47 GB)"}
  ],
  "next_action": "proceed",
  "blocking_issues": []
}
```

---

## 设计规范

- `module-protocol.md` — 模块 数据协议、workdir schema、返回格式

## 配置文件参考

- `pool.yaml` — 环境 recipe + 工具版本池 + tool_metadata
- `databases.yaml` — 默认数据库路径配置
