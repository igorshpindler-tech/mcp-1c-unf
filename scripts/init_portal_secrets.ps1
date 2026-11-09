param(
    [string]$SecretsDirectory = (Join-Path $PSScriptRoot '..\.secrets')
)

$ErrorActionPreference = 'Stop'
$secretsPath = [System.IO.Path]::GetFullPath($SecretsDirectory)
[System.IO.Directory]::CreateDirectory($secretsPath) | Out-Null
$random = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try {
    foreach ($name in @('db_admin_password.txt', 'db_app_password.txt')) {
        $secretPath = Join-Path $secretsPath $name
        if (Test-Path -LiteralPath $secretPath) {
            if ([string]::IsNullOrWhiteSpace([System.IO.File]::ReadAllText($secretPath))) {
                throw "Existing secret file is empty: $name"
            }
            Write-Host "Kept existing secret: $name"
            continue
        }
        $bytes = New-Object byte[] 32
        $random.GetBytes($bytes)
        $password = [Convert]::ToBase64String($bytes)
        $encoded = [System.Text.Encoding]::UTF8.GetBytes($password)
        $stream = [System.IO.File]::Open($secretPath, [System.IO.FileMode]::CreateNew,
            [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        try { $stream.Write($encoded, 0, $encoded.Length) } finally { $stream.Dispose() }
        Write-Host "Created secret: $name"
    }
} finally {
    $random.Dispose()
}
