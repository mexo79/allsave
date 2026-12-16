# Run on the AllSave server/PC only. Download once; no paid API key.
param([ValidateSet("quality", "fast", "both")][string]$Profile = "quality")
$ErrorActionPreference = "Stop"
$ollama = Get-Command ollama -ErrorAction SilentlyContinue
if (-not $ollama) {
    Write-Host "Install Ollama from https://ollama.com/download/windows, then reopen this terminal."
    exit 1
}
try {
    $null = Invoke-RestMethod -Uri "http://127.0.0.1:11434/api/tags" -TimeoutSec 5
} catch {
    Write-Host "Start the Ollama app from the Windows Start menu and run this script again."
    exit 1
}
$models = @()
if ($Profile -in @("quality", "both")) { $models += "hf.co/tencent/Hy-MT3-7B-GGUF:Q4_K_M" }
if ($Profile -in @("fast", "both")) { $models += "hf.co/tencent/Hy-MT3-1.8B-GGUF:Q4_K_M" }
foreach ($model in $models) {
    & $ollama.Source pull $model
    if ($LASTEXITCODE -ne 0) { throw "Model download failed: $model" }
}
Write-Host "Models downloaded. Run start-creator.bat, open creator mode and select Hy-MT3."
