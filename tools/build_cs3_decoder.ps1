param(
    [Parameter(Mandatory = $true)][string]$Source
)
$ErrorActionPreference = 'Stop'
if (-not (Get-Command cl.exe -ErrorAction SilentlyContinue)) {
    throw 'Run this script from a Visual Studio x64 Developer PowerShell with the C++ tools installed.'
}
$sourceRoot = (Resolve-Path -LiteralPath $Source).Path
$repoRoot = Split-Path -Parent $PSScriptRoot
$directory = Join-Path $repoRoot '.local/cs3-decoder'
$headers = Join-Path $directory 'upstream/headers'
New-Item -ItemType Directory -Force $headers, (Join-Path $directory 'headers') | Out-Null

# Hash the normalized text so Git line-ending settings do not affect verification.
$expected = @{
    'CS3InstructionsSet.h' = '094957e43600af9483bd02e84a96ce4a6124f8e8aa83cf298acc885a056bfef7'
    'exceptions.h' = 'd178ee29a5079c0608f0b28b75bcdcb610180b4168d2203deda157c2da87ec15'
}
foreach ($name in $expected.Keys) {
    $contents = [IO.File]::ReadAllText((Join-Path $sourceRoot "headers/$name")).Replace("`r`n", "`n")
    $bytes = [Text.Encoding]::UTF8.GetBytes($contents)
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        $hash = [BitConverter]::ToString($sha.ComputeHash($bytes)).Replace('-', '').ToLowerInvariant()
    } finally {
        $sha.Dispose()
    }
    if ($hash -ne $expected[$name]) {
        throw "Unexpected decoder source in $name. Use the pinned SenScriptsDecompiler revision."
    }
    [IO.File]::WriteAllBytes((Join-Path $headers $name), $bytes)
}
# The bridge supplies the read-only declarations. The original Qt headers are unnecessary.
foreach ($name in @('functions.h', 'utilities.h')) {
    [IO.File]::WriteAllText((Join-Path $directory "headers/$name"), '')
}
$bridge = Join-Path $repoRoot 'shizuru/engines/phyre/sen3/native/cs3_decoder.cpp'
Push-Location $directory
try {
    & cl.exe /nologo /std:c++20 /EHsc /utf-8 /O2 /LD /I. /Fecs3_decoder.dll $bridge
    if ($LASTEXITCODE -ne 0) { throw 'The CS3 decoder build failed.' }
} finally {
    Pop-Location
}
