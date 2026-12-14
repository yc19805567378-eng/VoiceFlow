param(
    [Parameter(Mandatory=$true)][string]$Source,
    [Parameter(Mandatory=$true)][string]$Release
)
$ErrorActionPreference = 'Stop'
$sourceDir = (Resolve-Path -LiteralPath $Source).Path
$runtime = Join-Path (Resolve-Path -LiteralPath $Release).Path 'runtime'
$target = Join-Path $runtime 'ort12'
foreach ($part in 'onnxruntime\capi\onnxruntime_providers_cuda.dll','nvidia\cudnn\bin\cudnn64_9.dll','nvidia\cufft\bin\cufft64_11.dll') {
    if (!(Test-Path -LiteralPath (Join-Path $sourceDir $part))) { throw "Missing component $part" }
}
foreach ($dll in 'cudart64_12.dll','cublas64_12.dll','cublasLt64_12.dll') {
    if (!(Test-Path -LiteralPath (Join-Path $runtime "cuda\llama_cpp\lib\$dll"))) { throw "Missing shared CUDA DLL $dll" }
}
# The GPU worker imports this private wheel before the bundled CPU package.
foreach ($item in Get-ChildItem -LiteralPath $sourceDir -Directory) {
    if ($item.Name -notmatch '^(onnxruntime|nvidia)$|\.dist-info$') { continue }
    foreach ($file in Get-ChildItem -LiteralPath $item.FullName -Recurse -File) {
        $relative = $file.FullName.Substring($sourceDir.Length + 1)
        if ($relative -match '(__pycache__|\.pyc$|^onnxruntime\\(datasets|quantization|tools|transformers|backend)\\)') { continue }
        if ($item.Name -like '*.dist-info' -and $file.Name -notmatch 'license|notice') { continue }
        $dest = Join-Path $target $relative
        $null = New-Item -ItemType Directory -Force -Path (Split-Path -Parent $dest)
        if (!(Test-Path -LiteralPath $dest)) {
            $null = New-Item -ItemType HardLink -Path $dest -Target $file.FullName
        } elseif ((Get-FileHash -LiteralPath $dest).Hash -ne (Get-FileHash -LiteralPath $file.FullName).Hash) {
            throw "Conflicting runtime file $relative"
        }
    }
}
