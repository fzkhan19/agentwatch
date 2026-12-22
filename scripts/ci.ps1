# AgentWatch CI — runs the full test suite offline.
# Sets HTTP(S)_PROXY to a dead loopback port so no test can reach the network,
# then runs pytest and exits with pytest's own exit code.

Set-Location (Split-Path -Parent $PSScriptRoot)
$env:HTTP_PROXY = "http://127.0.0.1:9"
$env:HTTPS_PROXY = "http://127.0.0.1:9"

uv run --python .venv/Scripts/python.exe -m pytest -q
exit $LASTEXITCODE
