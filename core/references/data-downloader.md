# data-downloader

## Contents

- Responsibilities
- Inputs
- Outputs
- 1. Trigger Conditions
- 2. Download Workflow
- 3. Download Strategies by Data Source
- 4. Pre-download Checks
- 5. Progress and Error Handling
- 6. Post-download Validation
- 7. Download Log Format
- 8. Return Protocol
- 9. Design Rules

## Responsibilities

Automatically download raw sequencing data (FASTQ) and supplementary metadata files based on the data-source information already found by data-validator.

**Do not search or validate**—searching and validation are handled by data-validator. This skill only downloads files.
**Do not trigger by default**—invoke this skill only when the user explicitly requests automatic downloading.

---

## Inputs

Read the outputs of data-validator from workdir:

- `02_data_check/data_status.yaml` → accession, run_count, platform, layout, read_length, and the run_accessions list
- `paper_meta.yaml` → bioproject_accession, sample_count

The user may additionally provide:
- `download_dir` — download destination directory (default: `workdir/raw_data/`)
- `max_size_gb` — size limit (default: 100 GB; confirmation is required if exceeded)
- `resume` — whether to resume interrupted downloads (default: true)

## Outputs

```
workdir/raw_data/          # FASTQ download location
workdir/02_data_check/
└── download_log.yaml      # Download record: status, elapsed time, and checksum for each file
```

---

## 1. Trigger Conditions

```
Invoke from the orchestrator only when all of the following conditions are met:

1. data-validator returns FEASIBLE (data source is known and group assignments can be extracted)
2. The user explicitly says:
   - "download automatically" / "download it for me" / "download" / "go ahead and download it", etc.
   - or selects "download data" after the validator report
3. The user did not provide raw_data_path during initialization
   (if provided → validate the local reads and sample mapping; skip data-downloader)

If data-validator returns PARTIALLY_FEASIBLE:
  → Download only metadata files (KB to MB), not FASTQ files
  → Unless the user explicitly says "although it is only partially feasible, I still want to download the data"
```

---

## 2. Download Workflow

```
1. Read data_status.yaml and extract the download manifest
2. Check available disk space
3. Download in priority order:
   a. Metadata files (a few KB to MB; completes in seconds)
   b. Supplementary DataSheet files (if any)
   c. FASTQ files (several GB to tens of GB; time-consuming)
4. Verify integrity
5. Generate the download log
```

---

## 3. Download Strategies by Data Source

### 3.1 SRA FASTQ (Most Common)

**Tools**: `prefetch` + `fasterq-dump` (from SRA Toolkit)

```
# Single SRR
prefetch SRR18063824 --output-directory <download_dir>/sra/
fasterq-dump SRR18063824 --outdir <download_dir>/fastq/ --threads <cpu> --split-files

# Batch
Read the SRR list from data_status.yaml and generate a download script
Process entries one at a time and write a checkpoint after each completes
```

**Alternative**: download directly from ENA FTP links (usually faster)
```
wget -P <download_dir>/fastq/ ftp://ftp.sra.ebi.ac.uk/vol1/fastq/<SRR>/<SRR>_1.fastq.gz
wget -P <download_dir>/fastq/ ftp://ftp.sra.ebi.ac.uk/vol1/fastq/<SRR>/<SRR>_2.fastq.gz
```

The AI selects SRA or ENA based on geographic location and network speed. ENA FTP is generally faster in mainland China.

### 3.2 Direct ENA FASTQ Links

Use the FTP URL list obtained by data-validator from the ENA Browser API and download the files in batch with wget.

### 3.3 Journal/figshare Supplementary Materials

```
wget -O <workdir>/02_data_check/metadata_raw/supplementary.xlsx "<URL>"
```

### 3.4 Large XLSX/CSV Metadata Files

Use curl -C - to support resuming interrupted downloads.

---

## 4. Pre-download Checks

```
1. Disk space:
   df -h <download_dir>
   Required: <total_size_gb> × 2 (decompression requires additional space)
   Insufficient → warn the user and do not download

2. Tool availability:
   prefetch / fasterq-dump: conda install -c bioconda sra-tools
   wget / curl: provided by the system
   
3. Do not overwrite existing files:
   Check whether the target file exists and whether its size is plausible
   If it exists and its size ≈ expected → skip it
   If it exists but its size differs → resume or redownload it
```

---

## 5. Progress and Error Handling

### 5.1 Checkpoint Mechanism

After each SRR finishes downloading, write progress:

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

Support interruption recovery: on rerun, read this file and skip completed entries.

### 5.2 Error Handling

| Problem | Handling |
|---------|----------|
| A single SRR download times out | Retry 3 times; if it still fails, skip it and record the failure |
| Disk becomes full | Stop immediately, remove incomplete files, and notify the user |
| Download speed remains below 100 KB/s for 10 minutes | Switch data sources (SRA→ENA or vice versa) |
| SRA Toolkit version is too old | Attempt conda update |
| Checksum mismatch | Delete and redownload |

### 5.3 Long-running Downloads

Downloads may take several hours. Use the platform background execution facility and communicate progress through files. On an approved Bash host, for example:

```
nohup bash download_batch.sh > download.log 2>&1 &
echo "Download PID: $!. Check progress: cat 02_data_check/download_progress.yaml"
```

---

## 6. Post-download Validation

```
1. File-count check:
   Expected file count = run_count × (layout=PE ? 2 : 1)
   Does the downloaded file count equal the expected file count?

2. Pairing integrity (PE data):
   Does every _1.fastq.gz have a corresponding _2.fastq.gz?

3. File-size check:
   Is every file larger than 0 bytes?
   Roughly verify that sizes are plausible (16S PE is generally 5–20 MB/sample; SMG is generally larger)

4. gzip integrity:
   gzip -t <file> (spot-check 10% of files)
```

---

## 7. Download Log Format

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

## 8. Return Protocol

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

After the download completes, the orchestrator verifies the integrity of the files in raw_data/ and proceeds to env-manager.

---

## 9. Design Rules

This skill depends on data-validator outputs and does not run independently.
- Write all downloaded artifacts under workdir; do not pollute system paths.
