$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$testBase = Join-Path $projectRoot 'runtime\unf-test'
$platformExe = 'C:\Program Files (x86)\1cv8t\8.5.1.1343\bin\1cv8t.exe'
$logFile = Join-Path $projectRoot 'runtime\logs\check-extension.log'
if (-not (Test-Path -LiteralPath (Join-Path $testBase '1Cv8.1CD'))) { throw 'Test database is missing' }
$batchArguments = @('DESIGNER', '/F', ('"' + $testBase + '"'), '/N', 'Администратор',
    '/DisableStartupDialogs', '/CheckConfig', '-ThinClient', '-Server', '-Extension', 'MCP_Сервер',
    '/Out', ('"' + $logFile + '"'))
$batchProcess = Start-Process -FilePath $platformExe -ArgumentList $batchArguments -WindowStyle Hidden -PassThru -Wait
Get-Content -LiteralPath $logFile
if ($batchProcess.ExitCode -ne 0) { throw "1C check failed: $($batchProcess.ExitCode)" }
