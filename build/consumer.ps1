[CmdletBinding()]
param([Parameter(Mandatory)][string]$Packages, [string]$Python = 'python',
      [ValidateSet(10, 11)][int[]]$RuntimeMajor = @(10, 11))
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
$feed = (Resolve-Path -LiteralPath $Packages).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ('savtozsav-' + [guid]::NewGuid().ToString('N'))
$null = New-Item -ItemType Directory -Path $work
$oldPackages = $env:NUGET_PACKAGES
try {
    $sources = Get-ChildItem -LiteralPath (Join-Path $root 'smoke') -File |
        Where-Object { $_.Extension -in '.cs', '.csproj' }
    foreach ($file in $sources) { Copy-Item -LiteralPath $file.FullName -Destination $work }
    Copy-Item -LiteralPath "$root/global.json" -Destination $work
    $escaped = [Security.SecurityElement]::Escape($feed)
    Set-Content -LiteralPath "$work/NuGet.config" -Value "<configuration><packageSources><clear/><add key='local' value='$escaped'/></packageSources><fallbackPackageFolders><clear/></fallbackPackageFolders></configuration>"
    $env:NUGET_PACKAGES = Join-Path $work 'packages'
    Push-Location -LiteralPath $work
    try {
        dotnet restore Consumer.csproj --configfile NuGet.config
        dotnet build Consumer.csproj -c Release --no-restore
        $assets = Get-Content -Raw obj/project.assets.json | ConvertFrom-Json -AsHashtable
        if (($assets.libraries.Keys -join ',') -cne 'KeelMatrix.SavToZsav/0.1.0') { throw 'Unexpected installed dependencies.' }
        $pkg = Get-Item -LiteralPath "$feed/KeelMatrix.SavToZsav.0.1.0.nupkg"
        $installed = Get-Item -LiteralPath "$env:NUGET_PACKAGES/keelmatrix.savtozsav/0.1.0/keelmatrix.savtozsav.0.1.0.nupkg"
        if ((Get-FileHash -LiteralPath $installed.FullName).Hash -ne (Get-FileHash -LiteralPath $pkg.FullName).Hash) { throw 'Installed package differs from the verified artifact.' }
    }
    finally { Pop-Location }
    $env:NUGET_PACKAGES = $oldPackages
    & "$PSScriptRoot/interop.ps1" -Consumer "$work/bin/Release/net10.0/Consumer.dll" -Python $Python -RuntimeMajor $RuntimeMajor
}
finally {
    $env:NUGET_PACKAGES = $oldPackages
    if ((Split-Path $work -Parent) -eq [IO.Path]::GetTempPath().TrimEnd([IO.Path]::DirectorySeparatorChar) -and
        (Split-Path $work -Leaf) -match '^savtozsav-[a-f0-9]{32}$') {
        Remove-Item -LiteralPath $work -Force -Recurse
    }
}
