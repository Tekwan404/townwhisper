$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $envPath = Join-Path $PSScriptRoot '.env'
    if (!(Test-Path -LiteralPath $envPath)) { New-Item -ItemType File -Path $envPath | Out-Null }
    $config = @{}
    if (Test-Path -LiteralPath $envPath) {
        foreach ($line in Get-Content -LiteralPath $envPath) {
            if ($line -match '^(PHASE0_DB_PASSWORD|PHASE0_TOKEN)=(.+)$') {
                $config[$Matches[1]] = $Matches[2]
            }
        }
    }
    if (!$env:PHASE0_DB_PASSWORD -and !$config['PHASE0_DB_PASSWORD']) {
        Add-Content -LiteralPath $envPath -Value "PHASE0_DB_PASSWORD=$([guid]::NewGuid().ToString('N'))"
    }
    if (!$env:PHASE0_TOKEN) {
        if ($config['PHASE0_TOKEN']) {
            $env:PHASE0_TOKEN = $config['PHASE0_TOKEN'].Trim('"').Trim("'")
        } else {
            $env:PHASE0_TOKEN = [guid]::NewGuid().ToString('N') + [guid]::NewGuid().ToString('N')
            Add-Content -LiteralPath $envPath -Value "PHASE0_TOKEN=$env:PHASE0_TOKEN"
        }
    }
    if ($env:PHASE0_TOKEN -cnotmatch '^[a-f0-9]{64}$') {
        throw 'PHASE0_TOKEN must contain 64 lowercase hexadecimal characters'
    }
    # Compose reads TOWNWHISPER_* from .env using its dotenv syntax.
    docker compose --env-file $envPath up -d --build --wait
    if ($LASTEXITCODE) { throw 'Compose failed to start Townwhisper' }
    $status = docker compose --env-file $envPath exec -T api python -c "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8765/health', timeout=3).read().decode())"
    if ($LASTEXITCODE) { throw 'Townwhisper health query failed' }
    $health = $status | ConvertFrom-Json
    switch ($health.source) {
        'model' { Write-Host "Townwhisper: модель $($health.model), осталось вызовов $($health.calls_remaining)." }
        'fixture' { Write-Host 'Townwhisper: тестовые ответы (TOWNWHISPER_DEV=1).' }
        default { Write-Host 'Townwhisper: модель не подключена.' }
    }
    $localConfig = Join-Path $env:LOCALAPPDATA 'Townwhisper'
    New-Item -ItemType Directory -Force $localConfig | Out-Null
    Set-Content -LiteralPath (Join-Path $localConfig 'local-token.txt') -Value $env:PHASE0_TOKEN -Encoding Ascii
} finally {
    Pop-Location
}
