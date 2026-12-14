$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
Push-Location $root
try {
    $env:TEMP = Join-Path $root '.work\tmp'
    $env:TMP = $env:TEMP
    $env:PYINSTALLER_CONFIG_DIR = Join-Path $root '.work\pyinstaller'
    New-Item -Type Directory -Force -Path $env:TEMP | Out-Null
    # 先在构建目录收集，保留用户已有的 models、config.json 和日志。
    & .\.venv\Scripts\python -m PyInstaller --noconfirm --distpath .work\release --workpath .work\build packaging\VoiceFlow.spec
    if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }
    $target = Join-Path $root 'dist\VoiceFlow'
    New-Item -Type Directory -Force -Path $target,(Join-Path $target 'models') | Out-Null
    Copy-Item -Recurse -Force -Path '.work\release\VoiceFlow\*' -Destination $target
    if (-not (Test-Path -LiteralPath (Join-Path $target 'config.json'))) {
        Copy-Item -LiteralPath 'config.json' -Destination $target
    }
    Get-Item (Join-Path $target 'VoiceFlow.exe')
} finally { Pop-Location }
