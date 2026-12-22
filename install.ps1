<#
Agent Skill Manager - bootstrap installer (Windows).

Usage:
  # Local install (Kilo, global)
  powershell -ExecutionPolicy Bypass -File install.ps1

  # Release-pinned one-liner (recommended)
  ./install.ps1 -Tag <reviewed-tag>

  # Install + initialize current project
  powershell -ExecutionPolicy Bypass -File install.ps1 -Init -Skill astra-html-design -Yes
#>
param(
    [ValidateSet("kilo", "codex", "openclaw", "claude", "hermes")]
    [string]$Agent = "kilo",
    [string]$Repo = "https://github.com/Foxdim/agent-skill-manager.git",
    [string]$Branch = "main",
    [string]$Tag = "",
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
$python = Get-Command python3 -ErrorAction SilentlyContinue
if (-not $python) { $python = Get-Command python -ErrorAction SilentlyContinue }
if (-not $python) { $python = Get-Command py -ErrorAction SilentlyContinue }
if (-not $python) {
    Write-Error "Python 3 is required but was not found in PATH"
    exit 1
}

& $python.Source -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)'
if ($LASTEXITCODE -ne 0) { throw 'Python 3.10+ required' }

if (-not $Dest) {
    $skillsRoot = switch ($Agent) {
        "claude"   { Join-Path $HOME ".claude/skills" }
        "codex"    { Join-Path $HOME ".codex/skills" }
        "openclaw" { Join-Path $HOME ".openclaw/skills" }
        "hermes"   { Join-Path $HOME ".hermes/skills" }
        default    { Join-Path $HOME ".agents/skills" }
    }
    $Dest = Join-Path $skillsRoot "agent-skill-manager"
}

$script = Join-Path $Dest "scripts/skill_manager.py"
$ref = if ($Tag) { $Tag } else { $Branch }

if (Test-Path (Join-Path $Dest ".git")) {
    $origin = git -C $Dest config --get remote.origin.url
    if ($LASTEXITCODE -ne 0 -or $origin -ne $Repo) { throw "Unexpected origin in $Dest" }
    $changes = git -C $Dest status --porcelain
    if ($LASTEXITCODE -ne 0 -or $changes) { throw "Preserve local changes in $Dest first" }
    Write-Host "updating existing install at $Dest ($ref)"
    if ($Tag) {
        git -C $Dest fetch --tags origin
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        git -C $Dest checkout --detach "refs/tags/$Tag"
    } else {
        git -C $Dest fetch origin "refs/heads/${Branch}:refs/remotes/origin/$Branch"
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        git -C $Dest checkout $Branch
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        git -C $Dest merge --ff-only "origin/$Branch"
    }
} else {
    if (Test-Path $Dest) {
        Write-Error "destination exists but is not a git checkout: $Dest"
        exit 1
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $Dest) | Out-Null
    Write-Host "cloning $Repo ($ref) -> $Dest"
    git clone --depth 1 --branch $ref $Repo $Dest
}

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $python.Source $script check --strict
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if ($Agent -in @('kilo', 'claude')) {
    & $python.Source $script commands --agent $Agent --scope global
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

if ($Init) {
    $initArgs = @($script, "init", "--agent", $Agent)
    if ($Yes) { $initArgs += "--yes" }
    foreach ($s in $Skill) { $initArgs += @("--skill", $s) }
    & $python.Source @initArgs
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    if ($Skill.Count -gt 0) {
        $syncArgs = @($script, "sync", "--no-deps")
        if ($Yes) { $syncArgs += "--yes" }
        & $python.Source @syncArgs
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
    }
}

Write-Host ""
Write-Host "done. manager installed at: $Dest"
Write-Host "next steps:"
Write-Host "  python `"$script`" list"
Write-Host "  /skill-manager-init (Kilo / Claude Code) or python `"$script`" init"
