# Installs /job-hunt as a global Claude Code skill that points at this folder.
# Usage (from the repo root):  powershell -ExecutionPolicy Bypass -File scripts\install.ps1
$ErrorActionPreference = "Stop"
$root = (Resolve-Path "$PSScriptRoot\..").Path
$dest = Join-Path $HOME ".claude\skills\job-hunt"
New-Item -ItemType Directory -Force -Path $dest | Out-Null
Copy-Item -Recurse -Force "$root\.claude\skills\job-hunt\*" $dest
$skill = Join-Path $dest "SKILL.md"
$text = Get-Content $skill -Raw
$note = "`n> **Installed globally.** Project root: ``$root`` - cd there before running any ``python -m jobhunt`` command.`n"
if ($text -notmatch "Installed globally") {
  $text = $text -replace "(?s)(---.*?---\r?\n)", "`$1$note"
  Set-Content -Path $skill -Value $text -Encoding utf8
}
New-Item -ItemType Directory -Force -Path "$root\me", "$root\data", "$root\output" | Out-Null
if (-not (Test-Path "$root\me\profile.json")) { Copy-Item "$root\profile.example.json" "$root\me\profile.json" }
Write-Host "Installed /job-hunt -> $dest (project root: $root)"
Write-Host "Next: open Claude Code anywhere and run  /job-hunt setup"
