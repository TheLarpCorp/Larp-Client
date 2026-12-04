#Requires -Version 5.1
# Installs the Gateway on THIS PC for the desktop app, which starts it in the background.
# Re-run after pulling changes: sources and dependencies are refreshed; config.toml is kept.
param(
    [string]$NavidromePassword = '',
    [string]$Dest = "$env:USERPROFILE\Larpify\gateway"   # not AppData: packaged apps may redirect it
)
$ErrorActionPreference = 'Stop'
$Src = Split-Path -Parent $MyInvocation.MyCommand.Path

# Python 3.12 or newer (py launcher first, then PATH)
$py = $null
foreach ($v in '3.13', '3.12') {
    $p = & py "-$v" -c "import sys; print(sys.executable)" 2>$null
    if ($LASTEXITCODE -eq 0 -and $p) { $py = $p.Trim(); break }
}
if (-not $py) {
    $c = Get-Command python -ErrorAction SilentlyContinue
    if ($c -and (& $c.Source -c "import sys; print(sys.version_info >= (3, 12))") -eq 'True') { $py = $c.Source }
}
if (-not $py) { throw 'Python 3.12+ not found. Install it: winget install Python.Python.3.12' }

# Stop a running copy so files can be replaced
Get-CimInstance Win32_Process -Filter "Name like 'python%'" |
    Where-Object { $_.CommandLine -like "*$Dest*app.main*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }

New-Item -ItemType Directory -Force $Dest | Out-Null
Remove-Item "$Dest\app" -Recurse -Force -ErrorAction SilentlyContinue
Copy-Item "$Src\app" "$Dest\app" -Recurse -Force
Copy-Item "$Src\requirements.txt", "$Src\config.example.toml" $Dest -Force
# Secrets and the laptop address: the repo's .env.local (git-ignored) goes next to the installed Gateway.
$EnvLocal = Join-Path (Split-Path $Src -Parent) '.env.local'
if (Test-Path $EnvLocal) { Copy-Item $EnvLocal "$Dest\.env.local" -Force }
else { Write-Warning ".env.local not found at $EnvLocal. Copy .env.example to .env.local and fill it in." }

# Native tools write warnings to stderr; on PS 5.1 that must not abort the script. Judge them by exit code.
$ErrorActionPreference = 'Continue'
if (-not (Test-Path "$Dest\venv\Scripts\python.exe")) {
    & $py -m venv "$Dest\venv" 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE) { throw 'venv creation failed' }
}
& "$Dest\venv\Scripts\python.exe" -m pip install --disable-pip-version-check -q -r "$Dest\requirements.txt" 2>&1 | ForEach-Object { "$_" }
if ($LASTEXITCODE) { throw 'pip install failed' }
$ErrorActionPreference = 'Stop'

$cfg = "$Dest\config.toml"
if (-not (Test-Path $cfg)) {
    if (-not $NavidromePassword) {
        $sec = Read-Host 'Navidrome admin password (see ENDPOINTS.md)' -AsSecureString
        $NavidromePassword = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
    }
    $esc = $NavidromePassword.Replace('\', '\\').Replace('"', '\"')
    $t = (Get-Content "$Src\config.example.toml" -Raw) -replace '(\[navidrome\][^\[]*?password = )""', ('$1"' + $esc + '"')
    [IO.File]::WriteAllText($cfg, $t, (New-Object Text.UTF8Encoding $false))   # tomllib rejects a BOM
}
Write-Host "Gateway installed in $Dest"
Write-Host "The Larpify desktop app starts it automatically. Manual run:"
Write-Host "  `$env:LARPIFY_GATEWAY_CONFIG='$cfg'; & '$Dest\venv\Scripts\python.exe' -m app.main   (from $Dest)"
