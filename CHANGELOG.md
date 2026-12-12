# Changelog

This file records user-visible changes to KeelMatrix.SavToZsav.

## [Unreleased]

### Added

- Planned for 0.1.0. Convert supported UTF-8 bytecode SAV streams into ZSAV using bounded dictionary and block storage.
- Preserve dictionary and case bytes apart from the signature and compression-field changes. Return byte and block counts after successful flush.
- Reject malformed or out-of-order dictionary records before writing output. Report the offending record type and byte offset for ordering errors.
- Set per-call resource limits and identify caller cancellation by its token.
