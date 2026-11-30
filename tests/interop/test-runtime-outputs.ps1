# Exercise omissions by a successful second consumer through the normal interoperability command.
[CmdletBinding()]
param([string]$Consumer = 'tests/interop/SourceConsumer/bin/Release/net10.0/SourceConsumer.dll',
      [string]$Python = 'python')

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$dotnetExe = (Get-Command dotnet -CommandType Application | Select-Object -First 1).Source

function dotnet {
    if ($args.Count -ne 6 -or $args[0] -ne 'exec' -or $args[2] -notlike '11.*' -or $args[4] -ne '--files') {
        & $dotnetExe @args
        return
    }
    if ($omitAll) { return }

    $folder = $args[5]
    $subset = (New-Item -ItemType Directory -Path (Join-Path $folder 'subset')).FullName
    foreach ($source in Get-ChildItem -LiteralPath $folder -File -Filter '*.sav') {
        if ($source.Name -ne 'readstat-999.sav') { Copy-Item -LiteralPath $source.FullName -Destination $subset }
    }
    & $dotnetExe exec --fx-version $args[2] $args[3] --files $subset
    foreach ($output in Get-ChildItem -LiteralPath $subset -File -Filter '*.zsav') {
        Copy-Item -LiteralPath $output.FullName -Destination $folder -Force
    }
}

foreach ($omitAll in $false, $true) {
    $expected = if ($omitAll) { '*.zsav.' } else { 'readstat-999.zsav.' }
    try {
        & "$PSScriptRoot/../../build/interop.ps1" -Consumer $Consumer -Python $Python
    }
    catch {
        if ($_.Exception.Message -notlike ".NET 11.* did not produce $expected") { throw }
        Write-Host "Omission detected: $($_.Exception.Message)"
        continue
    }
    throw "Interop accepted an incomplete second runtime (omit all: $omitAll)."
}
