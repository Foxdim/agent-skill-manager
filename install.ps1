<#
FOXDIM Skill Manager - first-time bootstrap (Windows).

Installs (or updates) the manager into an agent skills directory, then
optionally initializes the current project and syncs its skills.

Usage examples:
  # plain install for Kilo (global)
  powershell -ExecutionPolicy Bypass -File install.ps1

  # install + set up current project with one skill
  powershell -ExecutionPolicy Bypass -File install.ps1 -Init -Skill astra-html-design -Yes

  # from a URL (after the repo is pushed)
  & ([scriptblock]::Create((irm https://raw.githubusercontent.com/Foxdim/agent-skill-manager/main/install.ps1))) -Init -Skill astra-html-design -Yes
#>
param(
    [ValidateSet("kilo", "openclaw", "claude", "hermes")]
    [string]$Agent = "kilo",
    [string]$Repo = "https://github.com/Foxdim/agent-skill-manager.git",
    [string]$Branch = "main",
    [string]$Dest = "",
    [string[]]$Skill = @(),
    [switch]$Init,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Error "git is required but was not found in PATH"
    exit 1
}
$python = Get-Command python -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
if (-not $python) {
    Write-Error "Python 3 is required but was not found in PATH"
    exit 1
}

if (-not $Dest) {
    $skillsRoot = switch ($Agent) {
        "claude"   { Join-Path $HOME ".claude/skills" }
        "openclaw" { Join-Path $HOME ".openclaw/skills" }
        "hermes"   { Join-Path $HOME ".hermes/skills" }
        default    { Join-Path $HOME ".agents/skills" }
    }
    $Dest = Join-Path $skillsRoot "agent-skill-manager"
    $legacyDest = Join-Path $skillsRoot "foxdim-skill-manager"
    if ((-not (Test-Path $Dest)) -and (Test-Path (Join-Path $legacyDest ".git"))) {
        Write-Host "migrating legacy directory $legacyDest -> $Dest"
        Move-Item -LiteralPath $legacyDest -Destination $Dest
    }
}

$script = Join-Path $Dest "scripts/foxdim_skills.py"

if (Test-Path (Join-Path $Dest ".git")) {
    Write-Host "updating existing install at $Dest"
    git -C $Dest pull --ff-only
} else {
    if (Test-Path $Dest) {
        Write-Error "destination exists but is not a git checkout: $Dest"
        exit 1
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dest) | Out-Null
    Write-Host "cloning $Repo -> $Dest"
    git clone --depth 1 --branch $Branch $Repo $Dest
}

& $python.Source $script check
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($Init) {
    $initArgs = @($script, "init", "--agent", $Agent)
    if ($Yes) { $initArgs += "--yes" }
    foreach ($s in $Skill) { $initArgs += @("--skill", $s) }
    & $python.Source @initArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    if ($Skill.Count -gt 0) {
        $syncArgs = @($script, "sync")
        if ($Yes) { $syncArgs += "--yes" }
        & $python.Source @syncArgs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

Write-Host ""
Write-Host "done. manager installed at: $Dest"
Write-Host "next steps:"
Write-Host "  python `"$script`" list"
Write-Host "  python `"$script`" install <skill>"