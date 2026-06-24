# =============================================================
# CFA Quiz Hub - Deployment Packaging Script
# Creates a deployable zip excluding node_modules, Python scripts,
# source PDFs, debug files, etc.
# =============================================================

$ErrorActionPreference = "Stop"
$PROJECT_ROOT = $PSScriptRoot
$STAGING = Join-Path $PROJECT_ROOT "_deploy_staging"
$ZIP_NAME = "cfa-quiz-hub-deploy.zip"
$ZIP_PATH = Join-Path $PROJECT_ROOT $ZIP_NAME

# --- Clean previous artifacts ---
if (Test-Path $STAGING) { Remove-Item $STAGING -Recurse -Force }
if (Test-Path $ZIP_PATH) { Remove-Item $ZIP_PATH -Force }

Write-Host "`n=== CFA Quiz Hub - Deployment Packaging ===`n" -ForegroundColor Cyan

# --- Create staging directory ---
New-Item -ItemType Directory -Path $STAGING -Force | Out-Null

# --- Files/dirs to include ---
$includeItems = @(
    "server.js",
    "package.json",
    "package-lock.json",
    "config.json",
    "ecosystem.config.js",
    "quiz_app",
    "rag",
    "rag_db",
    "users"
)

# --- Copy items ---
foreach ($item in $includeItems) {
    $src = Join-Path $PROJECT_ROOT $item
    if (Test-Path $src) {
        $dst = Join-Path $STAGING $item
        if ((Get-Item $src) -is [System.IO.DirectoryInfo]) {
            Copy-Item $src $dst -Recurse
        } else {
            Copy-Item $src $dst
        }
        Write-Host "  [OK] $item" -ForegroundColor Green
    } else {
        Write-Host "  [SKIP] $item (not found)" -ForegroundColor Yellow
    }
}

# --- Create empty users dir if missing ---
$usersDir = Join-Path $STAGING "users"
if (-not (Test-Path $usersDir)) {
    New-Item -ItemType Directory -Path $usersDir -Force | Out-Null
    Write-Host "  [OK] users/ (created empty)" -ForegroundColor Green
}

# --- Exclude __pycache__ from rag if any ---
Get-ChildItem -Path $STAGING -Recurse -Directory -Filter "__pycache__" | Remove-Item -Recurse -Force

# --- Create zip ---
Write-Host "`nCreating zip archive..." -ForegroundColor Cyan
Compress-Archive -Path "$STAGING\*" -DestinationPath $ZIP_PATH -CompressionLevel Optimal

# --- Report size ---
$zipSize = (Get-Item $ZIP_PATH).Length / 1MB
Write-Host "`n=== Done! ===" -ForegroundColor Green
Write-Host "  Archive: $ZIP_NAME" -ForegroundColor White
Write-Host "  Size: $([math]::Round($zipSize, 2)) MB" -ForegroundColor White
Write-Host "  Path: $ZIP_PATH`n" -ForegroundColor White

# --- Clean staging ---
Remove-Item $STAGING -Recurse -Force
Write-Host "Staging directory cleaned up.`n" -ForegroundColor DarkGray
