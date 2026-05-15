param(
    [string]$Name = "专利名称检索生成agent"
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$priorityData = Join-Path $Root "data/priority"
$preexamCache = Join-Path $Root "data/cache/preexam_cache.json"
$distPath = Join-Path $Root "dist"
$workPath = Join-Path $Root "build/pyinstaller"
$specPath = Join-Path $Root "build"

$pyinstallerArgs = @(
    "-3",
    "-m",
    "PyInstaller",
    "--noconfirm",
    "--clean",
    "--onefile",
    "--windowed",
    "--name",
    $Name,
    "--paths",
    (Join-Path $Root "src"),
    "--distpath",
    $distPath,
    "--workpath",
    $workPath,
    "--specpath",
    $specPath,
    "--add-data",
    "$priorityData;data/priority"
)

if (Test-Path $preexamCache) {
    $pyinstallerArgs += @("--add-data", "$preexamCache;data/cache")
}

$pyinstallerArgs += "src/patent_namer/__main__.py"

& py @pyinstallerArgs

$exePath = Join-Path $Root "dist/$Name.exe"
if (-not (Test-Path $exePath)) {
    throw "Build finished but exe was not found: $exePath"
}

Write-Host "Built $exePath"
