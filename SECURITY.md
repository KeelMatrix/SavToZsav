# Security Policy

## Reporting a vulnerability

Keep suspected vulnerabilities out of public issues. Email keelmatrix@gmail.com or open a [private repository advisory](https://github.com/KeelMatrix/SavToZsav/security/advisories/new). Include the package and runtime versions, impact and a minimal synthetic reproduction. Remove real respondent data, labels and filenames. Use ordinary issues for non-sensitive bugs.

## Supported versions

Security fixes prioritize the latest released version on a best-effort basis.

## Processing survey files

The converter checks the SAV header, dictionary framing, encoding declarations and size limits. Cases and unknown extension payloads pass through as opaque data. Use a trusted statistical validator if your application must establish their meaning.

For untrusted inputs, set limits appropriate to your service and control resources and cancellation in the supplied streams. Multiple concurrent calls each have their own resource budget. Use disjoint storage and publish the destination only after successful completion. A late failure can leave partial survey data in the destination.

The converter clears its own survey-data buffers. Stream buffers, compression internals, storage and process memory are under the relevant runtime or caller's control. Treat both files as confidential. [Privacy](PRIVACY.md)
