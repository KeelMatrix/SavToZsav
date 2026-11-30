param([Parameter(Mandatory)][string]$Package, [Parameter(Mandatory)][string]$Symbols,
    [Parameter(Mandatory)][string]$LibraryPath)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Read-ArchiveEntry([string]$archive, [string]$entry) {
    $zip = [IO.Compression.ZipFile]::OpenRead($archive)
    try {
        $stream = $zip.GetEntry($entry).Open()
        try {
            $memory = [IO.MemoryStream]::new()
            $stream.CopyTo($memory)
            $memory.Position = 0
            return ,$memory
        }
        finally { $stream.Dispose() }
    }
    finally { $zip.Dispose() }
}

$dll = Read-ArchiveEntry $Package "$LibraryPath.dll"
$pdb = Read-ArchiveEntry $Symbols "$LibraryPath.pdb"
$pe = [Reflection.PortableExecutable.PEReader]::new($dll)
$provider = [Reflection.Metadata.MetadataReaderProvider]::FromPortablePdbStream($pdb)
try {
    $entries = @($pe.ReadDebugDirectory() | Where-Object Type -eq CodeView)
    if ($entries.Count -ne 1) { throw 'Expected one CodeView debug identifier in the assembly.' }
    $cv = $pe.ReadCodeViewDebugDirectoryData($entries[0])
    $id = [Reflection.Metadata.BlobContentId]::new($provider.GetMetadataReader().DebugMetadataHeader.Id)
    if ($id.Guid -ne $cv.Guid -or $id.Stamp -ne $entries[0].Stamp -or $cv.Age -ne 1) {
        throw 'Portable PDB identifier differs from the assembly CodeView entry.'
    }
}
finally {
    $provider.Dispose()
    $pe.Dispose()
    $pdb.Dispose()
    $dll.Dispose()
}
