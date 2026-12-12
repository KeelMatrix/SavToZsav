# KeelMatrix.SavToZsav

Convert supported existing SPSS SAV files to ZSAV while preserving their dictionary and bytecode payload bytes.

## Install

```shell
dotnet add package KeelMatrix.SavToZsav --version 0.1.0
```

## Quick Start

With a completed UTF-8 bytecode SAV export on disk, create an empty destination.

```csharp
using KeelMatrix.SavToZsav;

using var input = File.OpenRead("existing.sav");
using var output = new FileStream("existing.zsav", FileMode.CreateNew);
var result = await SavToZsavConverter.ConvertAsync(input, output);
Console.WriteLine($"{result.OutputBytes} bytes; {result.BlockCount} blocks");
```

The supported source is a little-endian IEEE bytecode SAV with explicit UTF-8 metadata. Forward-only input is supported. Keep the output seekable and writable and give the conversion exclusive use of both streams, backed by different storage. The converter leaves them open and flushes the destination on success.

The dictionary must contain variables first, then optional value-label and association pairs, optional documents, and finally extensions before the terminator. Each association must immediately follow its value labels. An out-of-order record raises `SavToZsavException` with code `InvalidDictionary`, the record type and its starting byte offset before the first output write.

The converter preserves opaque case data and unknown dictionary extensions. It cannot repair case data or guarantee size reduction. Use `SavToZsavOptions` for smaller per-call size and block limits. Caller cancellation carries the supplied token. Independent stream errors and timeouts propagate. On any failure, discard partial output. Library-generated format errors contain structural information only. The net8.0 library uses framework compression and has no runtime package dependencies or telemetry.

See the [stream contract, limits and recovery](https://github.com/KeelMatrix/SavToZsav#streams-and-limits) and [MIT license](https://github.com/KeelMatrix/SavToZsav/blob/main/LICENSE).
