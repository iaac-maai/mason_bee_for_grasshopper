$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$local = Join-Path $PSScriptRoot '.dependencies'
$existing = Join-Path (Split-Path -Parent $root) 'mason_bee_hops/.dependencies'
if (Test-Path -LiteralPath $local) { $env:PYTHONPATH = "$local;$env:PYTHONPATH" }
elseif (Test-Path -LiteralPath $existing) { $env:PYTHONPATH = "$existing;$env:PYTHONPATH" }
python (Join-Path $PSScriptRoot 'mason_bee_hops.py')
