$ErrorActionPreference = "Continue"
$claude = "$env:USERPROFILE\.local\bin\claude.exe"
$agy = "$env:LOCALAPPDATA\agy\bin\agy.exe"
function Locate($name, $path) {
  if (Test-Path $path) { return $path }
  # 桌面版也叫 claude.exe，要排除
  $c = Get-Command $name -CommandType Application -ErrorAction SilentlyContinue | Where-Object { $_.Source -notmatch 'WindowsApps|AnthropicClaude' } | Select-Object -First 1
  if ($c) { return $c.Source }
  return $null
}
Write-Host "这里装的是后台命令行版。只用桌面版的话，不用装，直接关掉这个窗口。"
Write-Host ""
Write-Host "【1/4】安装 Claude Code 命令行版（官方）"
$skipC = $false; $skipG = $false
if (-not (Locate "claude" $claude)) { $skipC = (Read-Host "按回车安装；Claude 用桌面版的话，输入 n 跳过") -eq "n" }
if ($skipC) { Write-Host "跳过" } elseif (-not (Locate "claude" $claude)) { powershell -NoProfile -ExecutionPolicy Bypass -Command '[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm https://claude.ai/install.ps1 | iex' } else { Write-Host "已经装过了" }
Write-Host "【2/4】安装反重力命令行版 agy（官方）"
if (-not (Locate "agy" $agy)) { $skipG = (Read-Host "按回车安装；反重力用桌面版的话，输入 n 跳过") -eq "n" }
if ($skipG) { Write-Host "跳过" } elseif (-not (Locate "agy" $agy)) { powershell -NoProfile -ExecutionPolicy Bypass -Command '[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12; irm https://antigravity.google/cli/install.ps1 | iex' } else { Write-Host "已经装过了" }
$c = Locate "claude" $claude
$g = Locate "agy" $agy
Set-Location $env:USERPROFILE
if ($c) {
  Write-Host "【3/4】Claude 命令行版：登录过就直接按回车跳过。没登录过，输入 1 再按回车"
  if ((Read-Host "你的选择") -eq "1") { Write-Host "在浏览器登录好以后，输入 /exit 回车"; & $c }
} elseif (-not $skipC) { Write-Host "Claude 没有装上。可能是网络连不上官网；也可以在群聊软件的设置里改用桌面版。请把这个窗口截图" -ForegroundColor Red }
if ($g) {
  Write-Host "【4/4】反重力命令行版：登录过就直接按回车跳过。没登录过，输入 1 再按回车"
  if ((Read-Host "你的选择") -eq "1") { Write-Host "在浏览器登录好以后，输入 /exit 回车"; & $g }
} elseif (-not $skipG) { Write-Host "agy 没有装上。可能是网络连不上官网；也可以在群聊软件的设置里改用桌面版。请把这个窗口截图" -ForegroundColor Red }
if (($c -or $skipC) -and ($g -or $skipG)) { Write-Host "完成。现在可以双击 2_AI群聊.exe" -ForegroundColor Green }
