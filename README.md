# KeelMatrix.SavToZsav

![Status: Unreleased](https://img.shields.io/badge/Status-Unreleased-yellow)

Convert supported existing SPSS SAV files to ZSAV while preserving their dictionary and bytecode payload bytes. Use it to compress a completed survey export for delivery to a recipient who can open ZSAV. You can supply an existing file from Curiosity.SPSS or ReadStat without reconstructing variables or rows.

> [!IMPORTANT]
> This project is currently under active development and has not yet
> been released. The NuGet package is not available at this time.
> Installation instructions are provided in anticipation of the first
> public release.

## Installation (Coming Soon)

```shell
dotnet add package KeelMatrix.SavToZsav --version 0.1.0
```

## Quick Start

Supply an existing UTF-8, bytecode-compressed SAV and choose a new output filename.

```csharp
using KeelMatrix.SavToZsav;

using var input = File.OpenRead("existing.sav");
using var output = new FileStream("existing.zsav", FileMode.CreateNew);
var result = await SavToZsavConverter.ConvertAsync(input, output);
Console.WriteLine($"{result.InputBytes} bytes became {result.OutputBytes} bytes in {result.BlockCount} blocks.");
```

After a writer finishes an export to a seekable stream, flush it and set its position to zero. For example, if your writer left `export` open, you can pass its bytes directly to the converter.

```csharp
export.Position = 0;
using var destination = new FileStream("delivery.zsav", FileMode.CreateNew);
await SavToZsavConverter.ConvertAsync(export, destination, cancellationToken: cancellationToken);
```

## Supported files

The converter accepts little-endian, IEEE binary64, layout-2 `$FL2` files with bytecode compression and bias 100. The dictionary must explicitly declare UTF-8 through a machine-integer record (character code 65001), an encoding record, or both in agreement. Legacy encodings, uncompressed or encrypted SAV, existing ZSAV and reverse conversion are outside the supported formats.

The dictionary starts with one or more variable records (2). Optional value labels (3) each require an immediate variable association (4). Optional documents (6) follow the label pairs. Extensions (7) come last, before the terminator (999). Records can repeat within a group, and the two encoding declarations can appear in either order. A return to an earlier group fails with `InvalidDictionary` before any output write. `RecordType` and `ByteOffset` identify the offending record.

The converter changes the signature and compression flag, preserves all other dictionary bytes, and wraps opaque case bytes in RFC 1950 blocks. Reversing the two header edits and inflating the blocks recovers the original bytes. Empty datasets are supported. Compressed output varies by runtime and can be larger than the input. Unknown extension contents pass through. A malformed case stream can remain malformed.

## Streams and limits

Give each call exclusive access to disjoint input and output storage. Start at the first input byte. Forward-only input works. The output must be writable, seekable, empty and positioned at zero. The converter leaves both streams open. Success flushes once and leaves the destination at its end. Independent calls can run concurrently on different streams.

| Option | Default and maximum |
| --- | ---: |
| `MaxDictionaryBytes` (including header and terminator) | 16,777,216 |
| `MaxInputBytes` | 68,719,476,736 |
| `MaxOutputBytes` | 75,161,927,680 |
| `MaxBlocks` | 16,384 |

Set a smaller positive limit in `SavToZsavOptions` to bound work per request. Blocks hold up to 4,190,208 input bytes each, so the block ceiling also caps payload at 68,652,367,872 bytes. Reads can consume one lookahead byte to detect an input-limit violation. Cancellation is checked between chunks of at most 64 KiB. I/O cancellation latency depends on the caller's streams.

## Failure and recovery

Header, dictionary and minimum-output checks finish before the first write. After writing starts, cancellation, resource limits or I/O failures can leave a partial file. Close and discard it. Publish the output only after the task succeeds. Retry with fresh streams positioned at zero.

`SavToZsavException.Code` distinguishes `InvalidHeader`, `UnsupportedFormat`, `InvalidDictionary`, `TruncatedInput` and `LimitExceeded`. Its byte offset, optional record type and limit name can identify the failure without recording survey contents. Invalid arguments use standard argument exceptions. Caller cancellation carries the supplied token, including when a stream uses a linked timeout. Independent stream errors and timeouts propagate.

## Compatibility and privacy

The package targets `net8.0` and uses the framework's ZLIB implementation. It adds zero runtime packages. The qualification targets are .NET 10 and 11 on Windows x64, Linux x64 and macOS arm64. Choose a statistical reader/writer such as ReadStat when you need to decode cases, edit variables or change encodings. Use SavToZsav when preserving existing bytes is the requirement.

Conversion runs locally against your streams. The library performs no independent network or filesystem operations. See [privacy](PRIVACY.md), [security and reporting](SECURITY.md), [changes](CHANGELOG.md) and [contributing](CONTRIBUTING.md).

## License

[MIT](LICENSE).
