Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$files = Get-ChildItem -LiteralPath (Join-Path $root 'windows') -Filter '*.ps1'
foreach ($file in $files) {
    $tokens = $null
    $parseErrors = $null
    [System.Management.Automation.Language.Parser]::ParseFile(
        $file.FullName,
        [ref]$tokens,
        [ref]$parseErrors) | Out-Null
    if ($parseErrors.Count -ne 0) {
        foreach ($parseError in $parseErrors) {
            Write-Error "$($file.Name): $parseError"
        }
        exit 1
    }
    Write-Output "syntax-pass=$($file.Name)"
}
exit 0

