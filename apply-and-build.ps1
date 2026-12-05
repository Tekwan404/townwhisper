<#
.SYNOPSIS
    Полная установка и сборка TownWhisper 1.3.1:
    1) Копирует все актуальные файлы с резервной копией
    2) Автоматически патчит server.py (идемпотентно, с бэкапом)
    3) Прогоняет все автотесты
    4) Собирает Townwhisper.ts4script и Townwhisper.package (при указании -Python37)
    5) Пересобирает Docker Compose и применяет SQL-миграции 015, 016 и 017
.EXAMPLE
    .\apply-and-build.ps1 -RepoPath "C:\Projects\townwhisper" -Python37 "C:\Python37\python.exe"
#>
param(
    [Parameter(Mandatory = $true)]
    [string]$RepoPath,
    [string]$Python37 = "",
    [switch]$SkipDocker
)

$ErrorActionPreference = "Stop"
$UpgradeRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

if (-not (Test-Path (Join-Path $RepoPath "server.py"))) {
    throw "В папке '$RepoPath' не найден server.py. Укажите корень репозитория townwhisper."
}

$BackupDir = Join-Path $RepoPath ("backup_before_1.3.1_" + (Get-Date -Format "yyyyMMdd_HHmmss"))
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null

$FilesToCopy = @(
    "db\015_enhanced_memory_autonomy.sql",
    "db\016_social_feed_and_world.sql",
    "db\017_coop_multiplayer.sql",
    "townwhisper_prompts.py",
    "townwhisper_provider.py",
    "townwhisper_memory_v2.py",
    "townwhisper_milestones.py",
    "townwhisper_social.py",
    "townwhisper_world_pulse.py",
    "townwhisper_coop.py",
    "townwhisper_coop_api.py",
    "townwhisper_studio_api.py",
    "townwhisper_phone_api.py",
    "townwhisper_v2_bridge.py",
    "tools\patch_server_v3.py",
    "compose.yaml",
    ".env.example",
    "ui\phone\index.html",
    "ui\phone\phone.css",
    "ui\phone\speech.css",
    "ui\phone\phone.js",
    "ui\phone\coop.js",
    "ui\phone\townwhisper.svg",
    "ui\scaleform\PhoneBody.as",
    "tools\patch_scaleform_phone_131.py",
    "ui\scaleform\HudTownwhisper.as",
    "ui\scaleform\SpeechBubble.as",
    "ui\scaleform\TownwhisperDialogue.as",
    "ui\scaleform\TownwhisperTheme.as",
    "ui\scaleform\TownwhisperBubbleMoods.as",
    "mod\phase0_context.py",
    "mod\townwhisper_hub.py",
    "ui\scaleform\TownwhisperInGamePanels.as",
    "mod\townwhisper_drafts.py",
    "mod\townwhisper_ingame_ui.py",
    "mod\townwhisper_settings.py",
    "mod\townwhisper_director.py",
    "mod\townwhisper_director_rules.py",
    "mod\townwhisper_outcome.py",
    "mod\townwhisper_world_actions.py",
    "mod\townwhisper_ww_bridge.py",
    "mod\townwhisper_economy.py",
    "tests\test_v2_upgrade.py"
)

Write-Host "[1/5] Копирую файлы TownWhisper 1.3.1 (резервная копия в $BackupDir)..." -ForegroundColor Cyan
foreach ($rel in $FilesToCopy) {
    $src = Join-Path $UpgradeRoot $rel
    $dst = Join-Path $RepoPath $rel
    if (Test-Path $dst) {
        $bak = Join-Path $BackupDir $rel
        New-Item -ItemType Directory -Force -Path (Split-Path -Parent $bak) | Out-Null
        Copy-Item $dst $bak -Force
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dst) | Out-Null
    Copy-Item $src $dst -Force
}

Write-Host "[2/5] Автоматически подключаю TownWhisper 1.3.1 в server.py..." -ForegroundColor Cyan
Push-Location $RepoPath
try {
    python tools/patch_server_v3.py server.py
    python tools/patch_scaleform_phone_131.py .
    Write-Host "[3/5] Запускаю автотесты 1.3.1..." -ForegroundColor Cyan
    python -m unittest tests/test_v2_upgrade.py -v
} finally {
    Pop-Location
}

if ($Python37 -and (Test-Path $Python37)) {
    Write-Host "[4/5] Собираю Townwhisper.ts4script и Townwhisper.package..." -ForegroundColor Cyan
    Push-Location $RepoPath
    try {
        & $Python37 tools/build_mod.py Townwhisper.ts4script
        python -m tools.build_menu_package Townwhisper.package
        Write-Host "Сборка мода завершена! Скопируйте Townwhisper.ts4script и Townwhisper.package в папку Mods." -ForegroundColor Green
    } finally {
        Pop-Location
    }
} else {
    Write-Host "[4/5] Параметр -Python37 не указан — сборка .ts4script пропущена." -ForegroundColor Yellow
}

if (-not $SkipDocker) {
    Write-Host "[5/5] Пересобираю Docker Compose и применяю миграции 015, 016 и 017..." -ForegroundColor Cyan
    Push-Location $RepoPath
    try {
        docker compose up -d --build --wait
        Get-Content db\015_enhanced_memory_autonomy.sql | docker compose exec -T db psql -U phase0 -d phase0
        Get-Content db\016_social_feed_and_world.sql | docker compose exec -T db psql -U phase0 -d phase0
        Get-Content db\017_coop_multiplayer.sql | docker compose exec -T db psql -U phase0 -d phase0
        Write-Host "Готово! Откройте TownWhisper 1.3.1: http://127.0.0.1:8765/phone" -ForegroundColor Green
    } finally {
        Pop-Location
    }
}
