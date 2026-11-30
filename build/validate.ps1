[CmdletBinding()]
param([string]$Packages = "", [switch]$SourceOnly, [string]$ReleaseTag)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-StrictMode -Version Latest
$repo = Split-Path $PSScriptRoot -Parent
Push-Location $repo
try {
    $project = 'src/KeelMatrix.SavToZsav/KeelMatrix.SavToZsav.csproj'
    $version = (dotnet msbuild $project -nologo -getProperty:PackageVersion).Trim()
    python build/test_release_version.py
    if ($ReleaseTag) { python build/release_version.py $version $ReleaseTag CHANGELOG.md }
    # git check-ignore exits nonzero for each uncovered generated path.
    foreach ($path in '.vs/workspace', '.idea/workspace.xml', 'src/Test.csproj.user', 'TestResults/result.trx', 'test.suo', 'test.userprefs', 'build.log') {
        git check-ignore --quiet --no-index -- $path
    }
    dotnet restore KeelMatrix.SavToZsav.sln --locked-mode
    dotnet build KeelMatrix.SavToZsav.sln -c Release --no-restore
    dotnet format whitespace KeelMatrix.SavToZsav.sln --no-restore --verify-no-changes
    dotnet test tests/KeelMatrix.SavToZsav.Tests -c Release --no-build
    $audit = dotnet list KeelMatrix.SavToZsav.sln package --vulnerable --include-transitive --format json | ConvertFrom-Json -AsHashtable
    foreach ($projectReport in $audit.projects) {
        foreach ($framework in $projectReport['frameworks']) {
            foreach ($group in 'topLevelPackages', 'transitivePackages') {
                if ($framework.Contains($group) -and $framework.$group.Count -gt 0) {
                    throw "Vulnerable dependency in $($projectReport.path)"
                }
            }
        }
    }
    if ($SourceOnly) { return }
    if (!$Packages) { $Packages = Join-Path $repo ('artifacts/packages-' + [guid]::NewGuid().ToString('N')) }
    $null = New-Item -ItemType Directory -Path $Packages -Force
    if (Get-ChildItem -LiteralPath $Packages -Force) { throw 'Provide an empty package output directory.' }
    dotnet pack $project -c Release --no-build --output $Packages
    python build/inspect_package.py $Packages $version (git rev-parse HEAD)
    Write-Host "Verified packages in $Packages"
}
finally { Pop-Location }
