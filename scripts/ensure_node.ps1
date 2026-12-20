# Sanyam Experimental — Windows Node.js bootstrapper.
# Prints the bin directory containing a Node.js 20+ runtime on stdout.
# Diagnostics go to stderr only so batch scripts can capture the path safely.

$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"

$Root = Split-Path -Parent $PSScriptRoot

function Test-NodeDir([string]$dir) {
    if (-not $dir) { return $false }
    $exe = Join-Path $dir "node.exe"
    if (-not (Test-Path $exe)) { return $false }
    try {
        & $exe -e "process.exit(Number(process.versions.node.split('.')[0]) >= 20 ? 0 : 1)" *> $null
        return ($LASTEXITCODE -eq 0)
    } catch {
        return $false
    }
}

function Find-OnPath {
    $cmd = Get-Command node -ErrorAction SilentlyContinue
    if ($cmd -and $cmd.Source) {
        $dir = Split-Path -Parent $cmd.Source
        if (Test-NodeDir $dir) { return $dir }
    }
    return $null
}

# 1) Existing Node.js 20+ on PATH
$found = Find-OnPath
if ($found) {
    Write-Output $found
    exit 0
}

# 2) Project-local runtime prepared by an earlier setup
$local = Join-Path $Root ".runtime\node"
if (Test-NodeDir $local) {
    Write-Output $local
    exit 0
}

# 3) Download the official Node.js LTS zip into .runtime\node
try {
    $arch = "x64"
    if ($env:PROCESSOR_ARCHITECTURE -match "ARM64") { $arch = "arm64" }

    $version = $env:NODE_VERSION
    if (-not $version) {
        try {
            $index = Invoke-RestMethod -UseBasicParsing -TimeoutSec 25 "https://nodejs.org/dist/index.json"
            $lts = @($index | Where-Object { $_.lts } | Select-Object -First 1)
            if ($lts.Count -gt 0) { $version = ([string]$lts[0].version).TrimStart("v") }
        } catch { }
    }
    if (-not $version) { $version = "22.20.0" }

    $url = "https://nodejs.org/dist/v$version/node-v$version-win-$arch.zip"
    [Console]::Error.WriteLine("Node.js 20+ not found - installing Node.js $version (win-$arch) into .runtime\node")
    $tmp = Join-Path $env:TEMP ("sanyam-node-" + [Guid]::NewGuid().ToString("N"))
    New-Item -ItemType Directory -Force -Path $tmp | Out-Null
    $zip = Join-Path $tmp "node.zip"
    try {
        Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip -TimeoutSec 180
        Expand-Archive -Path $zip -DestinationPath $tmp -Force
        $inner = Get-ChildItem -Path $tmp -Directory | Select-Object -First 1
        if (-not $inner) { throw "Node archive did not contain a directory." }
        $runtime = Join-Path $Root ".runtime"
        if (-not (Test-Path $runtime)) { New-Item -ItemType Directory -Force -Path $runtime | Out-Null }
        if (Test-Path $local) { Remove-Item -Path $local -Recurse -Force }
        Move-Item -Path $inner.FullName -Destination $local
    } finally {
        if (Test-Path $tmp) { Remove-Item -Path $tmp -Recurse -Force -ErrorAction SilentlyContinue }
    }

    if (Test-NodeDir $local) {
        Write-Output $local
        exit 0
    }
    throw "Downloaded Node.js could not be verified."
} catch {
    [Console]::Error.WriteLine("ERROR: Could not prepare Node.js 20+: " + $_.Exception.Message)
    [Console]::Error.WriteLine("Install Node.js 20+ from https://nodejs.org/ or check your internet connection and run setup again.")
    exit 1
}
