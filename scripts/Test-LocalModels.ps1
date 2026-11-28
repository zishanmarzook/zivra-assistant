param([string]$Chat, [string]$Embedding, [string[]]$Stage,
      [string]$PythonExecutable,
      [string]$Report = (Join-Path $env:TEMP 'zivra-live-report.json'))
$ErrorActionPreference = 'Stop'
$python = if ($PythonExecutable) { $PythonExecutable } else { Join-Path $PSScriptRoot '..\.venv\Scripts\python.exe' }
if (-not (Test-Path $python)) { throw 'Run scripts\Setup-Dev.ps1 in the source checkout first.' }
if (Get-Command ollama -ErrorAction SilentlyContinue) { ollama list }
if (-not $Chat) { $Chat = Read-Host 'Exact installed local chat model tag' }
if (-not $Embedding) { $Embedding = Read-Host 'Exact installed embedding model tag' }
$arguments = @('-m', 'zivra.ai.acceptance', '--chat', $Chat, '--embedding', $Embedding)
foreach ($item in $Stage) { $arguments += @('--stage', $item) }
& $python @arguments | Out-File -Encoding utf8 -FilePath $Report
$code = $LASTEXITCODE
Write-Host "Acceptance report: $Report"
exit $code
