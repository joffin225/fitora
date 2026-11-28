# Start Fitora from source on Windows (PowerShell):   .\scripts\run_local.ps1   ->  http://localhost:8000
# Needs Python 3.11+ (python.org) and, for detailed tags, Ollama for Windows (ollama.com).
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")
if (Test-Path .env) {
  Get-Content .env | Where-Object { $_ -match '^\s*[^#].*=' } | ForEach-Object {
    $k, $v = $_ -split '=', 2; if (-not [Environment]::GetEnvironmentVariable($k.Trim())) { [Environment]::SetEnvironmentVariable($k.Trim(), $v.Trim()) }
  }
}
$provider = if ($env:FITORA_LLM_PROVIDER) { $env:FITORA_LLM_PROVIDER } else { "ollama" }
$model = if ($env:FITORA_LLM_MODEL) { $env:FITORA_LLM_MODEL } else { "qwen3-vl:8b-instruct" }
$tagging = if ($env:FITORA_TAGGING) { $env:FITORA_TAGGING } else { "vlm" }

if (-not (Test-Path .venv\Scripts\python.exe)) {
  Write-Host "First run: creating the Python environment (downloads ~1 GB of AI libraries)..."
  py -3 -m venv .venv
  .venv\Scripts\python -m pip install -q --upgrade pip
  .venv\Scripts\python -m pip install -q -r requirements.txt
}
if ($provider -eq "ollama" -and $tagging -ne "zero-shot") {
  if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "Ollama is not installed. Get it from https://ollama.com, or run without it:"
    Write-Host '  $env:FITORA_TAGGING="zero-shot"; .\scripts\run_local.ps1'
    exit 1
  }
  try { Invoke-RestMethod http://localhost:11434/api/tags | Out-Null } catch { Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden; Start-Sleep 5 }
  if (-not ((ollama list) -match [regex]::Escape($model))) { Write-Host "Downloading $model (one time, ~6 GB)..."; ollama pull $model }
}
$port = if ($env:FITORA_PORT) { $env:FITORA_PORT } else { "8000" }
Write-Host "Fitora is starting on http://localhost:$port  (Ctrl+C to stop)"
.venv\Scripts\uvicorn backend.main:app --host 127.0.0.1 --port $port
