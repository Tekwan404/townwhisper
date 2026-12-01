$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
try {
    $envPath = Join-Path $PSScriptRoot '.env'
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
    docker compose up -d --build --wait
    if ($LASTEXITCODE) { throw 'Compose failed to start Townwhisper' }
    $localConfig = Join-Path $env:LOCALAPPDATA 'Townwhisper'
    New-Item -ItemType Directory -Force $localConfig | Out-Null
    Set-Content -LiteralPath (Join-Path $localConfig 'local-token.txt') -Value $env:PHASE0_TOKEN -Encoding Ascii
} finally {
    Pop-Location
}
