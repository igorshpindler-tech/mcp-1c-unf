param([switch]$Images)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$testBase = Join-Path $projectRoot 'runtime\unf-test'
$outputPath = Join-Path $projectRoot 'runtime\unf-source'
$listPath = Join-Path $projectRoot 'runtime\source-objects.txt'
$logPath = Join-Path $projectRoot 'runtime\logs\export-read-sources.log'
$objects = @(
    'Report.Запасы', 'Report.АнализЗаказаПокупателя', 'Report.АнализЗаказовПокупателей',
    'Report.АнализОплатыПоЗаказамПокупателей', 'Report.Долги',
    'Report.РеестрСтаренияДебиторскойЗадолженности',
    'InformationRegister.СвязиКонтрагентКонтакт', 'Catalog.ВидыКонтактнойИнформации',
    'Role.ПолныеПрава', 'CommonModule.РасчетыПросмотрИнформацииОбОплате',
    'Report.Запасы.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Report.АнализЗаказаПокупателя.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Report.АнализЗаказовПокупателей.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Report.АнализОплатыПоЗаказамПокупателей.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Report.Долги.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Report.РеестрСтаренияДебиторскойЗадолженности.Template.ОсновнаяСхемаКомпоновкиДанных',
    'Catalog.Номенклатура', 'Catalog.ХарактеристикиНоменклатуры'
)
if ($Images) { $objects = @('CommonModule.РаботаСФайлами', 'CommonModule.РаботаСФайламиСлужебный', 'Catalog.НоменклатураПрисоединенныеФайлы') }
New-Item -ItemType Directory -Path $outputPath -Force | Out-Null
[System.IO.File]::WriteAllLines($listPath, $objects, [System.Text.UTF8Encoding]::new($true))
$arguments = @('DESIGNER', '/F', ('"' + $testBase + '"'), '/N', 'Администратор', '/DisableStartupDialogs',
    '/DumpConfigToFiles', ('"' + $outputPath + '"'), '-listFile', ('"' + $listPath + '"'),
    '/Out', ('"' + $logPath + '"'))
$taskProcess = Start-Process -FilePath 'C:\Program Files (x86)\1cv8t\8.5.1.1343\bin\1cv8t.exe' -ArgumentList $arguments -WindowStyle Hidden -PassThru -Wait
if (Test-Path -LiteralPath $logPath) { Get-Content -LiteralPath $logPath }
if ($taskProcess.ExitCode -ne 0) { throw "Source export failed: $($taskProcess.ExitCode)" }
Write-Output "Source export complete: $outputPath"
