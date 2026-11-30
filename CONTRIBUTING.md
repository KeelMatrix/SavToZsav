# Contributing

Use the SDK pinned by global.json and PowerShell 7. From the repository root run `dotnet restore --locked-mode` and `dotnet test -c Release`. Run `pwsh ./build/validate.ps1` for the full source and pack checks. It prints the path to a fresh artifact directory. Run `pwsh ./build/consumer.ps1 -Packages <directory>` on a machine with the .NET 10 and 11 runtimes to exercise the packaged library.

The interoperability checks use Python 3.13 and Node. Install `tests/interop/requirements.txt` in an isolated Python environment. Put that interpreter on PATH or pass its path with `-Python` to the consumer script. The script generates synthetic inputs, compares all exposed metadata and rows with two independent readers, and reverses the framing to compare every source byte. Build artifacts and generated surveys stay in ignored output directories.

For source-only verification, build the solution and run `pwsh ./build/interop.ps1 -Consumer tests/interop/SourceConsumer/bin/Release/net10.0/SourceConsumer.dll`. For the maximum descriptor count, invoke that consumer with `--full-cap`. It processes a generated opaque payload of 68,652,367,872 bytes using counting streams. Allow several minutes. The resource measurement samples live managed memory and excludes caller storage and native allocations.

Public API changes must update the shipping project's PublicAPI.Unshipped.txt, XML documentation and consumer examples. Keep the packable project's README self-contained. Describe expected behavior and include a synthetic regression case for a parser or streaming change. Send security reports privately as described in [SECURITY.md](SECURITY.md).
