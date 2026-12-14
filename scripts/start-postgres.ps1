$pg = "C:\Program Files\PostgreSQL\18\bin\pg_ctl.exe"
$data = Join-Path $PSScriptRoot "..\.pgdata"
if (-not (Test-Path $data)) {
  Write-Error "No local data directory at $data. Use docker compose up -d instead."
  exit 1
}
& $pg -D $data status
if ($LASTEXITCODE -ne 0) {
  & $pg -D $data -l (Join-Path $data "server.log") start
}
