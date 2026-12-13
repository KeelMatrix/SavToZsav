# Contributing

Use the SDK in `global.json`, PowerShell 7.4 or later, Python 3.13 and Node.js 24. Install the .NET 10 and 11 runtimes. From the repository root, install the Markdown parser and independent reader dependencies in an activated Python virtual environment.

```powershell
python -m pip install -r build/requirements.txt
python -m pip install -r tests/interop/requirements.txt
```

Build, test and inspect the packages, then install those exact files in a fresh consumer. The scripts select the latest installed stable patch of each required runtime. The first command requires an empty output directory.

```powershell
$packages = Join-Path $PWD ('artifacts/packages-' + [guid]::NewGuid().ToString('N'))
pwsh ./build/validate.ps1 -Packages $packages
if ($LASTEXITCODE -ne 0) { throw 'Package validation failed.' }
pwsh ./build/consumer.ps1 -Packages $packages
```

For a source-only check, run `pwsh ./build/validate.ps1 -SourceOnly`, then `pwsh ./build/interop.ps1 -Consumer tests/interop/SourceConsumer/bin/Release/net10.0/SourceConsumer.dll`. You can select an installed Python environment with `-Python` on either consumer script. The full descriptor-cap check is `dotnet tests/interop/SourceConsumer/bin/Release/net10.0/SourceConsumer.dll --full-cap`. It exercises 68,652,367,872 generated opaque bytes in counting streams and takes several minutes. Memory samples cover live managed data and exclude caller storage and native allocations.

## CI and release validation

The manual **Validate source before the package icon** workflow runs the source build, tests, audit and interoperability checks on Linux. Each runtime receives the same SAV inputs in a fresh directory. Both readers check every converted file there. Run `pwsh ./tests/interop/test-runtime-outputs.ps1` to exercise a second runtime that omits one output or all outputs after the first succeeds.

**Validate** runs on pushes to `main` and pull requests targeting `main`. You can also start it manually. The Linux package job inspects both NuGet archives, exercises all 16,384 block descriptors, and verifies that missing output from the second runtime causes the interoperability check to fail. Six jobs then restore the same package into an empty cache, one for each combination of Windows x64, Linux x64 or macOS arm64 and .NET 10 or 11. To reproduce one installation locally, pass `-RuntimeMajor 10` or `-RuntimeMajor 11` to `build/consumer.ps1`. The default runs both runtimes against one local installation. Release tags always use full validation.

Keep the unreleased badge, notice and coming-soon installation heading in the root README throughout development and first-release review. Keep the intended installation command in place and the changelog entry under `[Unreleased]`. The package includes the separate README in `src/KeelMatrix.SavToZsav`.

After first-release review accepts the candidate, finalize both files in one pre-tag commit. Remove the badge and notice, restore `## Install`, and check the install command and affected links. In `CHANGELOG.md`, place the single dated `[0.1.0]` entry after the separate `[Unreleased]` section, with one third-level `Added` heading. Use Markdown headings.

Verify the final commit independently and confirm that CI passes on that commit before obtaining authorization to tag it. Run `pwsh ./build/validate.ps1 -ReleaseTag v0.1.0` to check the tagged-source inputs and the packed README locally. The tag workflow repeats these checks and inspects the downloaded package again before NuGet sign-in. If first publication is postponed or fails and the package remains unpublished, restore all three markers on `main` when the release stops progressing.

The release checks read the rendered target entry, root README and archived README. Remove notices that the release is planned, publication requires or awaits approval, the release date is TBD or the package is unavailable. The checks recognize the package name, version and tag across line breaks, emphasis and inline HTML.

The status can come before or after the subject. A version is optional. A soft wrap, Markdown hard break or HTML `<br>` can occur inside a notice. The check reads the entire target, including a framework such as `(net8.0)` and any version suffix, before separating adjacent notices.

For example, both “KeelMatrix.SavToZsav v0.1.0 (net8.0) — Unreleased” and “Converts .sav files (planned for KeelMatrix.SavToZsav v0.1.0)” block 0.1.0. The following plan applies only to 0.1.1, even if the two notices change places or a comma, colon or dash separates them.

```markdown
KeelMatrix.SavToZsav v0.1.0 — Approved
Planned release:
KeelMatrix.SavToZsav v0.1.1
```

Each notice keeps its own subject and status. “KeelMatrix.SavToZsav is not yet publicly released” blocks the release even alongside “Other.Tool v0.1.1 — Approved”. In either order, “Planned release: Other.Tool v0.1.0” and “Approved: KeelMatrix.SavToZsav v0.1.1” can both stay. Neither describes a draft of this package. Build results are checked separately.

Once a status completes a notice, a description or fixture label on the next line starts separately. For example, “SavToZsav — Unreleased” still blocks the release when the next line describes a capability. “Unreleased files” describes the files. A release date or publication status keeps its named owner, so “Other.Tool: publication pending” can stay. A separate “Publication is awaiting approval” after a capability description blocks the release.

Keep listings for the target version out of `[Unreleased]`, even if they say the release was approved. This includes badges and plans such as “Preserves labels (planned for v0.1.0)”. Plans for 0.1.1 can stay there. A notice without a version does not list 0.1.0.

The checks read image alt text, titles and static Shields badges. A query label replaces the path label, even when blank. An `Unreleased` message fails with no label, a blank label or a release label such as `Public release status`, `NuGet publication` or `Release v0.1.0`.

A label such as `Test fixtures` gives a bare status or version-only plan its subject. An explicit package statement keeps its own subject even without a version. Under a `SavToZsav build` label, both “Approval required for KeelMatrix.SavToZsav v0.1.0” and “The package is not available on NuGet yet” block 0.1.0. The archived README must match its project-local source byte for byte in every build.

Describe what the first release provides. For example, write “Preserves value labels.” Wording such as “Now preserves value labels” or “Fixed missing labels” implies a change from an earlier release and fails the check. Review every bullet against the package at the commit to be tagged. Later versions can describe fixes and other material differences from the preceding published version, with dated entries in descending version order.

## Compatibility

Version 0.1.0 preserves every dictionary and case byte except the header signature and compression flag. Inflating the blocks and reversing those two edits must recover the complete source. Zlib output can differ across runtimes. For changes to accepted formats, byte preservation or framing, update the synthetic producer fixtures, independent byte comparison, both reader checks, both READMEs and the changelog together. Exercise empty, single-block, block-boundary and multi-block payloads, labeled variables and opaque extensions. ReadStat and datareader-spss must agree on the source and converted rows and all metadata each exposes. Keep real survey data out of tests.

Declare repository dependency versions in `Directory.Packages.props`. Record public API changes in `PublicAPI.Unshipped.txt`, XML documentation and consumer examples. Promote accepted declarations to `PublicAPI.Shipped.txt` when freezing the release API. Keep the packed README self-contained. Send confidential reports using [the security policy](SECURITY.md).
