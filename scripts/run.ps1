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
$env:STREAMLIT_CONFIG_DIR = "$Root\storage\streamlit"
$env:STREAMLIT_BROWSER_GATHER_USAGE_STATS = 'false'
$Python = "$Root\environment\Scripts\python.exe"
if (Test-Path $Python) {
    & $Python -m streamlit run "$Root\application\app.py"
} else {
    streamlit run "$Root\application\app.py"
}
