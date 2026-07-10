# data-downloader


## 目录

- 职责
- 输入
- 输出
- 一、触发条件
- 二、下载流程
- 三、下载策略（按数据源）
- 四、下载前检查
- 五、进度与错误处理
- 六、下载后验证
- 七、下载日志格式
- 八、返回协议
- 九、设计规范

## 职责

根据 data-validator 已经搜索到的数据源信息，自动下载原始测序数据（FASTQ）及补充元数据文件。

**不搜索、不验证**——搜索和验证由 data-validator 完成。本 skill 只做下载。
**默认不触发**——仅在用户明确要求自动下载时才调用。

---

## 输入

从 workdir 读取 data-validator 的产出：

- `02_data_check/data_status.yaml` → accession、run_count、platform、layout、read_length、run_accessions 列表
- `paper_meta.yaml` → bioproject_accession、sample_count

用户可能额外提供：
- `download_dir` — 下载目标目录（默认 `workdir/raw_data/`）
- `max_size_gb` — 上限（默认 100GB，超过需确认）
- `resume` — 是否断点续传（默认 true）

## 输出

```
workdir/raw_data/          # FASTQ 下载位置
workdir/02_data_check/
└── download_log.yaml      # 下载记录：每个文件的状态、耗时、校验和
```

---

## 一、触发条件

```
仅在以下条件全部满足时被编排器 调用：

1. data-validator 返回 FEASIBLE（数据源已知、分组可提取）
2. 用户明确表示：
   - "自动下载" / "帮我下载" / "download" / "你下吧" 等
   - 或在 validator 报告后选择"下载数据"
3. 用户在初始化时未提供 raw_data_path
   （如果提供了 → 整个 data-validator + data-downloader 链路都不触发）

如果 data-validator 返回 PARTIALLY_FEASIBLE：
  → 仅下载元数据文件（KB~MB），不下载 FASTQ
  → 除非用户明确说"虽然部分可行但我还是想下数据"
```

---

## 二、下载流程

```
1. 读取 data_status.yaml，提取下载清单
2. 检查磁盘空间
3. 按优先级下载：
   a. 元数据文件（几 KB~MB，秒级完成）
   b. 补充材料 DataSheet（如有）
   c. FASTQ 文件（几 GB~几十 GB，耗时）
4. 校验完整性
5. 生成下载日志
```

---

## 三、下载策略（按数据源）

### 3.1 SRA FASTQ（最常见）

**工具**：`prefetch` + `fasterq-dump`（来自 SRA Toolkit）

```
# 单个 SRR
prefetch SRR18063824 --output-directory <download_dir>/sra/
fasterq-dump SRR18063824 --outdir <download_dir>/fastq/ --threads <cpu> --split-files

# 批量
从 data_status.yaml 读取 SRR 列表，生成下载脚本
逐个执行，每个完成后写 checkpoint
```

**备选**：ENA FTP 直链下载（通常更快）
```
wget -P <download_dir>/fastq/ ftp://ftp.sra.ebi.ac.uk/vol1/fastq/<SRR>/<SRR>_1.fastq.gz
wget -P <download_dir>/fastq/ ftp://ftp.sra.ebi.ac.uk/vol1/fastq/<SRR>/<SRR>_2.fastq.gz
```

AI 根据地理位置和网速选择 SRA 还是 ENA。ENA FTP 对中国大陆通常更快。

### 3.2 ENA 直链 FASTQ

直接使用 data-validator 从 ENA Browser API 获取的 FTP URL 列表，wget 批量下载。

### 3.3 期刊/figshare 补充材料

```
wget -O <workdir>/02_data_check/metadata_raw/supplementary.xlsx "<URL>"
```

### 3.4 大型 XLSX/CSV 元数据

使用 curl -C - 支持断点续传。

---

## 四、下载前检查

```
1. 磁盘空间:
   df -h <download_dir>
   需要: <total_size_gb> × 2（解压需要额外空间）
   不足 → 警告用户，不下载

2. 工具可用性:
   prefetch / fasterq-dump: conda install -c bioconda sra-tools
   wget / curl: 系统自带
   
3. 已有文件不覆盖:
   检查目标文件是否存在 + 大小合理
   如果存在且大小 ≈ 预期 → 跳过
   如果存在但大小不符 → 断点续传或重新下载
```

---

## 五、进度与错误处理

### 5.1 Checkpoint 机制

每完成一个 SRR 的下载，写入 progress：

```yaml
# 02_data_check/download_progress.yaml
total: 573
completed: 47
failed: []
current: SRR18063870
downloaded_gb: 7.2
elapsed_min: 23
eta_min: 278
```

支持中断恢复：再次运行时读取此文件，跳过已完成的。

### 5.2 错误处理

| 问题 | 处理 |
|------|------|
| 单个 SRR 下载超时 | 重试 3 次，仍失败则跳过并记录 |
| 磁盘写满 | 立即停止，清理不完整文件，告知用户 |
| 下载速度 < 100KB/s 持续 10 分钟 | 切换数据源（SRA→ENA 或反之） |
| SRA Toolkit 版本过旧 | 尝试 conda update |
| 校验和不匹配 | 删除重新下载 |

### 5.3 长时间运行

下载可能持续数小时。使用当前平台可用的后台执行机制，通过文件传递进度：

```
nohup bash download_batch.sh > download.log 2>&1 &
echo "下载 PID: $!。查看进度: cat 02_data_check/download_progress.yaml"
```

---

## 六、下载后验证

```
1. 文件数量检查:
   预期文件数 = run_count × (layout=PE ? 2 : 1)
   已下载文件数 == 预期文件数？

2. 配对完整性 (PE 数据):
   每个 _1.fastq.gz 都有对应的 _2.fastq.gz？

3. 文件大小检查:
   每个文件 > 0 字节？
   粗略检查大小是否合理（16S PE 通常 5-20 MB/样本，SMG 通常更大）

4. gzip 完整性:
   gzip -t <file> （抽查 10% 的文件）
```

---

## 七、下载日志格式

```yaml
# 02_data_check/download_log.yaml
download_id: "dl_20260603_153000"
started_at: "2026-06-03 15:30:00"
completed_at: "2026-06-03 16:15:00"
total_elapsed_min: 45

source: "SRA PRJNA808166"
download_method: "ENA_FTP"

files:
  total: 1146
  downloaded: 1146
  skipped: 0
  failed: 0

total_size_gb: 8.9
avg_speed_mbps: 3.4

checks:
  file_count_ok: true
  pairing_ok: true
  gzip_integrity_sample_ok: true
  disk_usage_after_gb: 9.1

raw_data_path: "/data6/liukun/pdf/16_test/raw_data/"
```

---

## 八、返回协议

```json
{
  "skill": "data-downloader",
  "status": "ok",
  "raw_data_path": "/data6/liukun/pdf/16_test/raw_data/",
  "summary": {
    "files_downloaded": 1146,
    "total_size_gb": 8.9,
    "time_elapsed_min": 45,
    "failed": 0,
    "verification_passed": true
  },
  "artifacts": [
    "02_data_check/download_log.yaml"
  ],
  "warnings": [],
  "next_action": "proceed_to_env_manager"
}
```

下载完成后，编排器 验证 raw_data/ 文件完整性，继续 env-manager。

---

## 九、设计规范

本 skill 依赖 data-validator 的产出，不独立运行
- 所有下载产物写入 workdir 下，不污染系统路径
