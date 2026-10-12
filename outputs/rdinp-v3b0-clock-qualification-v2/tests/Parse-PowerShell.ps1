Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$errors = 0
Get-ChildItem -LiteralPath (Join-Path $root 'windows') -Filter '*.ps1' | Sort-Object Name | ForEach-Object {
    $tokens = $null
    $parseErrors = $null
    [void][Management.Automation.Language.Parser]::ParseFile($_.FullName, [ref]$tokens, [ref]$parseErrors)
    if ($parseErrors.Count -ne 0) {
        $errors += $parseErrors.Count
        $parseErrors | ForEach-Object { Write-Error $_.Message }
    }
    else { Write-Output "syntax-pass=$($_.Name)" }
}
if ($errors -ne 0) { exit 1 }
