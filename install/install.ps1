$ErrorActionPreference = "Continue"
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$claude = "$env:USERPROFILE\.local\bin\claude.exe"
$agy = "$env:LOCALAPPDATA\agy\bin\agy.exe"
function Locate($name, $path) {
  $c = Get-Command $name -ErrorAction SilentlyContinue
  if ($c) { return $c.Source }
  if (Test-Path $path) { return $path }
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
  Write-Host "【3/4】登录 Claude：按提示在浏览器登录。登录好以后，输入 /exit 回车"
  Read-Host "按回车开始"
  & $c
} else { Write-Host "Claude 没有装上，请把这个窗口截图" -ForegroundColor Red }
if ($g) {
  Write-Host "【4/4】登录 Gemini：按提示在浏览器登录。登录好以后，输入 /exit 回车"
  Read-Host "按回车开始"
  & $g
} else { Write-Host "agy 没有装上，请把这个窗口截图" -ForegroundColor Red }
if ($c -and $g) { Write-Host "完成。现在可以双击 2_AI群聊.exe" -ForegroundColor Green }
