[CmdletBinding()]
param([string]$Packages = "", [switch]$SourceOnly, [string]$ReleaseTag)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-StrictMode -Version Latest
$repo = Split-Path $PSScriptRoot -Parent
Push-Location -LiteralPath $repo
try {
    if ($SourceOnly -and $ReleaseTag) { throw 'Tag validation requires full package verification.' }
    $project = 'src/KeelMatrix.SavToZsav/KeelMatrix.SavToZsav.csproj'
    $version = (dotnet msbuild $project -nologo -getProperty:PackageVersion).Trim()
    python -m unittest discover -s build -p 'test_*.py'
    if ($ReleaseTag) { python build/release_version.py $version $ReleaseTag CHANGELOG.md }
    # git check-ignore exits nonzero for each uncovered generated path.
    foreach ($path in '.vs/workspace', '.idea/workspace.xml', 'src/Test.csproj.user', 'TestResults/result.trx', 'test.suo', 'test.userprefs', 'build.log',
        'sample.nupkg', 'sample.snupkg', 'custom/feed/sample.nupkg', 'custom/feed/sample.snupkg',
        'results/sample.coverage', 'results/coverage.cobertura.xml', 'coverage/index.html') {
        git check-ignore --quiet --no-index -- $path
    }
    dotnet restore KeelMatrix.SavToZsav.sln --locked-mode
    dotnet build KeelMatrix.SavToZsav.sln -c Release --no-restore
    dotnet format whitespace KeelMatrix.SavToZsav.sln --no-restore --verify-no-changes
    dotnet test tests/KeelMatrix.SavToZsav.Tests -c Release --no-build
    $solutionProjects = @(dotnet sln KeelMatrix.SavToZsav.sln list | Where-Object { $_ -like '*.csproj' })
    $audit = dotnet list KeelMatrix.SavToZsav.sln package --vulnerable --include-transitive --no-restore --format json --output-version 1
    $audit | python build/check_audit.py @solutionProjects
    if ($SourceOnly) { return }
    if (!$Packages) { $Packages = Join-Path $repo ('artifacts/packages-' + [guid]::NewGuid().ToString('N')) }
    $null = New-Item -ItemType Directory -Path $Packages -Force
    if (Get-ChildItem -LiteralPath $Packages -Force) { throw 'Provide an empty package output directory.' }
    dotnet pack $project -c Release --no-build --output $Packages
    $inspectionOptions = @()
    if ($ReleaseTag) { $inspectionOptions += '--release' }
    python build/inspect_package.py $Packages $version (git rev-parse HEAD) @inspectionOptions
    Write-Host "Verified packages in $Packages"
}
finally { Pop-Location }
