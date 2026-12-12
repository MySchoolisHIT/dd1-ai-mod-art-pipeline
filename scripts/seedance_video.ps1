# Provider-agnostic Seedance-compatible image-to-video helper (Windows PowerShell).
# Configuration is read from $env:VIDEO_API_BASE (or -BaseUrl) and $env:VIDEO_API_KEY (never stored in repo).
# Usage:
#   powershell -File scripts\seedance_video.ps1 -Image path.png -Prompt "..." -OutDir path\to\out `
#       [-Model seedance-2.5] [-Resolution 480p] [-Ratio adaptive] [-Duration 5] [-LoopFrame] [-DryRun]
param(
    [Parameter(Mandatory = $true)][string]$Image,
    [Parameter(Mandatory = $true)][string]$Prompt,
    [Parameter(Mandatory = $true)][string]$OutDir,
    [string]$Model = "seedance-2.5",
    [string]$Resolution = "480p",
    [string]$Ratio = "adaptive",
    [int]$Duration = 5,
    [string]$BaseUrl = $env:VIDEO_API_BASE,
    [switch]$LoopFrame,      # send image as both first_frame and last_frame for a seamless loop
    [switch]$DryRun
)
$ErrorActionPreference = "Stop"
$base = if ($BaseUrl) { $BaseUrl.Trim().TrimEnd("/") } else { "" }
$key = if ($env:VIDEO_API_KEY) { $env:VIDEO_API_KEY.Trim() } else { "" }
if (-not $DryRun) {
    if (-not $base) { throw "VIDEO_API_BASE env var (or -BaseUrl) is not set." }
    if (-not $key) { throw "VIDEO_API_KEY env var is not set." }
}
New-Item -ItemType Directory -Force $OutDir | Out-Null
$log = Join-Path $OutDir "log.txt"
function Log($m) { $s = "[{0}] {1}" -f (Get-Date -Format "HH:mm:ss"), $m; Write-Host $s; Add-Content -Path $log -Value $s -Encoding UTF8 }

function CurlJson([string[]]$curlArgs) {
    $tmp = [IO.Path]::GetTempFileName()
    $code = & curl.exe -s -m 180 -o $tmp -w "%{http_code}" @curlArgs
    $body = Get-Content $tmp -Raw -Encoding UTF8
    Remove-Item $tmp -Force
    return @{ code = $code; body = $body }
}

if ($DryRun) {
    Log "DryRun mode: skipping upload of $Image"
    $imgUrl = "<uploaded_image_url>"
} else {
    # 1. upload
    Log "Uploading $Image"
    $r = CurlJson @("-X", "POST", "$base/api/v3/files/uploads", "-H", "Authorization: Bearer $key", "-F", "file=@$Image")
    Log "upload HTTP $($r.code): $($r.body)"
    $fileId = ($r.body | ConvertFrom-Json).id
    if (-not $fileId) { throw "upload failed" }

    # 2. query file url
    $r = CurlJson @("$base/api/v3/files/$fileId", "-H", "Authorization: Bearer $key")
    Log "file HTTP $($r.code): $($r.body)"
    $imgUrl = ($r.body | ConvertFrom-Json).url
    if (-not $imgUrl) { throw "no url in file info" }
}

# 3. create task
$content = @(@{ type = "text"; text = $Prompt })
if ($LoopFrame) {
    $content += @{ type = "image_url"; image_url = @{ url = $imgUrl }; role = "first_frame" }
    $content += @{ type = "image_url"; image_url = @{ url = $imgUrl }; role = "last_frame" }
} else {
    $content += @{ type = "image_url"; image_url = @{ url = $imgUrl } }
}
$payloadObj = @{ model = $Model; content = $content; duration = $Duration; resolution = $Resolution; watermark = $false }
if ($Ratio) { $payloadObj["ratio"] = $Ratio }
$payload = $payloadObj | ConvertTo-Json -Depth 8
$payloadFile = Join-Path $OutDir "payload.json"
[IO.File]::WriteAllText($payloadFile, $payload, (New-Object Text.UTF8Encoding $false))
Log "payload: $payload"
if ($DryRun) { Log "DryRun: stop before task creation"; exit 0 }

$r = CurlJson @("-X", "POST", "$base/api/v3/contents/generations/tasks", "-H", "Authorization: Bearer $key", "-H", "Content-Type: application/json", "--data-binary", "@$payloadFile")
Log "create HTTP $($r.code): $($r.body)"
$taskId = ($r.body | ConvertFrom-Json).id
if (-not $taskId) { throw "task creation failed" }
Set-Content -Path (Join-Path $OutDir "task_id.txt") -Value $taskId

# 4. poll
$start = Get-Date
while ($true) {
    Start-Sleep -Seconds 10
    $r = CurlJson @("$base/api/v3/contents/generations/tasks/$taskId", "-H", "Authorization: Bearer $key")
    $t = $r.body | ConvertFrom-Json
    Log "status: $($t.status)"
    if ($t.status -eq "succeeded") { break }
    if ($t.status -in @("failed", "cancelled")) { Log "FAILED: $($r.body)"; throw "task $($t.status)" }
    if (((Get-Date) - $start).TotalMinutes -gt 20) { throw "timeout" }
}
Set-Content -Path (Join-Path $OutDir "result.json") -Value $r.body -Encoding UTF8
$videoUrl = $t.content.video_url
if (-not $videoUrl) { $m = [regex]::Match($r.body, 'https?://[^"]+\.mp4[^"]*'); if ($m.Success) { $videoUrl = $m.Value } }
if (-not $videoUrl) { throw "no video url found in result" }
$mp4 = Join-Path $OutDir "video.mp4"
& curl.exe -s -m 300 -L -o $mp4 $videoUrl
Log "Saved $mp4 ($((Get-Item $mp4).Length) bytes)"
