[CmdletBinding()]
param(
    [ValidateSet('Build', 'Install', 'Check', 'Apply', 'Export')]
    [string]$Action = 'Build',
    [string]$UserName = 'Администратор'
)

$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$sourceDirectory = Join-Path $projectRoot 'src\unf_read'
$testBase = Join-Path $projectRoot 'runtime\unf-test'
$platformExe = 'C:\Program Files (x86)\1cv8t\8.5.1.1343\bin\1cv8t.exe'
$extensionName = 'unf_ЧтениеДанных'
$runId = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
$logDirectory = Join-Path $projectRoot ('runtime\logs\unf-read-' + $runId)
$artifactDirectory = Join-Path $projectRoot 'build'
$artifact = Join-Path $artifactDirectory ($extensionName + '.cfe')

if (-not (Test-Path -LiteralPath $platformExe -PathType Leaf)) { throw 'Platform executable is missing' }
if (-not (Test-Path -LiteralPath (Join-Path $testBase '1Cv8.1CD') -PathType Leaf)) { throw 'Test copy is missing' }
if ($UserName.Contains('"')) { throw 'Double quotes are not supported in this user name' }

# Fail before modifying the test copy when an interactive session still holds it.
$lockProbe = [System.IO.File]::Open((Join-Path $testBase '1Cv8.1CD'),
    [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::None)
$lockProbe.Dispose()

New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
New-Item -ItemType Directory -Path $artifactDirectory -Force | Out-Null

function Invoke-DesignerStep {
    param([string]$Step, [string[]]$Operation)
    $stepLog = Join-Path $logDirectory ($Step + '.log')
    $arguments = @('DESIGNER', '/F', ('"' + $testBase + '"'), '/N', ('"' + $UserName + '"'),
        '/DisableStartupDialogs') + $Operation + @('/Out', ('"' + $stepLog + '"'))
    $process = Start-Process -FilePath $platformExe -ArgumentList $arguments -WindowStyle Hidden -PassThru -Wait
    if (Test-Path -LiteralPath $stepLog) { Get-Content -LiteralPath $stepLog }
    if ($process.ExitCode -ne 0) { throw "Designer step $Step failed with code $($process.ExitCode); log: $stepLog" }
}

if ($Action -in @('Build', 'Install')) {
    $module = Join-Path $sourceDirectory 'DataProcessors\unf_ЧтениеДанных\Ext\ManagerModule.bsl'
    if (-not (Test-Path -LiteralPath $module -PathType Leaf)) { throw 'ManagerModule.bsl is missing' }
    # -AllExtensions creates a missing extension; load only this isolated directory.
    # Existing unrelated extensions in the test base are not included in this load.
    $stageRoot = Join-Path $projectRoot ('runtime\build\unf-read-' + $runId)
    $stageExtension = Join-Path $stageRoot $extensionName
    New-Item -ItemType Directory -Path $stageExtension -Force | Out-Null
    Get-ChildItem -LiteralPath $sourceDirectory -Force | Copy-Item -Destination $stageExtension -Recurse
    Invoke-DesignerStep 'load' @('/LoadConfigFromFiles', ('"' + $stageRoot + '"'), '-AllExtensions')
}

if ($Action -in @('Build', 'Install', 'Check')) {
    Invoke-DesignerStep 'check' @('/CheckConfig', '-ThinClient', '-Server', '-Extension', $extensionName)
}

if ($Action -in @('Install', 'Apply')) {
    Invoke-DesignerStep 'apply' @('/UpdateDBCfg', '-Extension', $extensionName)
    Invoke-DesignerStep 'applicability' @('/CheckCanApplyConfigurationExtensions', '-Extension', $extensionName)
}

if ($Action -in @('Build', 'Install', 'Export')) {
    Invoke-DesignerStep 'export' @('/DumpCfg', ('"' + $artifact + '"'), '-Extension', $extensionName)
    Get-FileHash -LiteralPath $artifact
}

Write-Output "Logs: $logDirectory"
