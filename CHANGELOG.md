# Changelog

This file records user-visible changes to KeelMatrix.SavToZsav.

## [Unreleased]

## [0.1.0] - 2026-12-13

### Added

- [`SavToZsavConverter.ConvertAsync`](README.md#quick-start) converts supported UTF-8, bytecode-compressed SPSS SAV exports to ZSAV without decoding survey responses.
- You can recover the original file byte for byte by decompressing the ZSAV blocks and restoring the SAV signature and compression flag.
- The converter accepts forward-only input, writes to a separate, empty, seekable destination and leaves both streams open.
- The converter checks the header and dictionary structure before the first write and reports out-of-order records by type and byte offset.
- [`SavToZsavOptions`](README.md#streams-and-limits) lets you limit dictionary size, input bytes, output bytes and block count per conversion.
