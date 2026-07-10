# env-manager 子 Skill 规范


## 目录

- 一、核心原则
- 二、环境命名规范
- 三、6 种路径场景
- 四、环境 Recipe 系统
- 五、R/Python 共享环境
- 六、工具验证
- 七、安装失败处理
- 八、数据库管理
- 九、env-manager 的输入输出
- 十、返回协议

## 一、核心原则

1. **conda env list 是发现入口** — 不维护独立注册表，但必须用版本命令和最小健康检查验证候选环境
2. **Recipe 驱动创建** — 每个环境在 pool.yaml 中有唯一的 recipe 命令，不依赖 yml 文件
3. **环境名不含点号** — 全部用下划线：`env_metaphlan_4_0`
4. **AI 诊断异常，用户授权变更** — AI 分析安装失败、版本降级和 URL；安装、更新或大型下载前取得用户授权
5. **数据库分三种类型** — runtime_path / pre_bind / self_install，处理方式各不同

---

## 二、环境命名规范

### 2.1 格式

```
env_<tool>_<major>_<minor>

示例：
  env_metaphlan_4_0       # MetaPhlAn 4.0.6
  env_fastp_0_23          # fastp 0.23.4
  env_qiime2_2024_2       # QIIME2 2024.2
  env_r_microbiome_4_3    # R 4.3 + microbiome packages
```

### 2.2 版本号与环境名的关系

数据处理工具的版本号必须与环境名精确对应：
- `env_fastp_0_23` = fastp 0.23.x
- `env_bowtie2_2_5` = Bowtie2 2.5.x

环境名中的版本号从后往前解析：最后两段用 `_` 分隔的数字为 major.minor，前面的部分（去掉 `env_` 前缀）为工具名。

---

## 三、6 种路径场景

### 场景总览

```
论文说需要工具 Tool X.Y
  │
  ├─ 场景 1: env_tool_X_Y 已存在 → 直接使用 + 验证
  │
  ├─ 场景 2: 环境不存在，pool.yaml 有 recipe → 执行 recipe 创建
  │
  ├─ 场景 3: 论文指定了 pool 中没有的版本 → AI 搜索 conda，生成 recipe
  │
  ├─ 场景 4: conda 无该版本（太旧/太新）→ 降级 + 警告
  │
  ├─ 场景 5: 论文未指定版本 → 使用 pool 默认版
  │
  └─ 场景 6: 工具不在 pool 中 → AI 搜索 conda，建议加入 pool
```

### 3.1 场景 1: 环境已存在

```
论文: "MetaPhlAn 4.0 was used"
检查: conda env list | grep "env_metaphlan_4_0"
结果: 存在

处理:
  1. 运行 --version 验证工具可用性
  2. standalone 工具 → 验证通过则直接使用
  3. db-dependent 工具 → 额外检查数据库绑定状态

返回: {"env_name": "env_metaphlan_4_0", "status": "ready", "action": "none"}
```

### 3.2 场景 2: 环境不存在，pool.yaml 有 recipe

```
论文: "MetaPhlAn 4.0 was used"
检查: conda env list → 不存在
检查: pool.yaml environments.env_metaphlan_4_0.recipe → 存在

处理:
  1. 执行 recipe: conda create -n env_metaphlan_4_0 -c bioconda -c conda-forge metaphlan=4.0.6 bowtie2=2.5.4 -y
  2. recipe 是死命令，直接执行
  3. 成功 → 验证工具可用性
  4. 失败 → 走安装失败处理流程（第七节）

返回: {"env_name": "env_metaphlan_4_0", "status": "ready", "action": "created_from_recipe"}
```

### 3.3 场景 3: 论文指定了 pool 中不存在的版本

```
论文: "MetaPhlAn 3.0 was used"（pool 只有 4.0）
检查: conda env list → 无 env_metaphlan_3_0
检查: pool.yaml → 无 env_metaphlan_3_0 recipe

处理:
  1. AI 搜索: conda search metaphlan=3.0
  2. 可用 → AI 生成 recipe，创建 env_metaphlan_3_0
  3. 不可用 → 走场景 4（降级）

返回: {"env_name": "env_metaphlan_3_0", "status": "ready", "action": "created_new_version"}
```

### 3.4 场景 4: conda 无该版本 → 降级

```
论文: "MetaPhlAn 2.8 was used"
conda search metaphlan=2.8 → 不可用

处理:
  1. 确定降级目标: pool 中 MetaPhlAn 默认版 = 4.0.6 → env_metaphlan_4_0
  2. AI 判断版本差异的影响:
     - MetaPhlAn 2→4 数据库标记基因不同
     - 物种注释可能有差异
     - 属于 EXPECTED_DIFFERENCE
  3. 自动降级 + 记录 warning

返回: {
  "env_name": "env_metaphlan_4_0",
  "status": "ready",
  "action": "fallback_from_unavailable",
  "warning": "MetaPhlAn 2.8 not available via conda, using 4.0.6"
}
```

### 3.5 场景 5: 论文未指定版本

```
论文: "MetaPhlAn was used" (无版本号)

处理:
  1. 查询 pool.yaml 中 MetaPhlAn 默认版本: 4.0.6
  2. 目标环境: env_metaphlan_4_0
  3. 按场景 1/2 处理

返回: {
  "env_name": "env_metaphlan_4_0",
  "status": "ready",
  "action": "pool_default",
  "note": "论文未指定版本，使用 pool 默认 4.0.6"
}
```

### 3.6 场景 6: 新工具不在 pool 中

```
论文: "ToolX was used"（pool.yaml tools 中无此工具）

处理:
  1. AI 搜索: conda search toolx
  2. 可用 → AI 确定环境名、生成 recipe、创建环境
  3. 提示用户: "New tool ToolX detected. Consider adding to pool.yaml."
  4. 不可用 → AI 分析是否有替代工具，建议用户

返回: {
  "env_name": "env_toolx_X_Y",
  "status": "ready",
  "action": "new_tool_added"
}
```

---

## 四、环境 Recipe 系统

### 4.1 Recipe 定义位置

所有 recipe 在 `pool.yaml` 的 `environments` section 中：

```yaml
environments:
  env_fastp_0_23:
    recipe: "conda create -n env_fastp_0_23 -c bioconda -c conda-forge fastp=0.23.4 multiqc=1.21 -y"
```

### 4.2 Recipe 规则

| 环境类型 | 版本约束 | 说明 |
|----------|:--------:|------|
| 数据处理工具 | 精确写死 | `fastp=0.23.4`，不做 `>=` |
| R 共享环境 | 基础版本限定，包不写死 | `r-base>=4.3`，install.packages 无版本 |
| Python 共享环境 | 基础版本限定，包不写死 | `python=3.11`，其他包不 pin 版本 |

### 4.3 Recipe 执行

- env-manager 从 pool.yaml 读取 recipe 字符串
- 直接执行，不做修改
- 新工具（场景 3/6）的 recipe 由 AI 动态生成

---

## 五、R/Python 共享环境

### 5.1 策略

`env_r_microbiome_4_3` 和 `env_ml_python_3_11` 采用"家庭桶"策略：预装尽可能多的常用包，不检查每个包的版本。

### 5.2 包管理规则

- 创建时预装常用包（phyloseq, vegan, DESeq2, Maaslin2 等）
- 未锁死包版本时记录求解后版本，以便复现和诊断
- 至少校验关键包版本以及最小加载测试

### 5.3 运行时缺包

execution-engine 执行脚本时如果发现缺少某个 R/Python 包：
1. AI 检测错误信息
2. 展示拟执行的补包命令，用户授权后再运行（`install.packages` / `BiocManager::install` / `pip install`）
3. 安装失败 → AI 分析依赖冲突原因
4. 多个包无法共存 → 建议创建独立环境，询问用户

### 5.4 包不兼容处理

当不同步骤需要的包版本冲突无法在同一环境解决时：
1. AI 分析冲突原因并展示
2. 建议为冲突的包创建独立环境
3. 询问用户确认后创建新环境

---

## 六、工具验证

### 6.1 两类验证方式

| 类型 | 工具示例 | 验证方式 | 前提条件 |
|------|---------|---------|---------|
| Standalone | fastp, Bowtie2, MetaPhlAn | `tool --version` | 环境已安装 |
| DB-dependent | CheckM, GTDB-Tk | 绑定后功能测试 | 数据库已下载+绑定 |

### 6.2 Standalone 验证

```bash
conda run -n env_xxx <tool> --version
```
→ 返回码 0 且输出包含版本号 → 通过
→ 失败 → AI 分析原因，可能需重建环境

### 6.3 数据库依赖工具验证

CheckM、GTDB-Tk 等工具在没有数据库时 `--version` 可能报错。
验证流程：
1. 创建环境
2. 下载数据库（如未下载）
3. 执行绑定命令（pre_bind 类型）
4. 运行轻量功能测试验证可用性

---

## 七、安装失败处理

### 7.1 回退链

```
Recipe 执行失败
  │
  ├─ 1. conda 重试（原命令再跑一次）
  │     ↓ 失败
  │
  ├─ 2. mamba create（同样包，用 mamba 解依赖）
  │     ↓ 失败
  │
  ├─ 3. AI 介入分析错误日志
  │     - 分析具体错误原因（依赖冲突/glibc/channel/...）
  │     - 根据错误类型尝试针对性修复
  │     - 不限修复步骤数，AI 自行决策
  │     ↓ AI 修复也失败
  │
  └─ 4. 提示用户手动干预
       - 展示完整错误日志
       - 展示 AI 已尝试的所有修复步骤
       - 建议备选工具或手动解决方向
```

### 7.2 AI 分析提示方向（非硬性步骤）

以下是 AI 排查问题时可以参考的方向，但 AI 需要根据实际错误动态决策：

- 依赖冲突 → 调整包版本约束或放宽限制
- channel 缺失 → 搜索正确的 conda channel
- glibc 版本不兼容 → 尝试降级相关包或使用旧版本源
- Python/R 版本冲突 → 调整基础环境版本
- 网络问题 → 建议用户检查网络，换镜像源

### 7.3 最终仍失败

```
"FAILED TO INSTALL: MetaPhlAn 4.0

 === Installation attempts ===
[1/3] conda create → FAILED: dependency conflict
[2/3] mamba create → FAILED: same conflict
[3/3] AI analysis → glibc incompatibility, attempted downgrade → FAILED

Options:
  [a] Use alternative: MetaPhlAn 4.0 → mOTUs 3.0 (installed)
  [b] Try manual installation
  [c] Skip this step
  [d] Abort workflow

AI recommends: [a] (mOTUs provides comparable species-level profiling)
"
```

---

## 八、数据库管理

### 8.1 三种类型

| Type | 名称 | 说明 | 示例 | env-manager 操作 |
|------|------|------|------|-----------------|
| `runtime_path` | 运行时指定路径 | 工具通过参数接收路径 | human_GRCh38, silva | 确保文件存在 + 校验大小 |
| `pre_bind` | 需预绑定 | 工具需注册数据库路径 | checkm_data, gtdb | 下载 → bind_command → 验证 |
| `self_install` | 工具自带安装 | 工具内置下载命令 | metaphlan_db, kraken2 | 运行工具安装命令 |

### 8.2 版本选择

```
论文指定了数据库版本：
  ├─ 符合默认 → 直接使用
  ├─ 不同版本 → AI 查找下载
  └─ 已退役 → AI 判断降级到默认版

论文未指定：
  → 使用 databases.yaml 默认版本
```

### 8.3 下载和校验

- **URL 查找**：AI 动态查找下载地址，访问测试连通性
- **databases.yaml 中的 download 字段仅供参考**，AI 需验证
- **完整性**：下载后比较文件大小，不对则提示用户
- **大文件中断**：不支持断点续传，用户手动处理

### 8.4 路径配置

- `databases.yaml` 中 `db_root` 支持用户修改
- 每个数据库可单独覆盖路径
- pre_bind 类型下载后执行 bind_command（如 `checkm data setRoot`）

---

## 九、env-manager 的输入输出

### 9.1 输入

从 workdir 读取：
- `paper_meta.yaml` → data_type, canonical_steps
- `01_interpretation/step_details.yaml` → 每步工具、版本、数据库需求

### 9.2 输出

```
04_env_check/
├── env_requirements.md    # 人类可读报告
└── env_status.yaml        # 机器可读状态
```

### 9.3 env_status.yaml Schema

```yaml
paper_id: paper_xxx
checked_at: "2026-05-26 16:00:00"

environments:
  env_metaphlan_4_0:
    status: ready            # ready | created | missing | fallback
    action: none             # none | created_from_recipe | fallback_from_unavailable | pool_default | new_tool_added
    version: "4.0.6"

databases:
  kraken2_standard:
    status: missing          # ready | missing | unavailable
    type: self_install       # runtime_path | pre_bind | self_install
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
  "warnings": [],
  "next_action": "proceed",
  "blocking_issues": []
}
```

### 状态字段说明

| 字段 | 必须 | 说明 |
|------|:----:|------|
| `skill` | ✅ | `"env-manager"` |
| `status` | ✅ | `ok` / `error` / `blocked` |
| `data_type` | ✅ | 透传 workflow-extractor 的值 |
| `summary.envs_ready` | ✅ | 立即可用的环境数 |
| `summary.envs_to_create` | ✅ | 需要创建的环境数 |
| `summary.total_download_size_gb` | ✅ | 需下载的数据库总大小 |
| `next_action` | ✅ | `proceed` / `human_decision_required` / `retry` |
| `blocking_issues` | ❌ | status=blocked 时列出需人工解决的问题 |
