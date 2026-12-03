$ErrorActionPreference = "Stop"

# 1. Python venv & requirements kurulumu (yoksa otomatik olustur)
if (-not (Test-Path ".\backend\.venv\Scripts\python.exe")) {
  Write-Host "Ilk kurulum: Python sanal ortami ve paketler kuruluyor..." -ForegroundColor Yellow
  python -m venv .\backend\.venv
  .\backend\.venv\Scripts\python.exe -m pip install --upgrade pip
  .\backend\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
}

# 2. Frontend npm paketleri (yoksa otomatik kur)
if (-not (Test-Path ".\node_modules")) {
  Write-Host "Ilk kurulum: Node paketleri (npm install) kuruluyor..." -ForegroundColor Yellow
  npm install
}

Write-Host "1) Python analiz motoru baslatiliyor (http://127.0.0.1:8765)..." -ForegroundColor Cyan
$backendJob = Start-Process -FilePath ".\backend\.venv\Scripts\python.exe" `
  -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8765" `
  -WorkingDirectory ".\backend" `
  -PassThru

try {
  Start-Sleep -Seconds 2
  Start-Process "http://localhost:1420"
  Write-Host "2) Arayuz baslatiliyor (http://localhost:1420)..." -ForegroundColor Cyan
  npm run dev
} finally {
  if ($backendJob -and !$backendJob.HasExited) {
    Stop-Process -Id $backendJob.Id -Force
  }
}
