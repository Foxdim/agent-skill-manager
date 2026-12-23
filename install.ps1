param(
    [string[]]$Agent,
    [string]$Repo,
    [string]$Branch,
    [string]$Tag,
    [string]$Dest,
    [string[]]$Skill,
    [switch]$Init,
    [switch]$Yes
)

& {
    $ErrorActionPreference = 'Stop'
    $python = Get-Command py, python3, python -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if (-not $python) { throw 'Brain Army requires Python 3.10+.' }
    $options = @()
    foreach ($a in $Agent) { $options += @('--agent', $a) }
    if ($Repo) { $options += @('--repo', $Repo) }
    if ($Branch) { $options += @('--branch', $Branch) }
    if ($Tag) { $options += @('--tag', $Tag) }
    if ($Dest) { $options += @('--dest', $Dest) }
    foreach ($s in $Skill) { $options += @('--skill', $s) }
    if ($Init) { $options += '--init' }
    if ($Yes) { $options += '--yes' }
    if ($PSCommandPath -and (Test-Path -LiteralPath (Join-Path $PSScriptRoot 'install.py'))) {
        & $python.Source -I (Join-Path $PSScriptRoot 'install.py') @options
    } else {
        Invoke-RestMethod 'https://raw.githubusercontent.com/Foxdim/brain-army/main/install.py' | & $python.Source -I - @options
    }
    if ($LASTEXITCODE -ne 0) { throw 'Brain Army setup failed.' }
}
