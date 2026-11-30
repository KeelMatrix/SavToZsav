[CmdletBinding()]
param([Parameter(Mandatory)][string]$Consumer, [string]$Python = 'python')
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
Set-StrictMode -Version Latest
$root = Split-Path $PSScriptRoot -Parent
$consumerPath = (Resolve-Path -LiteralPath $Consumer).Path
Push-Location -LiteralPath $root
try {
    $corpus = Join-Path $root ('artifacts/fixtures-' + [guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $corpus
    npm ci --prefix tests/interop --ignore-scripts --no-fund --no-audit
    dotnet restore tests/interop/CuriosityFixture --locked-mode
    dotnet run -c Release --project tests/interop/CuriosityFixture --no-restore -- $corpus
    & $Python tests/interop/readstat.py generate $corpus
    $runtimes = dotnet --list-runtimes
    foreach ($major in 10,11) {
        $versions = @($runtimes | ForEach-Object {
            if ($_ -match "^Microsoft\.NETCore\.App ($major\.0\.\d+) ") { [version]$Matches[1] }
        } | Sort-Object -Descending)
        if ($versions.Count -eq 0) { throw "Install the supported .NET $major runtime." }
        $runtime = $versions[0].ToString()
        dotnet exec --fx-version $runtime $consumerPath --files $corpus
        & $Python tests/interop/readstat.py verify $corpus
        node tests/interop/readers.mjs $corpus
        dotnet exec --fx-version $runtime $consumerPath
    }
}
finally { Pop-Location }
