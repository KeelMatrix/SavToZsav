# Working on SavToZsav

The library lives in `src/KeelMatrix.SavToZsav`. Its public entry point is `SavToZsavConverter.ConvertAsync`. Read the stream contract in README.md before changing validation order or output framing. Use tests under `tests` for dictionary, framing and caller-stream behavior.

Run `dotnet test -c Release` for behavioral changes and `pwsh ./build/validate.ps1` for package or workflow changes. Keep edits focused. Update the public API baseline, XML documentation and both READMEs when the contract changes. Summarize which tests and package checks ran.
