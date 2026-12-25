# Compile CabinetAdapter.exe against EPLAN Electric P8 2.9 SP1 (2.9.4 x64) using built-in .NET 4.x csc.exe
param(
    [string]$EplanBin = 'D:\EPLAN\Platform\2.9.4\Bin'
)
$ErrorActionPreference = 'Stop'
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$binDir = Join-Path $here 'bin'
New-Item -ItemType Directory -Force -Path $binDir | Out-Null

if (!(Test-Path (Join-Path $EplanBin 'Eplan.EplApi.DataModelu.dll'))) {
    throw "未找到 EPLAN Platform Bin 目录: $EplanBin"
}

$csc = 'C:\Windows\Microsoft.NET\Framework64\v4.0.30319\csc.exe'
if (!(Test-Path $csc)) {
    throw "未找到 .NET Framework 4.x 编译器: $csc"
}

$outExe = Join-Path $binDir 'CabinetAdapter.exe'
$src = Join-Path $here 'Adapter.cs'
$starter = Join-Path $EplanBin 'Eplan.EplApi.Starteru.dll'

& $csc /nologo /codepage:65001 /utf8output /platform:x64 /target:exe /optimize+ /out:$outExe `
    /r:System.dll /r:System.Core.dll /r:System.Web.Extensions.dll `
    /r:"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF\WindowsBase.dll" `
    /r:"C:\Windows\Microsoft.NET\Framework64\v4.0.30319\WPF\PresentationCore.dll" `
    /r:"$starter" `
    /r:"$EplanBin\Eplan.EplApi.AFu.dll" `
    /r:"$EplanBin\Eplan.EplApi.Baseu.dll" `
    /r:"$EplanBin\Eplan.EplApi.Systemu.dll" `
    /r:"$EplanBin\Eplan.EplApi.DataModelu.dll" `
    /r:"$EplanBin\Eplan.EplApi.HEServicesu.dll" `
    $src

if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Copy-Item -LiteralPath $starter -Destination (Join-Path $binDir 'Eplan.EplApi.Starteru.dll') -Force
Write-Output "BUILD_OK: $outExe"
