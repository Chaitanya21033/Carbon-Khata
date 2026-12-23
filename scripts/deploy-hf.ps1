<#
.SYNOPSIS  Publish CarbonKhata to a Hugging Face Space (free Docker Space). See docs/hosting.md.
.PARAMETER Space  The Space as owner/name, e.g. yourname/carbonkhata. Create it first on huggingface.co (SDK: Docker, Blank).
.EXAMPLE   powershell -ExecutionPolicy Bypass -File scripts\deploy-hf.ps1 -Space yourname/carbonkhata
  Asks for a Hugging Face access token with write access (or reads $env:HF_TOKEN). The token is used for this
  push only and is not saved. The Space then builds the container itself (about 5-8 minutes the first time).
#>
param([Parameter(Mandatory = $true)][string]$Space)
. "$PSScriptRoot\_common.ps1"
Set-Location $Root
if ($Space -notmatch '^[A-Za-z0-9][\w.-]*/[\w.-]+$') { Fail 'Give the Space as owner/name, e.g. yourname/carbonkhata' }
if (git status --porcelain) { Write-Host '   Note: you have uncommitted changes. Only committed code is published.' -ForegroundColor DarkYellow }

$token = $env:HF_TOKEN
if (-not $token) {
  $sec = Read-Host 'Hugging Face access token (write)' -AsSecureString
  $token = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($sec))
}
if (-not $token) { Fail 'A token is needed: huggingface.co > Settings > Access Tokens > New token (Write).' }

$work = Join-Path ([IO.Path]::GetTempPath()) ("ck-space-" + (Get-Date -Format 'yyyyMMddHHmmss'))
New-Item -ItemType Directory -Force -Path $work | Out-Null
Say "Exporting the committed code to $work"
$zip = "$work.zip"
git archive --format=zip -o $zip HEAD
if ($LASTEXITCODE -ne 0) { Fail 'git archive failed.' }
Expand-Archive -Path $zip -DestinationPath $work -Force
Remove-Item $zip -Force
# Hugging Face refuses plain binary files in a Space repo, and the app does not need these to run.
Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $work 'docs\*.docx'), (Join-Path $work 'docs\*.pdf')
Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $work 'reference')

# The Space reads its settings from the front matter of README.md.
$emoji = [char]::ConvertFromUtf32(0x1F331)   # seedling; written this way so the script file stays plain ASCII
$front = @"
---
title: CarbonKhata
emoji: $emoji
colorFrom: green
colorTo: yellow
sdk: docker
app_port: 7860
pinned: false
short_description: Carbon ledger and energy optimiser for MSMEs (demo)
---

"@
$readme = Join-Path $work 'README.md'
[IO.File]::WriteAllText($readme, $front + [IO.File]::ReadAllText($readme), (New-Object Text.UTF8Encoding $false))

Push-Location $work
try {
  git init -q -b main
  git add -A
  git -c user.name='CarbonKhata deploy' -c user.email='deploy@carbonkhata.invalid' commit -q -m "Deploy CarbonKhata"
  $owner = $Space.Split('/')[0]
  Say "Pushing to https://huggingface.co/spaces/$Space"
  git push --force -q "https://${owner}:${token}@huggingface.co/spaces/$Space" main
  if ($LASTEXITCODE -ne 0) { Fail 'Push failed. Check the Space name, that it is a Docker Space, and that the token has Write access.' }
} finally { Pop-Location; Remove-Item -Recurse -Force $work -ErrorAction SilentlyContinue }

$sub = $Space.Replace('/', '-').Replace('_', '-').Replace('.', '-').ToLower()
Write-Host "`nDone. The Space is building (watch the Logs tab): https://huggingface.co/spaces/$Space" -ForegroundColor Green
Write-Host "When it says Running, open:  https://$sub.hf.space" -ForegroundColor Green
Write-Host "Demo controls: https://$sub.hf.space/controls/   -   Dummy-API control room: https://$sub.hf.space/_admin" -ForegroundColor Green
