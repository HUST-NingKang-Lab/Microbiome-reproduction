$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

$BlockedExtensions = @(
    ".fastq", ".fq", ".bam", ".sam", ".cram",
    ".sra", ".h5", ".h5ad", ".biom",
    ".pdf", ".docx", ".pptx", ".xlsx",
    ".zip", ".tar", ".gz", ".7z", ".rar"
)

$AllowedArchiveNames = @()
$MaxFileMB = 20
$Problems = New-Object System.Collections.Generic.List[string]

Get-ChildItem -LiteralPath $Root -Recurse -File -Force | ForEach-Object {
    $Relative = $_.FullName.Substring($Root.Length + 1)
    $Extension = $_.Extension.ToLowerInvariant()
    $SizeMB = [math]::Round($_.Length / 1MB, 2)

    if ($Relative -match '(^|\\)\.git(\\|$)') {
        return
    }

    if ($Relative -eq "scripts\check_no_private_data.ps1") {
        return
    }

    if ($BlockedExtensions -contains $Extension -and -not ($AllowedArchiveNames -contains $_.Name)) {
        $Problems.Add("Blocked file extension: $Relative")
    }

    if ($SizeMB -gt $MaxFileMB) {
        $Problems.Add("Large file > ${MaxFileMB}MB: $Relative ($SizeMB MB)")
    }

    $Name = $_.Name.ToLowerInvariant()
    if ($Name -match '(token|secret|credential|password|apikey|api_key|private)') {
        $Problems.Add("Suspicious filename: $Relative")
    }
}

$TextPatterns = @(
    'ghp_[A-Za-z0-9_]{20,}',
    'github_pat_[A-Za-z0-9_]{20,}',
    'sk-[A-Za-z0-9]{20,}',
    'BEGIN RSA PRIVATE KEY',
    'BEGIN OPENSSH PRIVATE KEY',
    'password\s*=',
    'api[_-]?key\s*='
)

$TextExtensions = @(".md", ".txt", ".yaml", ".yml", ".json", ".ps1", ".cff", ".gitignore")
Get-ChildItem -LiteralPath $Root -Recurse -File -Force | Where-Object { $TextExtensions -contains $_.Extension.ToLowerInvariant() -or $_.Name -eq ".gitignore" } | ForEach-Object {
    $Relative = $_.FullName.Substring($Root.Length + 1)
    if ($Relative -match '(^|\\)\.git(\\|$)') {
        return
    }
    if ($Relative -eq "scripts\check_no_private_data.ps1") {
        return
    }
    $Text = Get-Content -Raw -Encoding UTF8 $_.FullName
    foreach ($Pattern in $TextPatterns) {
        if ($Text -match $Pattern) {
            $Problems.Add("Suspicious text pattern in: $Relative")
            break
        }
    }
}

if ($Problems.Count -gt 0) {
    Write-Host "PRIVATE_DATA_CHECK_FAILED"
    $Problems | ForEach-Object { Write-Host "- $_" }
    exit 1
}

Write-Host "PRIVATE_DATA_CHECK_OK"
Write-Host "Root: $Root"
