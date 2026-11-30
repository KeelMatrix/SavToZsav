namespace KeelMatrix.SavToZsav;

/// <summary>Classifies a file or resource-policy rejection.</summary>
public enum SavToZsavError
{
    /// <summary>The signature or header fields do not describe a recognized file.</summary>
    InvalidHeader,
    /// <summary>The file uses an unsupported format, platform or encoding.</summary>
    UnsupportedFormat,
    /// <summary>A dictionary record is malformed or out of sequence.</summary>
    InvalidDictionary,
    /// <summary>The stream ended before a required field was complete.</summary>
    TruncatedInput,
    /// <summary>A configured conversion limit would be exceeded.</summary>
    LimitExceeded
}

/// <summary>A structural or limit error. Diagnostics omit file contents and paths.</summary>
public sealed class SavToZsavException : Exception
{
    internal SavToZsavException(SavToZsavError code, long offset, int? record = null, string? limit = null)
        : base(limit is null ? $"{code} at byte {offset}." : $"{limit} exceeded at byte {offset}.")
    {
        Code = code;
        ByteOffset = offset;
        RecordType = record;
        LimitName = limit;
    }

    /// <summary>The kind of rejection.</summary>
    public SavToZsavError Code { get; }
    /// <summary>The zero-based offset in the relevant input or output stream.</summary>
    public long ByteOffset { get; }
    /// <summary>The dictionary record type, when known.</summary>
    public int? RecordType { get; }
    /// <summary>The option whose ceiling was exceeded, when applicable.</summary>
    public string? LimitName { get; }
}
