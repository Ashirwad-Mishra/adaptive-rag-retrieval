[CmdletBinding()]
param(
    [switch]$Lan,
    [switch]$Initialize,
    [switch]$Demo,
    [switch]$Qr,
    [int]$Port = 8080,
    [int]$AdminPort = 8081,
    [string]$Database,
    [string]$Certificate,
    [string]$PrivateKey,
    [string]$StudentHost,
    [string]$PublicOrigin
)
$ErrorActionPreference = 'Stop'
$projectPath = $PSScriptRoot
$python = Join-Path $projectPath '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $python))
{
    throw 'The project virtual environment Python was not found.'
}
if ($Demo)
{
    if ($Database -or $Lan)
    {
        throw 'Demonstration mode uses a temporary database and stays on localhost.'
    }
    if (-not $PSBoundParameters.ContainsKey('Port')) { $Port = 18080 }
    if (-not $PSBoundParameters.ContainsKey('AdminPort')) { $AdminPort = 18081 }
}
if ([bool]$Certificate -ne [bool]$PrivateKey)
{
    throw 'Provide both -Certificate and -PrivateKey when enabling HTTPS.'
}
if (-not $Database)
{
    $name = if ($Demo) { 'demo.sqlite3' } else { 'research.sqlite3' }
    $Database = Join-Path (Join-Path $env:LOCALAPPDATA 'AdaptiveRAG-Human-Evaluation') $name
}
$Database = [System.IO.Path]::GetFullPath($Database)
$prefix = @('-B', '-m', 'app.human_portal', '--db', $Database, '--project', $projectPath)
Push-Location -LiteralPath $projectPath
try
{
    if (-not $Demo -and -not (Test-Path -LiteralPath $Database))
    {
        if (-not $Initialize)
        {
            throw 'On first use, add -Initialize to choose the local administrator password.'
        }
        $initial = @('init')
        if ($Demo) { $initial += '--demo' }
        & $python @prefix @initial
        if ($LASTEXITCODE -ne 0) { throw 'Portal initialization failed.' }
    }
    $mode = if ($Demo) { 'demo' } else { 'research' }
    $arguments = @('serve', '--port', "$Port", '--admin-port', "$AdminPort", '--expect-mode', $mode)
    if ($Demo) { $arguments += '--disposable-demo' }
    if ($Certificate -and $PrivateKey)
    {
        $arguments += @('--certfile', $Certificate, '--keyfile', $PrivateKey)
    }
    if ($StudentHost) { $arguments += @('--student-host', $StudentHost) }
    if ($PublicOrigin) { $arguments += @('--public-origin', $PublicOrigin) }
    if ($Lan)
    {
        $arguments += '--lan'
        $ips = Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue
        foreach ($ip in $ips)
        {
            if ($ip.IPAddress -notlike '127.*' -and $ip.IPAddress -notlike '169.254.*' -and $ip.AddressState -eq 'Preferred')
            {
                $arguments += @('--host-name', $ip.IPAddress)
            }
        }
    }
    if ($Qr) { $arguments += '--qr' }
    & $python @prefix @arguments
    if ($LASTEXITCODE -ne 0) { throw 'Portal exited with an error.' }
}
finally
{
    Pop-Location
}
