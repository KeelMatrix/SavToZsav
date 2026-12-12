using System.Buffers.Binary;
using KeelMatrix.SavToZsav;

internal static class ApiCheck
{
    // Exercise the public surface using a producer's complete one-case file.
    internal static async Task RunAsync(byte[] valid)
    {
        const string sentinel = "PRIVATE-SYNTHETIC";
        System.Text.Encoding.ASCII.GetBytes(sentinel).CopyTo(valid, 109);
        byte[] invalid = (byte[])valid.Clone();
        invalid[0] = 0;
        await FormatError(invalid, SavToZsavError.InvalidHeader, 0);
        invalid[0] = valid[0];
        BinaryPrimitives.WriteInt32LittleEndian(invalid.AsSpan(72), 0);
        await FormatError(invalid, SavToZsavError.UnsupportedFormat, 72);
        invalid[72] = valid[72];
        BinaryPrimitives.WriteInt32LittleEndian(invalid.AsSpan(176), 42);
        await FormatError(invalid, SavToZsavError.InvalidDictionary, 176, record: 42);
        // Insert a variable and an empty document before the producer's first variable.
        byte[] outOfOrder = [.. valid[..176], 2, .. new byte[31], 6, .. new byte[7], .. valid[176..]];
        await FormatError(outOfOrder, SavToZsavError.InvalidDictionary, 216, record: 2);
        await FormatError(valid[..175], SavToZsavError.TruncatedInput, 175);
        await FormatError(valid, SavToZsavError.LimitExceeded, valid.Length - 1,
            options: new() { MaxInputBytes = valid.Length - 1 }, limit: "MaxInputBytes", partial: true);

        async Task FormatError(byte[] data, SavToZsavError code, long offset, int? record = null,
            SavToZsavOptions? options = null, string? limit = null, bool partial = false)
        {
            using var input = new MemoryStream(data);
            using var output = new MemoryStream();
            var error = await Expect<SavToZsavException>(() => SavToZsavConverter.ConvertAsync(input, output, options));
            if (error.Code != code || error.ByteOffset != offset || error.RecordType != record ||
                error.LimitName != limit || error.Message.Contains(sentinel, StringComparison.Ordinal) ||
                !input.CanRead || !output.CanWrite || (output.Length > 0) != partial)
                throw new InvalidOperationException($"Incorrect failure contract for {code}.");
        }

        using var source = new MemoryStream(valid);
        using var destination = new MemoryStream();
        using var readOnly = new MemoryStream([], writable: false);
        await Expect<ArgumentNullException>(() => SavToZsavConverter.ConvertAsync(null!, destination));
        await Expect<ArgumentException>(() => SavToZsavConverter.ConvertAsync(source, source));
        await Expect<ArgumentException>(() => SavToZsavConverter.ConvertAsync(source, readOnly));
        await Expect<ArgumentOutOfRangeException>(() => SavToZsavConverter.ConvertAsync(source, destination,
            new SavToZsavOptions { MaxBlocks = 0 }));
        using var cancel = new CancellationTokenSource();
        cancel.Cancel();
        var early = await Expect<OperationCanceledException>(() =>
            SavToZsavConverter.ConvertAsync(source, destination, cancellationToken: cancel.Token));
        if (early.CancellationToken != cancel.Token || source.Position != 0 || destination.Length != 0)
            throw new InvalidOperationException("Unexpected preflight mutation or cancellation token.");

        var failure = new IOException("Synthetic flush failure");
        using var failing = new FlushFailure(() => throw failure);
        if (await Expect<IOException>(() => SavToZsavConverter.ConvertAsync(source, failing)) != failure ||
            !source.CanRead || !failing.CanWrite || failing.Length == 0)
            throw new InvalidOperationException("Late I/O failure or stream ownership differs.");

        source.Position = 0;
        using var late = new CancellationTokenSource();
        using var cancelled = new FlushFailure(() =>
        {
            late.Cancel();
            throw new OperationCanceledException();
        });
        var error = await Expect<OperationCanceledException>(() =>
            SavToZsavConverter.ConvertAsync(source, cancelled, cancellationToken: late.Token));
        if (error.CancellationToken != late.Token || !source.CanRead || !cancelled.CanWrite || cancelled.Length == 0)
            throw new InvalidOperationException("Late cancellation or stream ownership differs.");
    }

    private static async Task<T> Expect<T>(Func<Task> action) where T : Exception
    {
        try { await action(); }
        catch (T error) { return error; }
        throw new InvalidOperationException($"Expected {typeof(T).Name}.");
    }

    private sealed class FlushFailure(Action fail) : MemoryStream
    {
        public override Task FlushAsync(CancellationToken cancellationToken)
        {
            fail();
            return Task.CompletedTask;
        }
    }
}
