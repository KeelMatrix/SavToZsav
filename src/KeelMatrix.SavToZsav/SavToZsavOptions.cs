namespace KeelMatrix.SavToZsav;

/// <summary>Per-conversion limits. Values can only reduce the built-in resource ceilings.</summary>
public sealed class SavToZsavOptions
{
    /// <summary>Maximum bytes from the first header byte through dictionary termination. Defaults to 16 MiB.</summary>
    public int MaxDictionaryBytes { get; init; } = 16_777_216;

    /// <summary>Maximum source bytes, including the dictionary. Defaults to 64 GiB.</summary>
    public long MaxInputBytes { get; init; } = 68_719_476_736;

    /// <summary>Maximum destination length, including the complete trailer. Defaults to 75,161,927,680 bytes.</summary>
    public long MaxOutputBytes { get; init; } = 75_161_927_680;

    /// <summary>Maximum number of nonempty 4,190,208-byte blocks. Defaults to 16,384.</summary>
    public int MaxBlocks { get; init; } = 16_384;

    internal void Validate()
    {
        Check(MaxDictionaryBytes, 16_777_216, nameof(MaxDictionaryBytes));
        Check(MaxInputBytes, 68_719_476_736, nameof(MaxInputBytes));
        Check(MaxOutputBytes, 75_161_927_680, nameof(MaxOutputBytes));
        Check(MaxBlocks, 16_384, nameof(MaxBlocks));
    }

    private static void Check(long value, long maximum, string name)
    {
        if (value <= 0 || value > maximum)
            throw new ArgumentOutOfRangeException(name);
    }
}
