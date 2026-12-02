[CmdletBinding()]
param([Parameter(Mandatory)][string]$Consumer, [string]$Python = 'python',
      [ValidateSet(10, 11)][int[]]$RuntimeMajor = @(10, 11))
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
$consumerPath = (Resolve-Path -LiteralPath $Consumer).Path
Push-Location -LiteralPath $root
try {
    $work = Join-Path $root ('artifacts/fixtures-' + [guid]::NewGuid().ToString('N'))
    $inputs = Join-Path $work 'inputs'
    $null = New-Item -ItemType Directory -Path $inputs
    npm ci --prefix tests/interop --ignore-scripts --no-fund --no-audit
    dotnet restore tests/interop/CuriosityFixture --locked-mode
    dotnet run -c Release --project tests/interop/CuriosityFixture --no-restore -- $inputs
    & $Python tests/interop/readstat.py generate $inputs
    $sources = @(Get-ChildItem -LiteralPath $inputs -File -Filter '*.sav')
    $runtimes = dotnet --list-runtimes
    foreach ($major in $RuntimeMajor) {
        $versions = @($runtimes | ForEach-Object {
            if ($_ -match "^Microsoft\.NETCore\.App ($major\.0\.\d+) ") { [version]$Matches[1] }
        } | Sort-Object -Descending)
        if ($versions.Count -eq 0) { throw "Install the supported .NET $major runtime." }
        $runtime = $versions[0].ToString()
        $corpus = Join-Path $work "net-$runtime"
        $null = New-Item -ItemType Directory -Path $corpus
        foreach ($source in $sources) { Copy-Item -LiteralPath $source.FullName -Destination $corpus }
        Write-Host "Verifying $($sources.Count) fresh conversions on .NET $runtime"
        dotnet exec --fx-version $runtime $consumerPath --files $corpus
        foreach ($source in $sources) {
            $output = $source.BaseName + '.zsav'
            if (!(Test-Path -LiteralPath (Join-Path $corpus $output) -PathType Leaf)) {
                throw ".NET $runtime did not produce $output."
            }
        }
        & $Python tests/interop/readstat.py verify $corpus
        node tests/interop/readers.mjs $corpus
        dotnet exec --fx-version $runtime $consumerPath
    }
}
finally { Pop-Location }
