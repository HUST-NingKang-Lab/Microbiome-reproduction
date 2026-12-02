$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot

$Required = @(
    ".claude\skills\microbiome-reproduction\SKILL.md",
    "specs\SESSION.md",
    "specs\HANDOFFS.md",
    "batch-surveyor\AGENT_PROMPT.md",
    "scripts\batch_text.py",
    "scripts\batch_result.py",
    "README.md",
    "SKILL.md",
    "SECURITY.md",
    "CONTRIBUTING.md",
    "CITATION.cff",
    "LICENSE",
    ".gitignore",
    ".github\workflows\validate.yml",
    ".github\ISSUE_TEMPLATE\config.yml",
    ".github\ISSUE_TEMPLATE\bug_report.md",
    ".github\ISSUE_TEMPLATE\adapter_request.md",
    ".github\ISSUE_TEMPLATE\reproducibility_case.md",
    ".github\pull_request_template.md",
    "workflow-extractor\SKILL.md",
    "data-validator\SKILL.md",
    "data-downloader\SKILL.md",
    "env-manager\SKILL.md",
    "template-generator\SKILL.md",
    "execution-engine\SKILL.md",
    "report-analyzer\SKILL.md",
    "paper-audit\SKILL.md",
    "batch-surveyor\SKILL.md",
    "specs\SUB_SKILL_PROTOCOL.md",
    "specs\LEVEL3_DECISIONS.md",
    "specs\ENV_MANAGER.md",
    "specs\CHECKPOINT_SPEC.md",
    "specs\ERROR_HANDLING.md",
    "pool.yaml",
    "databases.yaml",
    "core\UNIVERSAL_AGENT.md",
    "core\MODULE_INDEX.md",
    "docs\ARCHITECTURE.md",
    "docs\WORKFLOW.md",
    "docs\ADAPTERS.md",
    "docs\SECURITY.md",
    "docs\ORIGINAL_SKILL_ARCHITECTURE.md",
    "docs\diagrams\01_system_overview.svg",
    "docs\diagrams\02_subskill_architecture.svg",
    "docs\diagrams\03_reproduction_pipeline.svg",
    "docs\diagrams\04_data_feasibility_decision.svg",
    "docs\diagrams\05_artifact_map.svg",
    "docs\diagrams\06_error_recovery_loop.svg",
    "docs\diagrams\07_batch_survey_engine.svg",
    "docs\diagrams\README.md",
    "adapters\generic\AGENT_INSTRUCTIONS.md",
    "adapters\platform-template\CAPABILITY_MAP.md",
    "adapters\codex\README.md",
    "adapters\codex\microbiome-reproduction\SKILL.md",
    "adapters\codex\microbiome-reproduction\agents\openai.yaml",
    "examples\minimal-request.md",
    "examples\batch-survey-request.md",
    "examples\expected-artifacts.md",
    "schemas\README.md",
    "schemas\session.schema.json",
    "schemas\module-status.schema.json",
    "schemas\paper-meta.schema.json",
    "schemas\human-decisions.schema.json",
    "scripts\check_no_private_data.ps1"
)

$Missing = @()
foreach ($Item in $Required) {
    $Path = Join-Path $Root $Item
    if (-not (Test-Path -LiteralPath $Path)) {
        $Missing += $Item
    }
}

$ReferenceFiles = @(
    "batch-surveyor.md",
    "checkpoint-spec.md",
    "databases.yaml",
    "data-downloader.md",
    "data-validator.md",
    "env-manager.md",
    "env-manager-spec.md",
    "error-handling.md",
    "execution-engine.md",
    "level3-decisions.md",
    "module-protocol.md",
    "paper-audit.md",
    "pool.yaml",
    "report-analyzer.md",
    "template-generator.md",
    "workflow-extractor.md"
)

$ReferenceRoots = @(
    "core\references",
    "adapters\codex\microbiome-reproduction\references"
)

foreach ($ReferenceRoot in $ReferenceRoots) {
    foreach ($ReferenceFile in $ReferenceFiles) {
        $ReferencePath = Join-Path $Root (Join-Path $ReferenceRoot $ReferenceFile)
        if (-not (Test-Path -LiteralPath $ReferencePath -PathType Leaf)) {
            $Missing += "Missing reference: $ReferenceRoot\$ReferenceFile"
        }
    }
}

$RootSubskillDirs = @(
    "workflow-extractor",
    "data-validator",
    "data-downloader",
    "env-manager",
    "template-generator",
    "execution-engine",
    "report-analyzer",
    "paper-audit",
    "batch-surveyor"
)

foreach ($Dir in $RootSubskillDirs) {
    $SubskillPath = Join-Path $Root "$Dir\SKILL.md"
    if (-not (Test-Path -LiteralPath $SubskillPath)) {
        $Missing += "Missing root subskill: $Dir\SKILL.md"
    }
}

$SchemaDir = Join-Path $Root "schemas"
if (Test-Path -LiteralPath $SchemaDir) {
    Get-ChildItem -LiteralPath $SchemaDir -Filter "*.json" -File | ForEach-Object {
        try {
            Get-Content -Raw -Encoding UTF8 $_.FullName | ConvertFrom-Json | Out-Null
        } catch {
            $Missing += "Invalid JSON schema: $($_.FullName.Substring($Root.Length + 1))"
        }
    }
}

$DiagramDir = Join-Path $Root "docs\diagrams"
if (Test-Path -LiteralPath $DiagramDir) {
    Get-ChildItem -LiteralPath $DiagramDir -Filter "*.svg" -File | ForEach-Object {
        try {
            [xml](Get-Content -Raw -Encoding UTF8 $_.FullName) | Out-Null
        } catch {
            $Missing += "Invalid SVG/XML: $($_.FullName.Substring($Root.Length + 1))"
        }
    }
}

$Citation = Join-Path $Root "CITATION.cff"
if (Test-Path -LiteralPath $Citation) {
    $CitationText = Get-Content -Raw -Encoding UTF8 $Citation
    $PlaceholderUser = "USER" + "NAME"
    $OldRepositoryName = "microbiome-reproduction" + "-agent"
    if ($CitationText.Contains($PlaceholderUser) -or $CitationText.Contains($OldRepositoryName)) {
        $Missing += "CITATION.cff still contains placeholder repository metadata"
    }
}

if ($Missing.Count -gt 0) {
    Write-Host "STRUCTURE_CHECK_FAILED"
    $Missing | ForEach-Object { Write-Host "- $_" }
    exit 1
}

Write-Host "STRUCTURE_CHECK_OK"
Write-Host "Root: $Root"
Write-Host "Validated reference manifests: $($ReferenceRoots.Count) x $($ReferenceFiles.Count)"
