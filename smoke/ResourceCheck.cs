using System.Buffers.Binary;
using KeelMatrix.SavToZsav;

internal static class ResourceCheck
{
    private const int DictionaryBytes = 1 << 24;
    private const int Block = 0x3ff000;

    public static async Task RunAsync(bool fullCap)
    {
        foreach (long size in fullCap ? new[] { 16L << 20, 256L << 20, 16_384L * Block } : new[] { 16L << 20, 256L << 20 })
        {
            using var source = new GeneratedSource(size);
            long baseline = GC.GetTotalMemory(true);
            long peak = baseline;
            void Sample() => peak = Math.Max(peak, GC.GetTotalMemory(true));
            source.Sample = Sample;
            using var sink = new CountingOutput(Sample);
            var result = await SavToZsavConverter.ConvertAsync(source, sink);
            long growth = peak - baseline;
            if (result.InputBytes != DictionaryBytes + size || result.BlockCount != (size + Block - 1) / Block ||
                result.OutputBytes != sink.Length || sink.Position != sink.Length || growth > (64L << 20))
                throw new InvalidOperationException("Resource or framing invariant failed.");
            Console.WriteLine($"Payload {size}, dictionary {DictionaryBytes}, blocks {result.BlockCount}, sampled live managed growth {growth} bytes.");
        }
    }

    // A valid bounded dictionary followed by generated opaque bytes. No disk allocation
    // or claim about statistical cases. Sample while dictionary and block data are live.
    private sealed class GeneratedSource(long payload) : Stream
    {
        private readonly byte[] start = Header();
        private readonly byte[] end = [231, 3, 0, 0, 0, 0, 0, 0];
        private long consumed;
        private long nextSample = DictionaryBytes - 65536;
        internal Action? Sample { get; set; }
        private static byte[] Header()
        {
            using var stream = new MemoryStream();
            using var w = new BinaryWriter(stream);
            byte[] header = new byte[176];
            "$FL2"u8.CopyTo(header);
            BinaryPrimitives.WriteInt32LittleEndian(header.AsSpan(64), 2);
            BinaryPrimitives.WriteInt32LittleEndian(header.AsSpan(72), 1);
            BinaryPrimitives.WriteDoubleLittleEndian(header.AsSpan(84), 100);
            w.Write(header);
            foreach (int value in new[] { 2, 0, 0, 0, 0, 0, 0, 0, 7, 20, 1, 5 }) w.Write(value);
            w.Write("UTF-8"u8);
            foreach (int value in new[] { 7, 901, 1 }) w.Write(value);
            w.Write(DictionaryBytes - (int)stream.Position - 4 - 8);
            return stream.ToArray();
        }
        public override ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            token.ThrowIfCancellationRequested();
            int count = (int)Math.Min(buffer.Length, DictionaryBytes + payload - consumed);
            Span<byte> dest = buffer.Span[..count];
            dest.Clear();
            if (consumed < start.Length)
                start.AsSpan((int)consumed, Math.Min(count, start.Length - (int)consumed)).CopyTo(dest);
            int overlap = (int)Math.Clamp(DictionaryBytes - 8L - consumed, 0, count);
            long within = consumed + overlap - (DictionaryBytes - 8L);
            if (within >= 0 && within < 8)
                end.AsSpan((int)within, Math.Min(8 - (int)within, count - overlap)).CopyTo(dest[overlap..]);
            consumed += count;
            if (consumed >= nextSample)
            {
                Sample?.Invoke();
                nextSample = consumed + (consumed < (512L << 20) ? (16L << 20) : (4L << 30));
            }
            return ValueTask.FromResult(count);
        }
        public override bool CanRead => true;
        public override bool CanSeek => false;
        public override bool CanWrite => false;
        public override long Length => throw new NotSupportedException();
        public override long Position { get => throw new NotSupportedException(); set => throw new NotSupportedException(); }
        public override void Flush() => throw new NotSupportedException();
        public override int Read(byte[] buffer, int offset, int count) => throw new NotSupportedException();
        public override long Seek(long offset, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long value) => throw new NotSupportedException();
        public override void Write(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    }

    private sealed class CountingOutput(Action sample) : Stream
    {
        private long end;
        public override bool CanRead => false;
        public override bool CanWrite => true;
        public override bool CanSeek => true;
        public override long Length => end;
        public override long Position { get; set; }
        public override ValueTask WriteAsync(ReadOnlyMemory<byte> buffer, CancellationToken token = default)
        {
            token.ThrowIfCancellationRequested();
            if (Position == 0) sample();
            Position += buffer.Length;
            end = Math.Max(end, Position);
            return ValueTask.CompletedTask;
        }
        public override Task FlushAsync(CancellationToken token) { sample(); return Task.CompletedTask; }
        public override void Flush() => throw new NotSupportedException();
        public override int Read(byte[] buffer, int offset, int count) => throw new NotSupportedException();
        public override long Seek(long offset, SeekOrigin origin) => throw new NotSupportedException();
        public override void SetLength(long value) => throw new NotSupportedException();
        public override void Write(byte[] buffer, int offset, int count) => throw new NotSupportedException();
    }
}
