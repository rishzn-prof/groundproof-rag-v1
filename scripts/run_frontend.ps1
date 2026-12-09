$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath (Join-Path $Root "frontend")
$env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8000"
npm run dev -- --hostname 127.0.0.1
