# FamilyTree Studio launcher (ASCII only: Windows PowerShell 5.1 reads .ps1 as ANSI).
#   .\run.ps1                        - GUI, last opened file
#   .\run.ps1 "family.ged"           - GUI with a file
#   .\run.ps1 stats "family.ged"     - CLI
# Interpreter: $env:FTS_PYTHON if set, otherwise `python` from PATH.
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$Args
)

$python = if ($env:FTS_PYTHON) { $env:FTS_PYTHON } else { 'python' }
$resolved = Get-Command $python -ErrorAction SilentlyContinue
if (-not $resolved) {
    Write-Error "[run.ps1] Interpreter not found: $python (activate the environment or set FTS_PYTHON)"
    exit 2
}

& $resolved.Source (Join-Path $PSScriptRoot 'main.py') @Args
exit $LASTEXITCODE

