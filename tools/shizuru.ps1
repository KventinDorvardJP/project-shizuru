# Keep argument parsing literal so PowerShell cannot abbreviate the switches.
$valid = $args.Count -ge 1 -and $args.Count -le 4 -and $args[0] -is [string] -and $args[0] -in '-sen3', '-rewrite'
$seen = @()
for ($i = 1; $valid -and $i -lt $args.Count; $i++) {
    $switch = $args[$i]
    if ($switch -isnot [string] -or $switch -notin '-debug', '-nosubs', '-ost', '-ost-terminal' -or $switch -in $seen) {
        $valid = $false
    } else {
        $seen += $switch
    }
}
if (-not $valid -or ('-ost' -in $seen -and '-ost-terminal' -in $seen)) {
    Write-Error 'Usage: shizuru -sen3 [-debug] [-nosubs] [-ost | -ost-terminal] or shizuru -rewrite [-debug] [-nosubs] [-ost-terminal].' -ErrorAction Continue
    exit 2
}
if ($args[0] -eq '-rewrite' -and '-ost' -in $seen) {
    Write-Error 'Rewrite+ supports terminal music announcements only. Use shizuru -rewrite -ost-terminal.' -ErrorAction Continue
    exit 2
}

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
$root = Split-Path -Parent $PSScriptRoot
$isRewrite = $args[0] -eq '-rewrite'
$mode = if ('-debug' -in $args) { '--indices' } else { '--gameplay' }
$subtitles = '-nosubs' -notin $args
[string[]]$ostArgs = if ('-ost' -in $args) { @('--ost') } elseif ('-ost-terminal' -in $args) { @('--ost-terminal') } else { @() }
$exitCode = 1

try {
    Push-Location -LiteralPath $root
    try {
        $npm = Get-Command npm.cmd -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if (-not $npm) {
            throw 'npm.cmd is missing from PATH. Set up Node.js as described in README.md.'
        }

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
            'Project Python' = '.venv/Scripts/python.exe'
            'Electron entry point' = Join-Path $electronPackage 'index.js'
            'Electron executable path' = $electronPathFile
            'Electron binary' = Join-Path $electronDist 'electron.exe'
            'Native presenter' = 'overlay/native/bin/Release/net10.0-windows/Presenter.exe'
        }
        $subtitleArgs = @()
        if ($subtitles) {
            if ($isRewrite) {
                $subtitleArgs = '--official-english', '--rewrite-policy', 'record-candidate'
            } else {
                $index = '.local/i42/reading.json.gz'
                $requiredFiles.Insert(0, 'Custom official English index', $index)
                $subtitleArgs = '--official-english', '--official-index', $index
            }
        }
        if (-not $isRewrite) {
            $requiredFiles['Windows OCR helper'] = '.local/cs3-ocr.exe'
            $requiredFiles['Hybrid OCR Python'] = $env:SHIZURU_OCR_PYTHON ?? '.local/ocr-env/Scripts/python.exe'
            $requiredFiles['Hybrid OCR detector'] = '.local/ch_PP-OCRv5_det_mobile.onnx'
            $requiredFiles['Hybrid OCR recognizer'] = '.local/ch_PP-OCRv5_rec_mobile.onnx'
        }
        $requiredFiles['Yomitan manifest'] = Join-Path ($yomitan -eq '' ? '.' : $yomitan) 'manifest.json'
        foreach ($name in $requiredFiles.Keys) {
            $path = $requiredFiles[$name]
            if (-not (Test-Path -LiteralPath $path -PathType Leaf)) {
                throw "$name missing at '$path'. See the overlay setup in README.md."
            }
        }

        if ($isRewrite) {
            & $npm.Source --prefix overlay start -- --game rewrite --full-client --yomitan $mode @subtitleArgs --log @ostArgs
            $exitCode = $LASTEXITCODE
        } else {
            $previousFiles = $env:SHIZURU_SPECIMEN_FILES
            $previousMiB = $env:SHIZURU_SPECIMEN_MIB
            $previousControls = $env:SHIZURU_SPECIMEN_CONTROLS
            try {
                $env:SHIZURU_SPECIMEN_FILES = '1024'
                $env:SHIZURU_SPECIMEN_MIB = '8192'
                $env:SHIZURU_SPECIMEN_CONTROLS = '16'
                & $npm.Source --prefix overlay start -- --full-client $mode --yomitan --mouse-lookup --hybrid-ocr @subtitleArgs --specimens --log @ostArgs
                $exitCode = $LASTEXITCODE
            } finally {
                $env:SHIZURU_SPECIMEN_FILES = $previousFiles
                $env:SHIZURU_SPECIMEN_MIB = $previousMiB
                $env:SHIZURU_SPECIMEN_CONTROLS = $previousControls
            }
        }
    } finally {
        Pop-Location
    }
} catch {
    Write-Error "Shizuru: $($_.Exception.Message)" -ErrorAction Continue
}

exit $exitCode
