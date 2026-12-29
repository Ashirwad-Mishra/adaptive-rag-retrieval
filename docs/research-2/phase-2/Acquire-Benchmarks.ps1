param([switch]$VerifyOnly)
$ErrorActionPreference = 'Stop'
$root = (Resolve-Path (Join-Path $PSScriptRoot '../../..')).Path
$raw = Join-Path $root 'data/research-2/phase-2/raw'
$manifest = Get-Content (Join-Path $PSScriptRoot 'benchmark-release-v1.json') -Raw | ConvertFrom-Json
if (-not $VerifyOnly -and -not (Test-Path -LiteralPath $raw))
{
    New-Item -ItemType Directory -Path $raw | Out-Null
}
function Test-Archive($Path, $Archive)
{
    $item = Get-Item -LiteralPath $Path
    if ($item.Length -ne $Archive.bytes -or
        (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ne $Archive.sha256)
    {
        throw "Size or SHA-256 mismatch for $Path"
    }
}
foreach ($dataset in $manifest.datasets)
{
    foreach ($archive in $dataset.archives)
    {
        $target = Join-Path $raw $archive.filename
        if ($VerifyOnly -or (Test-Path -LiteralPath $target))
        {
            Test-Archive $target $archive
        }
        else
        {
            $free = (Get-Item -LiteralPath $raw).PSDrive.Free
            if ($null -eq $free -or $free -lt ($archive.bytes + 1GB))
            {
                throw 'Insufficient free space for acquisition plus working headroom'
            }
            $part = "$target.part"
            if (Test-Path -LiteralPath $part)
            {
                throw "A prior download is incomplete at $part. Inspect it before retrying."
            }
            curl.exe -fLsS --max-time 600 --max-filesize $archive.bytes --output $part $archive.url
            if ($LASTEXITCODE -ne 0)
            {
                throw "Download failed at $part"
            }
            Test-Archive $part $archive
            Move-Item -LiteralPath $part -Destination $target
        }
        Write-Output "$($archive.filename) $($archive.bytes) bytes SHA-256 verified"
    }
}
