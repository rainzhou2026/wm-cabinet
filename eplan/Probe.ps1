# Windows PowerShell 5.1+. Read-only local inventory. Does not start EPLAN or inspect license files.
# .\Probe.ps1 -Role Developer [-DataRoot D:\EPLAN\Data] [-PlatformBin ...] [-VariantBin ...]
param(
    [Parameter(Mandatory=$true)][ValidateSet('Developer','Runtime')] [string]$Role,
    [string]$PlatformBin,
    [string]$VariantBin,
    [string]$DataRoot
)
$ErrorActionPreference = 'Stop'
$roots = @(
    (Join-Path $env:ProgramFiles 'EPLAN'),
    'D:\EPLAN',
    'D:\Program Files\EPLAN'
) | Where-Object { Test-Path -LiteralPath $_ -PathType Container } | Select-Object -Unique

if ($PlatformBin) { $bins = @($PlatformBin) }
else {
    $bins = @(foreach ($r in $roots) {
        Get-ChildItem -LiteralPath "$r\Platform" -Directory -ErrorAction SilentlyContinue |
            ForEach-Object { Join-Path $_.FullName 'Bin' } | Where-Object { Test-Path -LiteralPath $_ -PathType Container }
    })
}
if ($VariantBin) { $exes = @(Join-Path $VariantBin 'W3u.exe') }
else {
    $exes = @(foreach ($r in $roots) {
        Get-ChildItem -Path "$r\*\*\Bin\W3u.exe" -File -ErrorAction SilentlyContinue | ForEach-Object FullName
    })
}
$platforms = foreach ($bin in $bins) {
    $api = foreach ($name in 'Starter','AF','Base','System','DataModel','HEServices') {
        $found = @("Eplan.EplApi.${name}u.dll", "Eplan.EplApi.${name}.dll") |
            ForEach-Object { Join-Path $bin $_ } | Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } | Select-Object -First 1
        [pscustomobject]@{name=$name; file=$found; version=if ($found) { (Get-Item -LiteralPath $found).VersionInfo.ProductVersion } }
    }
    [pscustomobject]@{platformBin=$bin; assemblies=@($api)}
}
$variants = foreach ($exe in $exes) {
    [pscustomobject]@{exe=$exe; version=if (Test-Path -LiteralPath $exe -PathType Leaf) { (Get-Item -LiteralPath $exe).VersionInfo.ProductVersion } }
}
$inventory = @{}
if ($DataRoot) {
    if (!(Test-Path -LiteralPath $DataRoot -PathType Container)) { throw "DataRoot unavailable: $DataRoot" }
    Get-ChildItem -LiteralPath $DataRoot -Recurse -File | Where-Object {
        $_.Extension -match '^\.(zw9|ema|ems|emp|f[0-9a-z]{2})$'
    } | Group-Object Extension | ForEach-Object {
        $inventory[$_.Name] = @{count=$_.Count; examples=@($_.Group | Select-Object -First 5 -ExpandProperty FullName)}
    }
}
[ordered]@{
    role=$Role
    checkedUtc=[DateTime]::UtcNow.ToString('o')
    windows=[Environment]::OSVersion.VersionString
    x64=[Environment]::Is64BitOperatingSystem
    frameworkRelease=(Get-ItemProperty -LiteralPath 'HKLM:\SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full' -ErrorAction SilentlyContinue).Release
    variants=@($variants)
    platforms=@($platforms)
    dataRoot=$DataRoot
    files=$inventory
    verifyInEplan=@(
        'Select matching Platform and product variant (e.g. Electric P8 2.9 SP1 / 2.9.4 x64). Check license options in About EPLAN.',
        'Developer: API development and page limits. Runtime: API runtime option and EADN-signed build.',
        'Check Pro Panel entitlement, placement, installation space, connection points and routing service.',
        'Check project report templates, part assignments and macro variants. File counts do not prove licensing.'
    )
} | ConvertTo-Json -Depth 6
