#requires -Version 7.2
param([switch]$Refresh, [string]$LocalArtwork, [switch]$Offline)

& "$PSScriptRoot/preload-ost-art.ps1" -Game rewrite @PSBoundParameters
exit $LASTEXITCODE
