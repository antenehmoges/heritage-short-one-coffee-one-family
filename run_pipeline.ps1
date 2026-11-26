param(
    [switch]$Live,
    [switch]$RadioCut,
    [switch]$Force
)

$python = if (Test-Path ".venv\Scripts\python.exe") { ".venv\Scripts\python.exe" } else { "python" }
$argsList = @("-m", "pipeline.run")
if (-not $Live) { $argsList += "--offline-fallback" }
if ($RadioCut) { $argsList += "--radio-cut" }
if ($Force) { $argsList += "--force" }

& $python @argsList
exit $LASTEXITCODE
