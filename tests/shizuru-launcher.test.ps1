# Run with pwsh -NoProfile -File tests/shizuru-launcher.test.ps1.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$fixture = Join-Path ([IO.Path]::GetTempPath()) "Shizuru launcher $([guid]::NewGuid())"
$repo = Join-Path $fixture 'repo with spaces'
$caller = Join-Path $fixture 'other directory'
$launcher = Join-Path $repo 'tools/shizuru.ps1'
$trace = Join-Path $repo 'npm-call.txt'
$index = Join-Path $repo '.local/i42/reading.json.gz'
$files = @(
    '.local/i42/reading.json.gz'
    '.venv/Scripts/python.exe'
    'overlay/node_modules/electron/index.js'
    'overlay/node_modules/electron/path.txt'
    'overlay/node_modules/electron/dist/electron.exe'
    'overlay/native/bin/Release/net10.0-windows/Presenter.exe'
    '.local/cs3-ocr.exe'
    '.local/ch_PP-OCRv5_det_mobile.onnx'
    '.local/ch_PP-OCRv5_rec_mobile.onnx'
    'local overrides/ocr/python.exe'
    'local overrides/yomitan/manifest.json'
)
$savedEnvironment = @{}
foreach ($name in 'PATH', 'ELECTRON_OVERRIDE_DIST_PATH', 'SHIZURU_OCR_PYTHON', 'SHIZURU_YOMITAN_DIR',
    'SHIZURU_SPECIMEN_FILES', 'SHIZURU_SPECIMEN_MIB', 'SHIZURU_SPECIMEN_CONTROLS') {
    $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
}

try {
    New-Item -ItemType Directory -Path $caller, "$repo/tools", "$fixture/bin" -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../tools/shizuru.ps1') -Destination $launcher
    foreach ($relativePath in $files) {
        $path = Join-Path $repo $relativePath
        New-Item -ItemType File -Path $path -Force | Out-Null
    }
    Set-Content -LiteralPath "$fixture/bin/npm.cmd" -Value @'
@echo off
>npm-call.txt cd
>>npm-call.txt echo %*
>>npm-call.txt echo %SHIZURU_SPECIMEN_FILES% %SHIZURU_SPECIMEN_MIB% %SHIZURU_SPECIMEN_CONTROLS%
>>npm-call.txt echo %SHIZURU_OCR_PYTHON%
>>npm-call.txt echo %SHIZURU_YOMITAN_DIR%
if "%6"=="--indices" exit /b 37
exit /b 0
'@
    $env:PATH = "$fixture/bin;$env:PATH"
    $env:ELECTRON_OVERRIDE_DIST_PATH = $null
    $env:SHIZURU_OCR_PYTHON = 'local overrides/ocr/python.exe'
    $env:SHIZURU_YOMITAN_DIR = 'local overrides/yomitan'
    $env:SHIZURU_SPECIMEN_FILES = '9'
    $env:SHIZURU_SPECIMEN_MIB = $null
    $env:SHIZURU_SPECIMEN_CONTROLS = '0'

    Push-Location -LiteralPath $caller
    try {
        Set-Alias -Name shizuru -Value $launcher -Scope Local
        foreach ($mode in '--gameplay', '--indices') {
            if ($mode -eq '--gameplay') {
                shizuru -sen3
                if ($LASTEXITCODE -ne 0) { throw 'Normal launch failed.' }
            } else {
                shizuru -sen3 -debug
                if ($LASTEXITCODE -ne 37) { throw 'Debug launch did not propagate npm status.' }
            }
            $expected = @(
                $repo
                "--prefix overlay start -- --full-client $mode --yomitan --mouse-lookup --hybrid-ocr --official-english --official-index .local/i42/reading.json.gz --specimens --log"
                '512 4096 16'
                'local overrides/ocr/python.exe'
                'local overrides/yomitan'
            )
            if ((Get-Content -LiteralPath $trace -Raw).TrimEnd() -cne ($expected -join [Environment]::NewLine)) {
                throw "Unexpected npm invocation in $mode mode."
            }
            if ((Get-Location).Path -ne $caller -or $env:SHIZURU_SPECIMEN_FILES -ne '9' -or
                $null -ne $env:SHIZURU_SPECIMEN_MIB -or $env:SHIZURU_SPECIMEN_CONTROLS -ne '0') {
                throw "Caller location or specimen environment changed in $mode mode."
            }
            Remove-Item -LiteralPath $trace
        }

        foreach ($invalid in @(@(), @('-debug'), @('-sen4'), @('-sen'), @('-sen3', '-deb'),
            @('-sen3', '-sen3'), @('-sen3', '-debug', 'extra'), @('-debug', '-sen3'), @('-sen3:true'),
            @($true), (,@()), @('-sen3', $true))) {
            $result = shizuru @invalid 2>&1
            if ($LASTEXITCODE -ne 2 -or "$result" -notlike '*Usage: shizuru -sen3*' -or (Test-Path -LiteralPath $trace)) {
                throw "Unexpected result for invalid arguments '$invalid'."
            }
        }

        $missingFiles = [ordered]@{
            'Custom official English index' = $index
            'Electron binary' = Join-Path $repo 'overlay/node_modules/electron/dist/electron.exe'
            'Hybrid OCR Python' = Join-Path $repo 'local overrides/ocr/python.exe'
            'Yomitan manifest' = Join-Path $repo 'local overrides/yomitan/manifest.json'
        }
        foreach ($name in $missingFiles.Keys) {
            $path = $missingFiles[$name]
            Remove-Item -LiteralPath $path
            $result = shizuru -sen3 2>&1
            if ($LASTEXITCODE -ne 1 -or "$result" -notlike "*$name missing*" -or
                (Test-Path -LiteralPath $trace) -or (Get-Location).Path -ne $caller) {
                throw "A missing $name must fail before npm and restore the caller location."
            }
            New-Item -ItemType File -Path $path | Out-Null
        }

        $electronOverride = Join-Path $repo 'overlay/local Electron'
        New-Item -ItemType File -Path (Join-Path $electronOverride 'electron.exe') -Force | Out-Null
        foreach ($value in 'local Electron', $electronOverride) {
            $env:ELECTRON_OVERRIDE_DIST_PATH = $value
            shizuru -sen3
            if ($LASTEXITCODE -ne 0 -or -not (Test-Path -LiteralPath $trace)) {
                throw "Electron override '$value' did not resolve."
            }
            Remove-Item -LiteralPath $trace
        }
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in $savedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($name, $savedEnvironment[$name])
    }
    $resolved = Resolve-Path -LiteralPath $fixture -ErrorAction SilentlyContinue
    if ($resolved -and $resolved.ProviderPath -eq $fixture) {
        Remove-Item -LiteralPath $resolved.ProviderPath -Recurse -Force
    }
}

Write-Output 'Shizuru launcher checks passed.'
