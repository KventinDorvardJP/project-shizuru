#requires -Version 7.2
# Setup only. The reviewed manifest supplies every URL, never a game or local path.
param(
    [Parameter(Mandatory)][ValidateSet('sen3', 'rewrite')][string]$Game,
    [switch]$Refresh, [string]$LocalArtwork, [switch]$Offline
)

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$manifest = if ($Game -eq 'rewrite') {
    Join-Path $root 'shizuru/engines/siglus/rewrite/releases.json'
} else {
    Join-Path $root 'shizuru/engines/phyre/sen3/sen3_releases.json'
}
$releases = Get-Content -LiteralPath $manifest -Raw -Encoding utf8 | ConvertFrom-Json -AsHashtable
if ($releases -isnot [Collections.IDictionary] -or !$releases.Count) { throw 'Empty release manifest.' }
$maxBytes = 2MB

function Assert-RegularPath([string]$Path) {
    if ([IO.File]::GetAttributes($Path) -band [IO.FileAttributes]::ReparsePoint) {
        throw 'Refusing a link or junction.'
    }
}

function Read-Cover([string]$Path) {
    Assert-RegularPath $Path
    $file = [IO.File]::OpenRead($Path)
    try {
        if (!$file.Length -or $file.Length -gt $maxBytes) { throw 'Invalid file size.' }
        return ,([IO.BinaryReader]::new($file)).ReadBytes($file.Length)
    } finally {
        $file.Dispose()
    }
}

function Get-Digest([byte[]]$Data) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Data)).ToLowerInvariant()
}

function Assert-Cover([byte[]]$Data, [string]$Pin, [string]$Format) {
    if (!$Data.Length -or $Data.Length -gt $maxBytes) { throw 'Invalid image size.' }
    if ((Get-Digest $Data) -cne $Pin) { throw 'Unreviewed image digest.' }
    # Only pinned bytes reach the Windows image decoder. Keep the stream alive through decode.
    $stream = [IO.MemoryStream]::new($Data, $false)
    try {
        $image = [Drawing.Image]::FromStream($stream, $false, $true)
        try {
            # Format comes from the approved URL extension (jpeg or png).
            if ($image.RawFormat.Guid -ne [Drawing.Imaging.ImageFormat]::$Format.Guid) {
                throw 'Unexpected image format.'
            }
            if ($image.Width -gt 2048 -or $image.Height -gt 2048 -or
                10 * [Math]::Abs($image.Width - $image.Height) -gt $image.Height) {
                throw 'Invalid cover dimensions.'
            }
        } finally {
            $image.Dispose()
        }
    } finally {
        $stream.Dispose()
    }
}

function Find-LocalCovers([string]$Folder) {
    $found = @{}
    if (!$Folder) { return $found }
    try {
        $path = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Folder)
        Assert-RegularPath $path
        $options = [IO.EnumerationOptions]::new()
        $options.RecurseSubdirectories = $true
        $options.MaxRecursionDepth = 4
        $options.AttributesToSkip = [IO.FileAttributes]::ReparsePoint
        $remaining = 2048
        $covers = 64
        foreach ($entry in ([IO.DirectoryInfo]::new($path)).EnumerateFileSystemInfos('*', $options)) {
            if (--$remaining -lt 0 -or !$covers) { break }
            if ($entry -is [IO.FileInfo] -and ($entry.Name -eq 'cover.jpg' -or
                ($Game -eq 'rewrite' -and $entry.Extension -in '.jpg', '.jpeg', '.png' -and
                    ($entry.BaseName -eq 'cover' -or $entry.BaseName -in $releases.Keys)))) {
                $covers--
                try {
                    $data = Read-Cover $entry.FullName
                    $digest = Get-Digest $data
                    if ($digest -cin $releases.Values.sha256) { $found[$digest] = $data }
                } catch { continue }
            }
        }
    } catch {
        Write-Warning 'Could not complete the optional local artwork search.'
    }
    return $found
}

function Get-PublicCover([uri]$Url, [string]$Format) {
    # GetAsync buffers the entire response under the same byte and time limits, even
    # with chunked transfer or a missing Content-Length.
    $response = $client.GetAsync($Url).GetAwaiter().GetResult()
    try {
        if ([int]$response.StatusCode -ne 200) { throw "HTTP $([int]$response.StatusCode)." }
        $headers = $response.Content.Headers
        if ($headers.ContentType.MediaType -ne "image/$Format" -or $headers.ContentEncoding.Count) {
            throw 'Unexpected image content type or encoding.'
        }
        return ,$response.Content.ReadAsByteArrayAsync().GetAwaiter().GetResult()
    } finally {
        $response.Dispose()
    }
}

function Save-Cover([string]$Path, [byte[]]$Data) {
    $temp = Join-Path $cache "$([guid]::NewGuid()).tmp"
    $file = [IO.File]::Open($temp, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try {
        try { $file.Write($Data, 0, $Data.Length) } finally { $file.Dispose() }
        [IO.File]::Move($temp, $Path, $true)
    } finally {
        [IO.File]::Delete($temp)
    }
}

function Install-Cover([string]$Slug, $Release) {
    if ($Slug -cnotmatch '\A[a-z0-9]+(?:-[a-z0-9]+)*\z' -or
        $Slug -match '^(con|prn|aux|nul|com[0-9]|lpt[0-9])$') { throw 'Invalid release slug.' }
    $pin = $Release.sha256
    if ($pin -isnot [string] -or $pin -cnotmatch '\A[a-f0-9]{64}\z') { throw 'Invalid image pin.' }
    $url = $Release.url
    if ($Game -eq 'rewrite') {
        # PowerShell's -ceq can ignore invisible characters in a URL.
        $approved = 'https://is1-ssl.mzstatic.com/image/thumb/Music4/v4/5b/d8/38/5bd83805-f97d-2192-e039-897bb981816b/4933032006831_cover.png/600x600bf-60.jpg'
        if ($Slug -cne 'rewrite-ost' -or $Release.album -isnot [string] -or
            !$Release.album.Equals('Rewrite Original SoundTrack') -or $url -isnot [string] -or !$url.Equals($approved)) {
            throw 'Unapproved Rewrite+ release or image URL.'
        }
    } elseif ($Slug.StartsWith('rewrite-') -or $url -isnot [string] -or
        ($url -cne 'https://www.falcom.co.jp/sen/product/img/m079.jpg' -and
        $url -cnotmatch '\Ahttps://www\.falcom\.co\.jp/page/wp-content/uploads/[0-9]{4}/[0-9]{2}/thumb-[0-9]+\.(jpg|png)\z')) {
        throw 'Unapproved image URL.'
    }
    $format = if ($url.EndsWith('.png')) { 'png' } else { 'jpeg' }
    $path = Join-Path $cache "$Slug.img"
    if ([IO.File]::Exists($path)) {
        Assert-RegularPath $path
        if (!$Refresh) {
            try {
                Assert-Cover (Read-Cover $path) $pin $format
                return 'cached'
            } catch { } # Replace only after acquiring a verified cover.
        }
    }
    if ($localCovers.Contains($pin)) {
        $data = $localCovers[$pin]
        $status = 'local'
    } elseif ($Offline) {
        throw 'No verified local cover. Run setup online or supply -LocalArtwork.'
    } else {
        $data = Get-PublicCover $url $format
        $status = 'downloaded'
    }
    Assert-Cover $data $pin $format
    Save-Cover $path $data
    return $status
}

$private = Join-Path $root '.local'
$cache = Join-Path $private 'ost-art'
foreach ($directory in $private, $cache) {
    [void][IO.Directory]::CreateDirectory($directory)
    Assert-RegularPath $directory
}
$localCovers = Find-LocalCovers $LocalArtwork
$handler = [Net.Http.HttpClientHandler]::new()
$handler.AllowAutoRedirect = $false
$handler.UseCookies = $false
$handler.UseDefaultCredentials = $false
$handler.AutomaticDecompression = [Net.DecompressionMethods]::None
$client = [Net.Http.HttpClient]::new($handler)
$client.Timeout = [TimeSpan]::FromSeconds(12)
$client.MaxResponseContentBufferSize = $maxBytes
$failed = 0
try {
    foreach ($slug in $releases.Keys) {
        try {
            $status = Install-Cover $slug $releases[$slug]
            Write-Output "$slug - $status"
        } catch {
            $failed++
            Write-Warning "$slug - failed. $($_.Exception.Message)"
        }
    }
} finally {
    $client.Dispose()
}
if ($failed) { exit 1 }
exit 0
