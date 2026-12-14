$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python -PathType Leaf)) {
    throw 'VoiceFlow development environment is missing. See README.md for setup.'
}

$pytestArgs = $args
if ($pytestArgs.Count -eq 0) { $pytestArgs = @('tests\unit') }

$work = Join-Path $root '.work'
$testTemp = Join-Path $work 'pytest-tmp'
$cache = Join-Path $work 'pytest-cache'
$null = New-Item -ItemType Directory -Path $testTemp -Force
$previousTemp = $env:TEMP
$previousTmp = $env:TMP

Push-Location -LiteralPath $root
try {
    $env:TEMP = $testTemp
    $env:TMP = $testTemp
    & $python -B -m pytest -q -rs -o "cache_dir=$cache" @pytestArgs
    $result = $LASTEXITCODE
} finally {
    $env:TEMP = $previousTemp
    $env:TMP = $previousTmp
    Pop-Location
}
exit $result
