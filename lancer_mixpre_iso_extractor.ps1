$ErrorActionPreference = "Stop"

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$guiScript = Join-Path $scriptDir "mixpre_iso_extractor_gui.py"

$candidates = @(
  "python.exe",
  "py.exe"
)

$python = $null
foreach ($candidate in $candidates) {
  $command = Get-Command $candidate -ErrorAction SilentlyContinue
  if ($command) {
    $python = $command.Source
    break
  }
  if (Test-Path -LiteralPath $candidate) {
    $python = $candidate
    break
  }
}

if (-not $python) {
  Write-Host "Python est introuvable. Installe Python 3, puis relance cet outil."
  Read-Host "Appuie sur Entree pour fermer"
  exit 1
}

& $python $guiScript
