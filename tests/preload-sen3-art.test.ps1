# Check both games with pwsh -NoProfile -File tests/preload-sen3-art.test.ps1.
#requires -Version 7.2
$ErrorActionPreference = 'Stop'
$repo = Join-Path ([IO.Path]::GetTempPath()) "Shizuru artwork $([guid]::NewGuid())"
$setup = Join-Path $repo 'tools/preload-sen3-art.ps1'
$manifest = Join-Path $repo 'shizuru/engines/phyre/sen3/sen3_releases.json'
$cache = Join-Path $repo '.local/ost-art'
$target = Join-Path $cache 'sen3-upper.img'
$folder = Join-Path $repo 'collection'

# Replace only the handler in a temporary copy so that even the failure paths stay offline.
Add-Type -ReferencedAssemblies System.Net.Http,System.Net.Primitives -TypeDefinition @'
using System;
using System.Net;
using System.Net.Http;
using System.Threading;
using System.Threading.Tasks;
public sealed class FixtureHandler : HttpClientHandler {
    public static int Requests;
    public static byte[] Body;
    public static string Mime = "image/jpeg";
    public static int Status = 200;
    protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken token) {
        Requests++;
        if (AllowAutoRedirect || UseCookies || Credentials != null || AutomaticDecompression != DecompressionMethods.None ||
            request.Method != HttpMethod.Get || request.Content != null || !token.CanBeCanceled)
            throw new InvalidOperationException("Unexpected request settings.");
        if (Status == 0) return Task.FromCanceled<HttpResponseMessage>(new CancellationToken(true));
        var response = new HttpResponseMessage((HttpStatusCode)Status);
        response.Content = new ByteArrayContent(Body);
        response.Content.Headers.ContentType = new System.Net.Http.Headers.MediaTypeHeaderValue(Mime);
        return Task.FromResult(response);
    }
}
'@

function New-Image([Drawing.Imaging.ImageFormat]$Format, [int]$Width = 64, [int]$Height = 64) {
    $bitmap = [Drawing.Bitmap]::new($Width, $Height)
    $stream = [IO.MemoryStream]::new()
    try {
        $bitmap.Save($stream, $Format)
        return ,$stream.ToArray()
    } finally {
        $stream.Dispose()
        $bitmap.Dispose()
    }
}

function Digest([byte[]]$Data) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Data)).ToLowerInvariant()
}

function Check-Run([string]$Expected, [int]$Code, [int]$Requests, [hashtable]$Options = @{}) {
    $releases | ConvertTo-Json | Set-Content -LiteralPath $manifest
    [FixtureHandler]::Requests = 0
    $result = & $setup @Options 3>&1
    if ($LASTEXITCODE -ne $Code -or [FixtureHandler]::Requests -ne $Requests -or
        "$result" -notlike "*$Expected*") {
        throw "Expected '$Expected', exit $Code, $Requests requests. Got '$result', exit $LASTEXITCODE, $([FixtureHandler]::Requests) requests."
    }
    if ((Get-ChildItem -LiteralPath $cache -Filter '*.tmp')) { throw 'Staging file leaked.' }
}

try {
    New-Item -ItemType Directory -Path (Split-Path $setup), (Split-Path $manifest), "$folder/disc" -Force | Out-Null
    $tools = Join-Path $PSScriptRoot '../tools'
    Copy-Item -LiteralPath "$tools/preload-sen3-art.ps1", "$tools/preload-rewrite-art.ps1" -Destination "$repo/tools"
    $source = Get-Content -LiteralPath "$tools/preload-ost-art.ps1" -Raw
    $stub = $source.Replace('[Net.Http.HttpClientHandler]::new()', '[FixtureHandler]::new()')
    if ($source -eq $stub) { throw 'Unable to install isolated HTTP handler.' }
    Set-Content -LiteralPath "$repo/tools/preload-ost-art.ps1" -Value $stub
    $jpg = New-Image ([Drawing.Imaging.ImageFormat]::Jpeg)
    $png = New-Image ([Drawing.Imaging.ImageFormat]::Png)
    $url = 'https://www.falcom.co.jp/page/wp-content/uploads/2021/01/thumb-123.jpg'
    $upper = @{album='Upper'; url=$url; sha256=(Digest $jpg)}
    $releases = @{'sen3-upper'=$upper}
    [FixtureHandler]::Body = $jpg
    [FixtureHandler]::Status = 0
    Check-Run 'failed' 1 1
    if (Test-Path -LiteralPath $target) { throw 'Offline first run produced a file.' }

    [IO.File]::WriteAllBytes("$folder/disc/cover.jpg", $jpg)
    Check-Run 'sen3-upper - local' 0 0 @{LocalArtwork=$folder}
    Check-Run 'cached' 0 0
    $refresh = @{Refresh=$true}
    foreach ($status in 0, 302, 404) {
        [FixtureHandler]::Status = $status
        Check-Run 'failed' 1 1 $refresh
    }
    [FixtureHandler]::Status = 200
    [FixtureHandler]::Mime = 'text/html'
    Check-Run 'content type' 1 1 $refresh
    [FixtureHandler]::Mime = 'image/jpeg'
    [FixtureHandler]::Body = $png
    Check-Run 'digest' 1 1 $refresh
    [FixtureHandler]::Body = [byte[]]::new(2MB + 1)
    Check-Run 'failed' 1 1 $refresh
    if ((Digest ([IO.File]::ReadAllBytes($target))) -ne $upper.sha256) { throw 'Lost cached file.' }

    # Pin synthetic invalid content to exercise validation beyond the digest check.
    foreach ($bad in @([byte[]](1,2,3), $png, (New-Image ([Drawing.Imaging.ImageFormat]::Jpeg) 2049 2049),
        (New-Image ([Drawing.Imaging.ImageFormat]::Jpeg) 64 32))) {
        [FixtureHandler]::Body = $bad
        $upper.sha256 = Digest $bad
        Check-Run 'failed' 1 1 $refresh
    }
    $upper.sha256 = Digest $jpg
    [FixtureHandler]::Body = $jpg
    [IO.File]::WriteAllBytes($target, [byte[]](1,2,3))
    Check-Run 'downloaded' 0 1
    Check-Run 'cached' 0 0
    Check-Run 'downloaded' 0 1 $refresh
    foreach ($invalid in $url.Replace('https:', 'http:'), $url.Replace('co.jp/', 'co.jp.evil/'),
        $url.Replace('www.', 'user@www.'), "${url}?token=value", $url.Replace('.jpg', '.mp3')) {
        $upper.url = $invalid
        Check-Run 'Unapproved' 1 0 $refresh
    }
    $upper.url = $url
    $releases['../escape'] = $upper
    $releases['sen3-lower'] = @{album='Lower'; url=$url.Replace('.jpg','.png'); sha256=(Digest $png)}
    [FixtureHandler]::Body = $png
    [FixtureHandler]::Mime = 'image/png'
    Check-Run 'sen3-lower - downloaded' 1 1
    if (Test-Path -LiteralPath "$repo/.local/escape.img") { throw 'Escaped private cache.' }
    $releases.Remove('../escape')
    Check-Run 'cached' 0 0
    $releases['rewrite-ost'] = $upper
    Check-Run 'Unapproved' 1 0

    # Exercise the Rewrite+ entry point in the same private cache. The HTTP
    # double serves a synthetic image under the actual reviewed release URL.
    $sen3 = $target
    $setup = Join-Path $repo 'tools/preload-rewrite-art.ps1'
    $manifest = Join-Path $repo 'shizuru/engines/siglus/rewrite/releases.json'
    $target = Join-Path $cache 'rewrite-ost.img'
    New-Item -ItemType Directory -Path (Split-Path $manifest) -Force | Out-Null
    $releases = Get-Content -LiteralPath "$PSScriptRoot/../shizuru/engines/siglus/rewrite/releases.json" -Raw |
        ConvertFrom-Json -AsHashtable
    $ost = $releases['rewrite-ost']
    $ost.sha256 = Digest $jpg
    $url = $ost.url
    $album = $ost.album
    [FixtureHandler]::Mime = 'image/jpeg'
    [FixtureHandler]::Body = $jpg
    Check-Run 'No verified local cover' 1 0 @{Offline=$true}
    if (Test-Path -LiteralPath $target) { throw 'Cross-game cache collision.' }
    Check-Run 'rewrite-ost - local' 0 0 @{LocalArtwork=$folder; Offline=$true}
    [IO.File]::Move("$folder/disc/cover.jpg", "$folder/disc/rewrite-ost.jpeg")
    Check-Run 'rewrite-ost - local' 0 0 @{LocalArtwork=$folder; Offline=$true; Refresh=$true}
    Check-Run 'cached' 0 0 @{Offline=$true}
    Check-Run 'cached' 0 0
    Check-Run 'No verified local cover' 1 0 @{Offline=$true; Refresh=$true}
    [FixtureHandler]::Body = $png
    Check-Run 'digest' 1 1 $refresh
    foreach ($invalid in $url.Replace('https:', 'http:'), $url.Replace('mzstatic.com/', 'mzstatic.com.evil/'),
        $url.Replace('mzstatic', ('mz' + [char]0x200B + 'static')),
        $url.Replace('600x600', '128x128'), "$url#fragment", $upper.url) {
        $ost.url = $invalid
        Check-Run 'Unapproved' 1 0 $refresh
    }
    $ost.url = $url
    $ost.album = 'Other'
    Check-Run 'Unapproved' 1 0 $refresh
    $ost.album = $album
    $releases['sen3-upper'] = $ost
    Check-Run 'Unapproved' 1 0
    $releases.Remove('sen3-upper')
    foreach ($path in $sen3, $target) {
        if ((Digest ([IO.File]::ReadAllBytes($path))) -ne $ost.sha256) { throw 'Lost a verified cover.' }
    }
    [IO.File]::WriteAllBytes($target, [byte[]](4,5,6))
    Check-Run 'No verified local cover' 1 0 @{Offline=$true}
    [FixtureHandler]::Body = $jpg
    Check-Run 'rewrite-ost - downloaded' 0 1
    Check-Run 'cached' 0 0 @{Offline=$true}
    $outside = Join-Path $repo 'outside'
    [void][IO.Directory]::CreateDirectory($outside)
    [IO.Directory]::Move($cache, "$repo/saved")
    New-Item -ItemType Junction -Path $cache -Target $outside | Out-Null
    try {
        try { & $setup } catch { if ($_ -match 'link or junction') { $blocked = $true } else { throw } }
        if (!$blocked -or (Get-ChildItem -LiteralPath $outside)) { throw 'Followed cache junction.' }
    } finally {
        [IO.Directory]::Delete($cache)
    }
    'Sen3 and Rewrite+ cover setup checks passed.'
} finally {
    $resolved = Resolve-Path -LiteralPath $repo -ErrorAction SilentlyContinue
    if ($resolved -and $resolved.ProviderPath -eq $repo) {
        Remove-Item -LiteralPath $resolved.ProviderPath -Force -Recurse
    }
}
