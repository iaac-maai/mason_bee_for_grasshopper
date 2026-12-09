$ErrorActionPreference = 'Stop'
$hopsDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$localDeps = Join-Path $hopsDir '.dependencies'
if (Test-Path -LiteralPath $localDeps) {
    $env:PYTHONPATH = "$localDeps;$env:PYTHONPATH"
}
python (Join-Path $hopsDir 'mason_bee_hops.py')
