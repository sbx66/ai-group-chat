$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$claude = "$env:USERPROFILE\.local\bin\claude.exe"
$agy = "$env:LOCALAPPDATA\agy\bin\agy.exe"
function Locate($name, $path) {
  if (Test-Path $path) { return $path }
  # 桌面版也叫 claude.exe，要排除
  $c = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch 'WindowsApps|AnthropicClaude' } | Select-Object -First 1
  if ($c) { return $c.Source }
  return $null
}
Write-Host "【1/4】安装 Claude Code（官方）"
if (-not (Locate "claude" $claude)) { powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://claude.ai/install.ps1 | iex" } else { Write-Host "已经装过了" }
Write-Host "【2/4】安装反重力命令行版 agy（官方）"
if (-not (Locate "agy" $agy)) { powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://antigravity.google/cli/install.ps1 | iex" } else { Write-Host "已经装过了" }
$c = Locate "claude" $claude
$g = Locate "agy" $agy
Set-Location $env:USERPROFILE
if ($c) {
  Write-Host "【3/4】Claude 命令行版：登录过就直接按回车跳过。没登录过，输入 1 再按回车"
  if ((Read-Host "你的选择") -eq "1") { Write-Host "在浏览器登录好以后，输入 /exit 回车"; & $c }
} else { Write-Host "Claude 没有装上，请把这个窗口截图" -ForegroundColor Red }
if ($g) {
  Write-Host "【4/4】反重力命令行版：登录过就直接按回车跳过。没登录过，输入 1 再按回车"
  if ((Read-Host "你的选择") -eq "1") { Write-Host "在浏览器登录好以后，输入 /exit 回车"; & $g }
} else { Write-Host "agy 没有装上，请把这个窗口截图" -ForegroundColor Red }
if ($c -and $g) { Write-Host "完成。现在可以双击 2_AI群聊.exe" -ForegroundColor Green }
