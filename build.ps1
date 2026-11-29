param([string]$OutputDirectory = (Join-Path $PSScriptRoot 'release'))

$ErrorActionPreference = 'Stop'
$appRoot = $PSScriptRoot
$python = Join-Path $appRoot '.venv/Scripts/python.exe'
$output = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($OutputDirectory)
$app = Join-Path $output 'OfflineLiveCaptions'

Push-Location $appRoot
try {
    & $python -m PyInstaller --noconfirm --onedir --windowed --name 'OfflineLiveCaptions' `
        --distpath $output --workpath 'build' --specpath 'build' `
        --collect-binaries ctranslate2 --collect-binaries _sounddevice_data --collect-data opencc `
        --copy-metadata webrtcvad-wheels --collect-data faster_whisper `
        (Join-Path $appRoot 'app.py')
    if ($LASTEXITCODE -ne 0) { throw 'Application build failed.' }

    Copy-Item -LiteralPath (Join-Path $appRoot 'models') -Destination $app -Recurse -Force
    Copy-Item -LiteralPath '演示音频.wav','开始使用.txt' -Destination $app -Force
} finally {
    Pop-Location
}
