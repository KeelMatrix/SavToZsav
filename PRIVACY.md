# Privacy

SavToZsav reads and writes only the two streams supplied to a conversion. It creates no temporary files, transmits no information, and records no telemetry or persistent state. Caller-provided streams can have their own behavior.

Generated format diagnostics identify an error code, byte offset and, where applicable, record type or limit name. Errors propagated from a caller stream can contain that stream's own details. Keep input, completed output and partial files within your data-handling policy. Report vulnerabilities through [the security policy](SECURITY.md).
