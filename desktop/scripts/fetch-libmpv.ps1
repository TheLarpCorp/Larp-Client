# Downloads the libmpv developer build (shinchiro/mpv-winbuild-cmake, latest GitHub release) into src-tauri\libmpv.
# Needs Windows 10 1803+ (built-in tar.exe reads .7z).
$ErrorActionPreference = 'Stop'
$dest = Join-Path (Split-Path -Parent $MyInvocation.MyCommand.Path) '..\src-tauri\libmpv'
if (Test-Path "$dest\libmpv-2.dll") { Write-Host "libmpv already present in $dest"; exit 0 }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$rel = Invoke-RestMethod 'https://api.github.com/repos/shinchiro/mpv-winbuild-cmake/releases/latest' -Headers @{ 'User-Agent' = 'larpify-build' }
$asset = $rel.assets | Where-Object { $_.name -match '^mpv-dev-x86_64-\d{8}-git-\w+\.7z$' } | Select-Object -First 1
if (-not $asset) { throw "No mpv-dev-x86_64 asset in release $($rel.tag_name)" }
$tmp = Join-Path $env:TEMP ('mpvdev_' + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory $tmp | Out-Null
try {
    Write-Host "downloading $($asset.name) ..."
    Invoke-WebRequest $asset.browser_download_url -OutFile "$tmp\mpv.7z" -UseBasicParsing
    & "$env:SystemRoot\System32\tar.exe" -xf "$tmp\mpv.7z" -C $tmp
    if ($LASTEXITCODE) { throw 'tar could not extract the .7z' }
    New-Item -ItemType Directory -Force $dest | Out-Null
    Copy-Item "$tmp\libmpv-2.dll", "$tmp\libmpv.dll.a" $dest -Force
    Set-Content "$dest\VERSION.txt" $asset.name
    Write-Host "libmpv ready: $($asset.name)"
} finally { Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue }
