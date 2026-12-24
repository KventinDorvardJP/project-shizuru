# Run with pwsh -NoProfile -File tests/shizuru-launcher.test.ps1.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$fixture = Join-Path ([IO.Path]::GetTempPath()) "Shizuru launcher $([guid]::NewGuid())"
$repo = Join-Path $fixture 'repo with spaces'
$caller = Join-Path $fixture 'other directory'
$launcher = Join-Path $repo 'tools/shizuru.ps1'
$trace = Join-Path $repo 'npm-call.txt'
$fakeNpm = Join-Path $fixture 'bin/npm.cmd'
$commonFiles = [ordered]@{
    'Project Python' = '.venv/Scripts/python.exe'
    'Electron entry point' = 'overlay/node_modules/electron/index.js'
    'Electron executable path' = 'overlay/node_modules/electron/path.txt'
    'Electron binary' = 'overlay/node_modules/electron/dist/electron.exe'
    'Native presenter' = 'overlay/native/bin/Release/net10.0-windows/Presenter.exe'
    'Yomitan manifest' = 'local overrides/yomitan/manifest.json'
}
$cs3Files = [ordered]@{
    'Custom official English index' = '.local/i42/reading.json.gz'
    'Windows OCR helper' = '.local/cs3-ocr.exe'
    'Hybrid OCR Python' = 'local overrides/ocr/python.exe'
    'Hybrid OCR detector' = '.local/ch_PP-OCRv5_det_mobile.onnx'
    'Hybrid OCR recognizer' = '.local/ch_PP-OCRv5_rec_mobile.onnx'
}

function Assert-CallerState {
    if ((Get-Location).Path -ne $caller -or $env:SHIZURU_SPECIMEN_FILES -ne '9' -or
        $null -ne $env:SHIZURU_SPECIMEN_MIB -or $env:SHIZURU_SPECIMEN_CONTROLS -ne '0') {
        throw 'Caller location or specimen environment changed.'
    }
}

function Assert-Launch {
    param([string[]]$Switches, [int]$ExpectedExitCode, [string]$ExpectedCommand, [string]$ExpectedSpecimenLimits)

    shizuru @Switches
    if ($LASTEXITCODE -ne $ExpectedExitCode) {
        throw "Expected exit code $ExpectedExitCode for '$Switches', got $LASTEXITCODE."
    }
    $expected = @(
        $repo
        $ExpectedCommand
        $ExpectedSpecimenLimits
        'local overrides/ocr/python.exe'
        'local overrides/yomitan'
    )
    if ((Get-Content -LiteralPath $trace -Raw).TrimEnd() -cne ($expected -join [Environment]::NewLine)) {
        throw "Unexpected npm invocation for '$Switches'. Expected '$ExpectedCommand'; got '$((Get-Content -LiteralPath $trace)[1])'."
    }
    Assert-CallerState
    Remove-Item -LiteralPath $trace
}

function Assert-LaunchFailure {
    param([object[]]$Switches, [int]$ExpectedExitCode, [string]$ExpectedError)

    $result = shizuru @Switches 2>&1
    if ($LASTEXITCODE -ne $ExpectedExitCode -or -not "$result".Contains($ExpectedError) -or
        (Test-Path -LiteralPath $trace)) {
        throw "Expected '$ExpectedError' before npm for '$Switches', got exit code $LASTEXITCODE and '$result'."
    }
    Assert-CallerState
}

$savedEnvironment = @{}
foreach ($name in 'PATH', 'ELECTRON_OVERRIDE_DIST_PATH', 'SHIZURU_OCR_PYTHON', 'SHIZURU_YOMITAN_DIR',
    'SHIZURU_SPECIMEN_FILES', 'SHIZURU_SPECIMEN_MIB', 'SHIZURU_SPECIMEN_CONTROLS') {
    $savedEnvironment[$name] = [Environment]::GetEnvironmentVariable($name)
}

try {
    New-Item -ItemType Directory -Path $caller, "$repo/tools", "$fixture/bin" -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot '../tools/shizuru.ps1') -Destination $launcher
    foreach ($relativePath in @($commonFiles.Values) + @($cs3Files.Values)) {
        $path = Join-Path $repo $relativePath
        New-Item -ItemType File -Path $path -Force | Out-Null
    }
    Set-Content -LiteralPath $fakeNpm -Value @'
@echo off
>npm-call.txt cd
>>npm-call.txt echo %*
>>npm-call.txt echo [%SHIZURU_SPECIMEN_FILES%][%SHIZURU_SPECIMEN_MIB%][%SHIZURU_SPECIMEN_CONTROLS%]
>>npm-call.txt echo %SHIZURU_OCR_PYTHON%
>>npm-call.txt echo %SHIZURU_YOMITAN_DIR%
if "%6"=="--indices" exit /b 37
if "%9"=="--indices" exit /b 37
exit /b 0
'@
    # Prevent the fixture from resolving a real npm, even in the missing-npm checks.
    $env:PATH = Join-Path $fixture 'bin'
    $env:ELECTRON_OVERRIDE_DIST_PATH = $null
    $env:SHIZURU_OCR_PYTHON = 'local overrides/ocr/python.exe'
    $env:SHIZURU_YOMITAN_DIR = 'local overrides/yomitan'
    $env:SHIZURU_SPECIMEN_FILES = '9'
    $env:SHIZURU_SPECIMEN_MIB = $null
    $env:SHIZURU_SPECIMEN_CONTROLS = '0'

    Push-Location -LiteralPath $caller
    try {
        Set-Alias -Name shizuru -Value $launcher -Scope Local
        $electronOverride = Join-Path $repo 'overlay/local Electron'
        New-Item -ItemType File -Path (Join-Path $electronOverride 'electron.exe') -Force | Out-Null
        foreach ($game in '-sen3', '-rewrite') {
            if ($game -eq '-rewrite') {
                foreach ($relativePath in $cs3Files.Values) {
                    Remove-Item -LiteralPath (Join-Path $repo $relativePath)
                }
                $requiredFiles = $commonFiles
                $command = '--prefix overlay start -- --game rewrite --full-client --yomitan --gameplay'
                $subtitles = '--official-english --rewrite-policy record-candidate'
                $tail = '--log'
                $limits = '[9][][0]'
            } else {
                $requiredFiles = $commonFiles + $cs3Files
                $command = '--prefix overlay start -- --full-client --gameplay --yomitan --mouse-lookup --hybrid-ocr'
                $subtitles = '--official-english --official-index .local/i42/reading.json.gz'
                $tail = '--specimens --log'
                $limits = '[1024][8192][16]'
            }
            $gameplay = "$command $subtitles $tail"
            $gameplayWithoutSubtitles = "$command $tail"
            $debugWithoutSubtitles = $gameplayWithoutSubtitles.Replace('--gameplay', '--indices')
            Assert-Launch @($game) 0 $gameplay $limits
            Assert-Launch @($game, '-debug') 37 ($gameplay.Replace('--gameplay', '--indices')) $limits
            if ($game -eq '-rewrite') {
                Assert-LaunchFailure @($game, '-ost') 2 'Use shizuru -rewrite -ost-terminal.'
                Assert-LaunchFailure @($game, '-OST', '-debug', '-nosubs') 2 'Use shizuru -rewrite -ost-terminal.'
            } else {
                Assert-Launch @($game, '-ost') 0 "$gameplay --ost" $limits
                Assert-Launch @($game, '-ost', '-debug', '-nosubs') 37 "$debugWithoutSubtitles --ost" $limits
            }
            Assert-Launch @($game, '-ost-terminal') 0 "$gameplay --ost-terminal" $limits
            Assert-Launch @($game, '-debug', '-nosubs', '-ost-terminal') 37 "$debugWithoutSubtitles --ost-terminal" $limits

            if ($game -eq '-sen3') {
                $index = Join-Path $repo $cs3Files['Custom official English index']
                Remove-Item -LiteralPath $index
            }
            Assert-Launch @($game, '-nosubs') 0 $gameplayWithoutSubtitles $limits
            Assert-Launch @($game, '-debug', '-nosubs') 37 $debugWithoutSubtitles $limits
            Assert-Launch @($game, '-nosubs', '-debug') 37 $debugWithoutSubtitles $limits
            if ($game -eq '-sen3') {
                New-Item -ItemType File -Path $index | Out-Null
            }

            foreach ($name in $requiredFiles.Keys) {
                $path = Join-Path $repo $requiredFiles[$name]
                Remove-Item -LiteralPath $path
                Assert-LaunchFailure @($game) 1 "$name missing at"
                if ($name -ne 'Custom official English index') {
                    Assert-LaunchFailure @($game, '-nosubs') 1 "$name missing at"
                }
                New-Item -ItemType File -Path $path | Out-Null
            }

            $defaultElectron = Join-Path $repo $commonFiles['Electron binary']
            Remove-Item -LiteralPath $defaultElectron
            foreach ($value in 'local Electron', $electronOverride) {
                $env:ELECTRON_OVERRIDE_DIST_PATH = $value
                Assert-Launch @($game) 0 $gameplay $limits
            }
            $env:ELECTRON_OVERRIDE_DIST_PATH = $null
            New-Item -ItemType File -Path $defaultElectron | Out-Null
        }

        foreach ($invalid in @(@(), @('-debug'), @('-nosubs'), @('-sen4'), @('-sen'), @('-rew'), @('-sen3', '-deb'),
            @('-rewrite', '-deb'), @('-sen3', '-sen3'), @('-rewrite', '-rewrite'), @('-sen3', '-rewrite'), @('-rewrite', '-sen3'),
            @('-sen3', '-debug', 'extra'), @('-rewrite', '-debug', 'extra'), @('-debug', '-sen3'), @('-debug', '-rewrite'),
            @('-sen3:true'), @('-rewrite:true'), @($true), (,@()), @('-sen3', $true), @('-rewrite', $true),
            @('-nosubs', '-sen3'), @('-nosubs', '-rewrite'), @('-sen3', '-nosub'), @('-rewrite', '-nosub'),
            @('-sen3', '-nosubs', '-NoSubs'), @('-rewrite', '-nosubs', '-nosubs'), @('-sen3', '-debug', '-debug'),
            @('-rewrite', '-debug', '-debug'), @('-sen3', '-nosubs', '-rewrite'), @('-rewrite', '-nosubs', $true),
            @('-sen3', '-nosubs:true'), @('-rewrite', '-nosubs', '-debug', 'extra'),
            @('-sen3', '-ost', '-ost-terminal'), @('-sen3', '-ost-terminal', '-OST-terminal'), @('-sen3', '-ost-t'),
            @('-sen3', '-ost', '-OST'), @('-rewrite', '-os'), @('-sen3', '-ost', '-debug', '-nosubs', 'extra'))) {
            Assert-LaunchFailure -Switches $invalid -ExpectedExitCode 2 -ExpectedError 'Usage: shizuru -sen3 [-debug] [-nosubs] [-ost | -ost-terminal] or shizuru -rewrite [-debug] [-nosubs] [-ost-terminal].'
        }

        Remove-Item -LiteralPath $fakeNpm
        Assert-LaunchFailure @('-sen3') 1 'npm.cmd is missing from PATH.'
        Assert-LaunchFailure @('-rewrite') 1 'npm.cmd is missing from PATH.'
    } finally {
        Pop-Location
    }
} finally {
    foreach ($name in $savedEnvironment.Keys) {
        Set-Item -LiteralPath "Env:$name" -Value $savedEnvironment[$name]
    }
    $resolved = Resolve-Path -LiteralPath $fixture -ErrorAction SilentlyContinue
    if ($resolved -and $resolved.ProviderPath -eq $fixture) {
        Remove-Item -LiteralPath $resolved.ProviderPath -Recurse -Force
    }
}

Write-Output 'Shizuru launcher checks passed.'
