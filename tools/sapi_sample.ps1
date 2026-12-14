$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Speech
$projectRoot = Split-Path -Parent $PSScriptRoot
$sampleDir = Join-Path $projectRoot '.work\fixtures'
New-Item -ItemType Directory -Force -Path $sampleDir | Out-Null
$voice = New-Object System.Speech.Synthesis.SpeechSynthesizer
try {
    $chinese = $voice.GetInstalledVoices() | Where-Object { $_.Enabled -and $_.VoiceInfo.Culture.Name -like 'zh-*' } | Select-Object -First 1
    if (-not $chinese) { throw 'No Chinese SAPI voice installed' }
    $voice.SelectVoice($chinese.VoiceInfo.Name)
    $format = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
    $voice.SetOutputToWaveFile((Join-Path $sampleDir 'sapi-zh.wav'), $format)
    $voice.Speak(([string]::Concat([char[]](0x4f60,0x597d,0xff0c,0x4eca,0x5929,0x5929,0x6c14,0x4e0d,0x9519))))
    $chinese.VoiceInfo.Name
} finally { $voice.Dispose() }
