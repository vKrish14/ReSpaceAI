$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Cache = 'F:\AI_Cache'
New-Item -ItemType Directory -Force -Path "$Cache\hf\hub", "$Cache\torch", "$Cache\pip", "$Cache\tmp" | Out-Null
New-Item -ItemType Directory -Force -Path "$Root\storage\streamlit" | Out-Null
$env:HF_HOME = "$Cache\hf"
$env:HF_HUB_CACHE = "$Cache\hf\hub"
$env:HUGGINGFACE_HUB_CACHE = "$Cache\hf\hub"
$env:TORCH_HOME = "$Cache\torch"
$env:PIP_CACHE_DIR = "$Cache\pip"
$env:OLLAMA_MODELS = "$Root\ai_models\ollama"
$env:U2NET_HOME = "$Root\ai_models\background_removal"
$env:TEMP = "$Cache\tmp"
$env:TMP = "$Cache\tmp"
$free = (Get-PSDrive -Name F).Free / 1GB
Write-Host ("F: free space: {0:N1} GB" -f $free)
if ($free -lt 2) { throw 'At least 2 GB free on F: is recommended for the local environment.' }
if (-not (Test-Path "$Root\environment\Scripts\python.exe")) {
    python -m venv --system-site-packages "$Root\environment"
}
& "$Root\environment\Scripts\python.exe" -m pip install --cache-dir "$Cache\pip" -r "$Root\requirements.txt"
Write-Host 'Core environment is ready. This setup script does not install optional model packages or weights.'
Write-Host 'Activate with: .\environment\Scripts\Activate.ps1'
