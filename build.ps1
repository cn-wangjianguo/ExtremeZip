param(
    [string]$BuildDir = (Join-Path $PSScriptRoot 'build'),
    [switch]$Test,
    [switch]$Large,
    [switch]$Stress,
    [ValidateRange(1,16)][int]$Workers = 6
)
$ErrorActionPreference = 'Stop'
$locator = Join-Path ([Environment]::GetFolderPath('ProgramFilesX86')) 'Microsoft Visual Studio\Installer\vswhere.exe'
$vs = & $locator -latest -products '*' -version '[17.0,18.0)' -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (!$vs) { throw 'Visual Studio 2022 with Desktop development with C++ (x64) is required.' }
$cmake = Join-Path $vs 'Common7\IDE\CommonExtensions\Microsoft\CMake\CMake\bin\cmake.exe'
if (!(Test-Path -LiteralPath $cmake)) { $cmake = (Get-Command cmake.exe).Source }
$ctest = Join-Path (Split-Path $cmake) 'ctest.exe'
& $cmake -S $PSScriptRoot -B $BuildDir -G 'Visual Studio 17 2022' -A x64 -DBUILD_TESTING=ON
if ($LASTEXITCODE) { throw 'Configure failed.' }
& $cmake --build $BuildDir --config Release --parallel
if ($LASTEXITCODE) { throw 'Build failed.' }
$exe = Join-Path $BuildDir 'Release\ExtremeZip.exe'
Write-Host "Ready: $exe"
if ($Test -or $Large) {
    & $ctest --test-dir $BuildDir -C Release --output-on-failure --no-tests=error
    if ($LASTEXITCODE) { throw 'Tests failed.' }
}
$loadArgs = @()
if ($Stress) {
    $loadArgs = @('--workers', $Workers)
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\locked19.py') $exe
    if ($LASTEXITCODE) { throw 'First script read conflict test failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\stress19.py') $exe --rounds 6 @loadArgs
    if ($LASTEXITCODE) { throw 'High-load Explorer tests failed.' }
}
if ($Large) {
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\batch16.py') $exe
    if ($LASTEXITCODE) { throw 'Parallel file batch and cache tests failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\launch15.py') $exe --large @loadArgs
    if ($LASTEXITCODE) { throw 'Compressed frame above 4 GiB and Explorer launch failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\mixed_large.py') $exe --mixed-only
    if ($LASTEXITCODE) { throw 'Mixed compressed launcher failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\integration.py') $exe --large
    if ($LASTEXITCODE) { throw 'Large file tests failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\large13.py') $exe
    if ($LASTEXITCODE) { throw 'Automatic compression and fallback tests failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\reject14.py') $exe
    if ($LASTEXITCODE) { throw 'Reader integrity test failed.' }
    & python.exe -X utf8 -B (Join-Path $PSScriptRoot 'tests\launch14.py') $exe --large @loadArgs
    if ($LASTEXITCODE) { throw 'Explorer ZIP launch and GUI restore failed.' }
}
