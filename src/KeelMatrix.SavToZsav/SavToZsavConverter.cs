using System.Buffers.Binary;
using System.IO.Compression;
using System.Security.Cryptography;

namespace KeelMatrix.SavToZsav;

/// <summary>Converts supported bytecode-compressed SPSS SAV streams into ZSAV containers.</summary>
public static class SavToZsavConverter
{
    private const int ChunkSize = 64 * 1024;
    private const int BlockSize = 0x3ff000;

    /// <summary>Preserves the dictionary and opaque case bytes, with only the signature and compression flag edited.</summary>
    /// <param name="input">Readable little-endian UTF-8 bytecode SAV, positioned at its first byte.</param>
    /// <param name="output">Empty, writable, seekable destination positioned at zero. Use disjoint underlying storage.</param>
    /// <param name="options">Optional resource ceilings.</param>
    /// <param name="cancellationToken">Checked between I/O chunks and before patching and flushing.</param>
    /// <returns>Counts after successful flush. The destination is positioned at its end.</returns>
    /// <remarks>Both streams remain open. Give the conversion exclusive use of both streams.
    /// Before writing, the converter checks that variables precede optional value-label and association pairs,
    /// optional documents and extensions, in that order. Each association immediately follows its value labels.
    /// An out-of-order record reports <see cref="SavToZsavError.InvalidDictionary"/> at the record's starting offset.
    /// Discard partial output on failure. Case bytecode validity is the caller's responsibility.</remarks>
    /// <exception cref="ArgumentException">Stream capabilities, initial positions or storage identity are unsuitable.</exception>
    /// <exception cref="ArgumentOutOfRangeException">An option is nonpositive or exceeds its ceiling.</exception>
    /// <exception cref="SavToZsavException">A format, structure or resource check failed.</exception>
    /// <exception cref="IOException">A caller stream reported an I/O failure.</exception>
    /// <exception cref="OperationCanceledException">Caller cancellation carries the supplied token. Independent stream cancellation propagates.</exception>
    public static async Task<SavToZsavResult> ConvertAsync(Stream input, Stream output,
        SavToZsavOptions? options = null, CancellationToken cancellationToken = default)
    {
        ArgumentNullException.ThrowIfNull(input);
        ArgumentNullException.ThrowIfNull(output);
        options ??= new();
        options.Validate();
        try
        {
            cancellationToken.ThrowIfCancellationRequested();
            if (ReferenceEquals(input, output)) throw new ArgumentException("Use disjoint source and destination streams.", nameof(output));
            if (!input.CanRead || (input.CanSeek && input.Position != 0))
                throw new ArgumentException("Supply a readable stream at the first file byte.", nameof(input));
            if (!output.CanWrite || !output.CanSeek || output.Length != 0 || output.Position != 0)
                throw new ArgumentException("Supply an empty, writable, seekable stream at position zero.", nameof(output));

            var frame = new byte[24];
            long prefixLength;
            using (var prefix = new DictionaryPrefix(input, options, cancellationToken))
            {
                await prefix.ReadAsync().ConfigureAwait(false);
                prefixLength = prefix.Length;
                RequireSpace(prefixLength, 48, options.MaxOutputBytes);
                await prefix.WriteAsync(output).ConfigureAwait(false);
            }
            cancellationToken.ThrowIfCancellationRequested();
            await output.WriteAsync(frame, cancellationToken).ConfigureAwait(false);

            var blocks = new List<Block>();
            var (inputBytes, trailerOffset) = await WriteBlocksAsync(input, output, options, prefixLength, blocks, cancellationToken)
                .ConfigureAwait(false);
            long outputBytes = await FinishAsync(output, frame, blocks, prefixLength, trailerOffset, options.MaxOutputBytes, cancellationToken)
                .ConfigureAwait(false);
            return new(inputBytes, outputBytes, blocks.Count);
        }
        catch (OperationCanceledException e) when (cancellationToken.IsCancellationRequested &&
            e.CancellationToken != cancellationToken)
        {
            // A stream can use a linked timeout token or report cancellation without a token.
            throw new OperationCanceledException("Conversion was canceled.", e, cancellationToken);
        }
    }

    private static async Task<(long InputBytes, long TrailerOffset)> WriteBlocksAsync(Stream input, Stream output,
        SavToZsavOptions options, long prefixLength, List<Block> blocks, CancellationToken cancellationToken)
    {
        long inputBytes = prefixLength;
        long outputBytes = prefixLength + 24;
        byte[] chunk = new byte[ChunkSize];
        byte[]? compressed = null;
        try
        {
            bool end = false;
            while (!end)
            {
                int count = await ReadPayloadAsync(input, chunk, blocks.Count == options.MaxBlocks ? 1 : ChunkSize,
                    inputBytes, options.MaxInputBytes, cancellationToken).ConfigureAwait(false);
                if (count == 0) break;
                if (blocks.Count == options.MaxBlocks)
                    throw new SavToZsavException(SavToZsavError.LimitExceeded, inputBytes, limit: nameof(options.MaxBlocks));

                // zlib's worst-case overhead for a block of this size is under 64 KiB.
                compressed ??= new byte[BlockSize + ChunkSize];
                using var storage = new MemoryStream(compressed, writable: true);
                storage.SetLength(0);
                int rawLength = 0;
                using (var zlib = new ZLibStream(storage, CompressionLevel.Optimal, leaveOpen: true))
                {
                    while (true)
                    {
                        cancellationToken.ThrowIfCancellationRequested();
                        zlib.Write(chunk.AsSpan(0, count));
                        rawLength += count;
                        if (rawLength == BlockSize) break;
                        count = await ReadPayloadAsync(input, chunk, Math.Min(ChunkSize, BlockSize - rawLength),
                            checked(inputBytes + rawLength), options.MaxInputBytes, cancellationToken).ConfigureAwait(false);
                        if (count == 0) { end = true; break; }
                    }
                }
                int packedLength = checked((int)storage.Length);
                RequireSpace(outputBytes, packedLength, options.MaxOutputBytes);
                for (int pos = 0; pos < packedLength; pos += ChunkSize)
                {
                    cancellationToken.ThrowIfCancellationRequested();
                    await output.WriteAsync(compressed.AsMemory(pos, Math.Min(ChunkSize, packedLength - pos)), cancellationToken)
                        .ConfigureAwait(false);
                }
                blocks.Add(new(inputBytes, outputBytes, rawLength, packedLength));
                inputBytes = checked(inputBytes + rawLength);
                outputBytes = checked(outputBytes + packedLength);
            }
            return (inputBytes, outputBytes);
        }
        finally
        {
            CryptographicOperations.ZeroMemory(chunk);
            if (compressed is not null) CryptographicOperations.ZeroMemory(compressed);
        }
    }

    private static async Task<long> FinishAsync(Stream output, byte[] frame, List<Block> blocks,
        long prefixLength, long outputBytes, long maximum, CancellationToken cancellationToken)
    {
        long trailerLength = 24L + 24L * blocks.Count;
        RequireSpace(outputBytes, trailerLength, maximum);
        BinaryPrimitives.WriteInt64LittleEndian(frame, -100);
        BinaryPrimitives.WriteInt32LittleEndian(frame.AsSpan(16), BlockSize);
        BinaryPrimitives.WriteInt32LittleEndian(frame.AsSpan(20), blocks.Count);
        cancellationToken.ThrowIfCancellationRequested();
        await output.WriteAsync(frame, cancellationToken).ConfigureAwait(false);
        foreach (var block in blocks)
        {
            cancellationToken.ThrowIfCancellationRequested();
            BinaryPrimitives.WriteInt64LittleEndian(frame, block.InputOffset);
            BinaryPrimitives.WriteInt64LittleEndian(frame.AsSpan(8), block.OutputOffset);
            BinaryPrimitives.WriteInt32LittleEndian(frame.AsSpan(16), block.RawBytes);
            BinaryPrimitives.WriteInt32LittleEndian(frame.AsSpan(20), block.PackedBytes);
            await output.WriteAsync(frame, cancellationToken).ConfigureAwait(false);
        }

        cancellationToken.ThrowIfCancellationRequested();
        output.Position = prefixLength;
        BinaryPrimitives.WriteInt64LittleEndian(frame, prefixLength);
        BinaryPrimitives.WriteInt64LittleEndian(frame.AsSpan(8), outputBytes);
        BinaryPrimitives.WriteInt64LittleEndian(frame.AsSpan(16), trailerLength);
        await output.WriteAsync(frame, cancellationToken).ConfigureAwait(false);
        outputBytes = checked(outputBytes + trailerLength);
        cancellationToken.ThrowIfCancellationRequested();
        output.Position = outputBytes;
        cancellationToken.ThrowIfCancellationRequested();
        await output.FlushAsync(cancellationToken).ConfigureAwait(false);
        cancellationToken.ThrowIfCancellationRequested();
        return outputBytes;
    }

    private static async ValueTask<int> ReadPayloadAsync(Stream input, byte[] chunk, int count, long consumed,
        long maximum, CancellationToken token)
    {
        token.ThrowIfCancellationRequested();
        long remaining = maximum - consumed;
        int request = (int)Math.Min(count, remaining + 1);
        int read = await input.ReadAsync(chunk.AsMemory(0, request), token).ConfigureAwait(false);
        if (read > remaining)
            throw new SavToZsavException(SavToZsavError.LimitExceeded, maximum, limit: nameof(SavToZsavOptions.MaxInputBytes));
        return read;
    }

    private static void RequireSpace(long position, long length, long maximum)
    {
        if (length > maximum - position)
            throw new SavToZsavException(SavToZsavError.LimitExceeded, position, limit: nameof(SavToZsavOptions.MaxOutputBytes));
    }

    private readonly record struct Block(long InputOffset, long OutputOffset, int RawBytes, int PackedBytes);
}
