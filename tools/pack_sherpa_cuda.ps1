param(
    [Parameter(Mandatory=$true)][string]$Wheel,
    [Parameter(Mandatory=$true)][string]$Release
)
$ErrorActionPreference = 'Stop'
# The GPU child uses the compatible binding with ORT 1.23, not the wheel's CPU DLL.
$expected = '92eba557b3564fa425e82752e7124a6dbd21e8fa400b96c49aa3683c5f097922'
if ((Get-FileHash -LiteralPath $Wheel).Hash -ne $expected) {
    throw 'Expected official sherpa_onnx-1.10.46-cp311-cp311-win_amd64.whl'
}
$folder = Join-Path (Resolve-Path -LiteralPath $Release).Path 'runtime\ort12'
if (!(Test-Path -LiteralPath (Join-Path $folder 'onnxruntime\capi\onnxruntime_providers_cuda.dll'))) {
    throw 'Assemble the ORT CUDA runtime first'
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
$archive = [IO.Compression.ZipFile]::OpenRead((Resolve-Path -LiteralPath $Wheel).Path)
try {
    foreach ($entry in $archive.Entries) {
        if ($entry.FullName -notmatch '^(_sherpa_onnx\.cp311-win_amd64\.pyd|sherpa_onnx/\w+\.py|sherpa_onnx-1\.10\.46\.dist-info/(licenses/)?LICENSE[^/]*)$') {continue}
        $dest = Join-Path $folder $entry.FullName
        $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest)
        [IO.Compression.ZipFileExtensions]::ExtractToFile($entry, $dest, $false)
    }
} finally {
    $archive.Dispose()
}
