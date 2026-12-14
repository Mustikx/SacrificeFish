# SacrificeFish Windows x64 Build Script (MSYS2 MinGW-w64)
# Usage: .\scripts\build_windows.ps1 [-Arch x86-64-avx2] [-Jobs 8]

param(
    [string]$Arch = "x86-64-avx2",
    [int]$Jobs = [Environment]::ProcessorCount
)

$ErrorActionPreference = "Stop"

$msysMingw = "C:\msys64\mingw64\bin"
$msysUsr = "C:\msys64\usr\bin"
if ((Test-Path $msysMingw) -and (Test-Path $msysUsr)) {
    $env:PATH = "$msysMingw;$msysUsr;$env:PATH"
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$srcDir = Join-Path $repoRoot "src"
Push-Location $srcDir
try {
    Write-Host "Building SacrificeFish (ARCH=$Arch, JOBS=$Jobs)..."
    make -j$Jobs build ARCH=$Arch COMP=mingw
    if ($LASTEXITCODE -ne 0) {
        throw "Build failed with exit code $LASTEXITCODE"
    }
    $exePath = Join-Path $srcDir "sacrificefish.exe"
    if (Test-Path $exePath) {
        Copy-Item $exePath (Join-Path $repoRoot "sacrificefish.exe") -Force
        Write-Host "Built: $exePath"
        Write-Host "Copied to: $(Join-Path $repoRoot 'sacrificefish.exe')"
    }
}
finally {
    Pop-Location
}
