# Keep argument parsing literal so PowerShell cannot abbreviate the switches.
if ($args.Count -lt 1 -or $args.Count -gt 2 -or $args[0] -isnot [string] -or $args[0] -ne '-sen3' -or
    ($args.Count -eq 2 -and ($args[1] -isnot [string] -or $args[1] -ne '-debug'))) {
    Write-Error 'Usage: shizuru -sen3 [-debug]. Only -sen3 is supported.' -ErrorAction Continue
    exit 2
}

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root = Split-Path -Parent $PSScriptRoot
$index = '.local/i42/reading.json.gz'
$mode = if ($args.Count -eq 2) { '--indices' } else { '--gameplay' }
$exitCode = 1

try {
    Push-Location -LiteralPath $root
    try {
        $npm = Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $npm) {
            throw 'npm.cmd is missing from PATH. Set up Node.js as described in README.md.'
        }

        $ocrPython = $env:SHIZURU_OCR_PYTHON ?? '.local/ocr-env/Scripts/python.exe'
        $yomitan = $env:SHIZURU_YOMITAN_DIR ?? '../rewrite-reader/.local/gsm/GSM_Overlay/yomitan'
        $electronPackage = 'overlay/node_modules/electron'
        $electronPathFile = Join-Path $electronPackage 'path.txt'
        $electronDist = $env:ELECTRON_OVERRIDE_DIST_PATH
        if ($electronDist) {
            # npm runs the start script from the overlay directory.
            $electronDist = [IO.Path]::GetFullPath($electronDist, (Join-Path $root 'overlay'))
        } else {
            $electronDist = Join-Path $electronPackage 'dist'
        }
        $requiredFiles = [ordered]@{
            'Custom official English index' = $index
            'Project Python' = '.venv/Scripts/python.exe'
            'Electron entry point' = Join-Path $electronPackage 'index.js'
            'Electron executable path' = $electronPathFile
            'Electron binary' = Join-Path $electronDist 'electron.exe'
            'Native presenter' = 'overlay/native/bin/Release/net10.0-windows/Presenter.exe'
            'Windows OCR helper' = '.local/cs3-ocr.exe'
            'Hybrid OCR Python' = $ocrPython
            'Hybrid OCR detector' = '.local/ch_PP-OCRv5_det_mobile.onnx'
            'Hybrid OCR recognizer' = '.local/ch_PP-OCRv5_rec_mobile.onnx'
            'Yomitan manifest' = Join-Path ($yomitan -eq '' ? '.' : $yomitan) 'manifest.json'
        }
        foreach ($name in $requiredFiles.Keys) {
            $path = $requiredFiles[$name]
            if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
                throw "$name missing at '$path'. See the overlay setup in README.md."
            }
        }

        $previousFiles = $env:SHIZURU_SPECIMEN_FILES
        $previousMiB = $env:SHIZURU_SPECIMEN_MIB
        $previousControls = $env:SHIZURU_SPECIMEN_CONTROLS
        try {
            $env:SHIZURU_SPECIMEN_FILES = '512'
            $env:SHIZURU_SPECIMEN_MIB = '4096'
            $env:SHIZURU_SPECIMEN_CONTROLS = '16'
            & $npm.Source --prefix overlay start -- --full-client $mode --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index $index --specimens --log
            $exitCode = $LASTEXITCODE
        } finally {
            $env:SHIZURU_SPECIMEN_FILES = $previousFiles
            $env:SHIZURU_SPECIMEN_MIB = $previousMiB
            $env:SHIZURU_SPECIMEN_CONTROLS = $previousControls
        }
    } finally {
        Pop-Location
    }
} catch {
    Write-Error "Shizuru: $($_.Exception.Message)" -ErrorAction Continue
}

exit $exitCode
