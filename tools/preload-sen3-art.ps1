#requires -Version 7.2
param([switch]$Refresh, [string]$LocalArtwork)

& "$PSScriptRoot/preload-ost-art.ps1" -Game sen3 @PSBoundParameters
exit $LASTEXITCODE
