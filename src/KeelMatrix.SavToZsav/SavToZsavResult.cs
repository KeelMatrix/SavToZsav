namespace KeelMatrix.SavToZsav;

/// <summary>Counts from a completed and flushed conversion.</summary>
public sealed class SavToZsavResult
{
    internal SavToZsavResult(long inputBytes, long outputBytes, int blockCount) =>
        (InputBytes, OutputBytes, BlockCount) = (inputBytes, outputBytes, blockCount);

    /// <summary>Total bytes consumed from the original file.</summary>
    public long InputBytes { get; }
    /// <summary>Final destination length, including compression metadata.</summary>
    public long OutputBytes { get; }
    /// <summary>Number of RFC 1950 blocks emitted.</summary>
    public int BlockCount { get; }
}
