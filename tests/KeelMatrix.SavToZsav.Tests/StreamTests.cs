using System.Buffers.Binary;
using System.IO.Compression;
using static KeelMatrix.SavToZsav.Tests.FileCases;

namespace KeelMatrix.SavToZsav.Tests;

public class StreamTests
{
    private const int Block = 0x3ff000;

    private static readonly byte[] Labels = Words(3, 1, 0, 0, 0, 0, 4, 1, 1);
    private static readonly byte[] Document = [.. Words(6, 1), .. new byte[80]];

    private static byte[] LabeledVariable(int totalLength)
    {
        int size = totalLength - 36;
        return [.. Words(2, 0, 1, 0, 0, 0, 0, 0, size), .. new byte[size]];
    }

    [Theory]
    [InlineData(3, 2)]
    [InlineData(6, 2)]
    [InlineData(6, 3)]
    [InlineData(7, 2)]
    [InlineData(7, 3)]
    [InlineData(7, 6)]
    public async Task RejectsBackwardDictionaryTransitions(int previous, int offending)
    {
        static byte[] Section(int type) => type switch
        {
            2 => Variable,
            3 => Labels,
            6 => Document,
            7 => Machine,
            _ => throw new ArgumentOutOfRangeException(nameof(type))
        };
        byte[] prior = Section(previous), next = Section(offending);
        await RejectOrder([.. Header(), .. Variable, .. prior], next, offending, 1);
        byte[] padded = LabeledVariable(65536 - Header().Length - prior.Length);
        await RejectOrder([.. Header(), .. padded, .. prior], next, offending, 17);
        if (previous == 7)
        {
            // An opaque extension allows an unaligned type to straddle two pages.
            for (int split = 1; split <= 3; split++)
            {
                int bytes = 65536 - split - Header().Length - Variable.Length - 16;
                await RejectOrder([.. Header(), .. Variable, .. Words(7, 900, 1, bytes), .. new byte[bytes]],
                    next, offending, 7);
            }
        }
    }

    [Fact]
    public async Task AssociationsMustImmediatelyFollowExactlyOneLabelRecord()
    {
        byte[] prefix = [.. Header(), .. Variable];
        byte[] association = Words(4, 1, 1);
        await RejectOrder(prefix, association, 4, 1);
        await RejectOrder([.. prefix, .. Labels], association, 4, 1);
        foreach (int type in new[] { 2, 3, 6, 7, 999 })
            await RejectOrder([.. prefix, .. Words(3, 0)], Words(type), type, 1);
        byte[] padded = LabeledVariable(65536 - Header().Length - 8);
        await RejectOrder([.. Header(), .. padded, .. Words(3, 0)], Document, 6, 3);
    }

    private static async Task RejectOrder(byte[] prefix, byte[] next, int offending, int cap)
    {
        using var input = new ShortInput([.. prefix, .. next, .. Utf8, .. End], cap);
        using var output = new ObservedOutput();
        var error = await Assert.ThrowsAsync<SavToZsavException>(() => SavToZsavConverter.ConvertAsync(input, output));
        Assert.Equal(SavToZsavError.InvalidDictionary, error.Code);
        Assert.Equal(offending, error.RecordType);
        Assert.Equal(prefix.Length, error.ByteOffset);
        Assert.Equal(prefix.Length + 4, input.Consumed);
        Assert.Equal(0, output.Operations);
        Assert.Equal(0, output.Length);
        Assert.True(input.CanRead && output.CanWrite);
    }

    [Theory]
    [InlineData(false, false)]
    [InlineData(false, true)]
    [InlineData(true, false)]
    [InlineData(true, true)]
    public async Task PreservesOrderedRepeatedAndOptionalGroups(bool labels, bool documents)
    {
        byte[] pairs = labels ? [.. Labels, .. Words(3, 0, 4, 1, 2)] : [];
        byte[] docs = documents ? [.. Document, .. Words(6, 0)] : [];
        byte[] opaque = [.. Words(7, 900, 1, 8), .. End];
        byte[] padded = LabeledVariable(65536 - Header().Length - Variable.Length);
        foreach (byte[] declarations in new byte[][] { [.. Machine, .. opaque, .. Utf8], [.. Utf8, .. opaque, .. Machine] })
        {
            byte[] file = [.. Header(), .. Variable, .. padded, .. pairs, .. docs, .. declarations, .. End];
            using var input = new ShortInput(file, 1);
            using var output = new ObservedOutput();
            var result = await SavToZsavConverter.ConvertAsync(input, output, new() { MaxDictionaryBytes = file.Length });
            Assert.Equal(file.Length + 48, result.OutputBytes);
            Assert.Equal(file[176..], output.ToArray()[176..file.Length]);
            Assert.True(input.CanRead && output.CanWrite);
        }
    }

    [Theory]
    [InlineData(0, 1)]
    [InlineData(19, 1)]
    [InlineData(Block - 1, 65536)]
    [InlineData(Block, 65536)]
    [InlineData(Block + 1, 17)]
    [InlineData(2 * Block, 65536)]
    public async Task RestoresEveryByteAndOffsets(int size, int shortRead)
    {
        var raw = new byte[size];
        new Random(22).NextBytes(raw);
        byte[] prefix = Prefix();
        byte[] original = [.. prefix, .. raw];
        using var input = new ShortInput(original, shortRead);
        using var output = new ObservedOutput();
        var result = await SavToZsavConverter.ConvertAsync(input, output);
        Assert.Equal(original.Length, result.InputBytes);
        Assert.Equal(output.Length, result.OutputBytes);
        Assert.Equal(output.Length, output.Position);
        Assert.Equal(1, output.Flushes);
        Assert.True(input.CanRead && output.CanWrite);
        Assert.Equal((size + Block - 1) / Block, result.BlockCount);
        Assert.InRange(input.LargestRead, 1, 65536);
        Assert.InRange(output.LargestWrite, 1, 65536);

        byte[] zsav = output.ToArray();
        int dict = prefix.Length;
        long Long(int at) => BinaryPrimitives.ReadInt64LittleEndian(zsav.AsSpan(at));
        int Int(int at) => BinaryPrimitives.ReadInt32LittleEndian(zsav.AsSpan(at));
        Assert.Equal("$FL3"u8.ToArray(), zsav[..4]);
        Assert.Equal(2, Int(72));
        Assert.Equal(dict, Long(dict));
        int trailer = checked((int)Long(dict + 8));
        Assert.Equal(zsav.Length - trailer, Long(dict + 16));
        Assert.Equal(-100, Long(trailer));
        Assert.Equal(0, Long(trailer + 8));
        Assert.Equal(Block, Int(trailer + 16));
        Assert.Equal(result.BlockCount, Int(trailer + 20));
        using var restored = new MemoryStream();
        zsav[3] = (byte)'2';
        BinaryPrimitives.WriteInt32LittleEndian(zsav.AsSpan(72), 1);
        restored.Write(zsav, 0, dict);
        int packed = dict + 24;
        for (int i = 0; i < result.BlockCount; i++)
        {
            int at = trailer + 24 * (i + 1);
            Assert.Equal(restored.Length, Long(at));
            Assert.Equal(packed, Long(at + 8));
            int rawSize = Int(at + 16), packedSize = Int(at + 20);
            long before = restored.Length;
            using var segment = new MemoryStream(zsav, packed, packedSize);
            using var zlib = new ZLibStream(segment, CompressionMode.Decompress);
            zlib.CopyTo(restored);
            Assert.Equal(Math.Min(Block, original.Length - before), rawSize);
            Assert.Equal(rawSize, restored.Length - before);
            packed += packedSize;
        }
        Assert.Equal(trailer, packed);
        Assert.Equal(original, restored.ToArray());
    }

    [Fact]
    public async Task EnforcesLimitsAtExactBoundaries()
    {
        byte[] prefix = Prefix(), data = [.. prefix, .. new byte[80]];
        async Task Fail(byte[] file, SavToZsavOptions limits, string name, bool preflight)
        {
            using var input = new ShortInput(file, 17);
            using var output = new ObservedOutput();
            var error = await Assert.ThrowsAsync<SavToZsavException>(() => SavToZsavConverter.ConvertAsync(input, output, limits));
            Assert.Equal(SavToZsavError.LimitExceeded, error.Code);
            Assert.Equal(name, error.LimitName);
            Assert.Equal(preflight, output.Length == 0);
            Assert.InRange(output.Length, 0, limits.MaxOutputBytes);
            Assert.InRange(input.Consumed, 0, limits.MaxInputBytes + 1);
            Assert.Equal(0, output.Flushes);
        }
        using var probe = new MemoryStream();
        var success = await SavToZsavConverter.ConvertAsync(new MemoryStream(data), probe);
        var exact = new SavToZsavOptions
        {
            MaxDictionaryBytes = prefix.Length,
            MaxInputBytes = data.Length,
            MaxOutputBytes = success.OutputBytes,
            MaxBlocks = 1
        };
        using var target = new MemoryStream();
        await SavToZsavConverter.ConvertAsync(new ShortInput(data, 1), target, exact);
        await Fail(data, new() { MaxDictionaryBytes = prefix.Length - 1 }, "MaxDictionaryBytes", true);
        await Fail(data, new() { MaxInputBytes = prefix.Length - 1 }, "MaxInputBytes", true);
        await Fail(data, new() { MaxInputBytes = prefix.Length }, "MaxInputBytes", false);
        await Fail(data, new() { MaxInputBytes = data.Length - 1 }, "MaxInputBytes", false);
        await Fail(data, new() { MaxOutputBytes = prefix.Length + 47 }, "MaxOutputBytes", true);
        await Fail(data, new() { MaxOutputBytes = success.OutputBytes - 1 }, "MaxOutputBytes", false);
        byte[] large = [.. prefix, .. new byte[Block + 1]];
        await Fail(large, new() { MaxBlocks = 1 }, "MaxBlocks", false);
        new Random(18).NextBytes(large.AsSpan(prefix.Length));
        await Fail(large, new() { MaxOutputBytes = prefix.Length + 48 }, "MaxOutputBytes", false);
    }

    [Fact]
    public async Task FailureAndCancellationAtEveryDestinationOperation()
    {
        byte[] file = [.. Prefix(), .. new byte[40]];
        using var reference = new ObservedOutput();
        await SavToZsavConverter.ConvertAsync(new MemoryStream(file), reference);
        foreach (bool cancel in new[] { false, true })
            for (int stop = 1; stop <= reference.Operations; stop++)
            {
                using var source = new CancellationTokenSource();
                using var input = new MemoryStream(file);
                using var output = new ObservedOutput();
                var expected = new IOException("Synthetic I/O failure");
                output.BeforeOperation = () =>
                {
                    if (output.Operations != stop) return;
                    if (!cancel) throw expected;
                    source.Cancel();
                };
                Task Convert() => SavToZsavConverter.ConvertAsync(input, output, cancellationToken: source.Token);
                if (cancel)
                    Assert.Equal(source.Token, (await Assert.ThrowsAnyAsync<OperationCanceledException>(Convert)).CancellationToken);
                else
                    Assert.Same(expected, await Assert.ThrowsAsync<IOException>(Convert));
                Assert.True(input.CanRead && output.CanWrite);
                if (stop > 1) Assert.True(output.Length > 0);
            }
    }

    [Theory]
    [InlineData("linked")]
    [InlineData("tokenless")]
    [InlineData("caller")]
    [InlineData("timeout")]
    public async Task StreamCancellationsRetainTheirOrigin(string kind)
    {
        byte[] file = [.. Prefix(), .. new byte[40]];
        // Three reads (header, dictionary, payload), then every observable destination
        // operation including patch seeks, header write and final flush.
        using var reference = new ObservedOutput();
        await SavToZsavConverter.ConvertAsync(new MemoryStream(file), reference);
        foreach (int phase in Enumerable.Range(-3, 3 + reference.Operations))
        {
            using var caller = new CancellationTokenSource();
            using var linked = CancellationTokenSource.CreateLinkedTokenSource(caller.Token);
            var streamError = new OperationCanceledException(kind switch
            {
                "caller" => caller.Token,
                "tokenless" => CancellationToken.None,
                _ => linked.Token
            });
            void Stop()
            {
                if (kind == "timeout") linked.Cancel();
                else caller.Cancel();
                throw streamError;
            }
            using var input = new InterruptibleInput(file);
            using var output = new ObservedOutput();
            long stopRead = phase switch { -3 => 0, -2 => 176, -1 => Prefix().Length, _ => -1 };
            input.BeforeRead = () => { if (input.Position == stopRead) Stop(); };
            output.BeforeOperation = () => { if (output.Operations == phase + 1) Stop(); };
            var error = await Assert.ThrowsAnyAsync<OperationCanceledException>(() =>
                SavToZsavConverter.ConvertAsync(input, output, cancellationToken: caller.Token));
            if (kind == "timeout") Assert.Same(streamError, error);
            else Assert.Equal(caller.Token, error.CancellationToken);
            Assert.True(input.CanRead && output.CanWrite);
            Assert.Equal(phase is -3 or -2 or 0, output.Length == 0);
        }
    }

    [Fact]
    public async Task CallerCancelsAnAlreadyPendingLinkedRead()
    {
        using var caller = new CancellationTokenSource();
        using var input = new PendingInput();
        using var output = new MemoryStream();
        var task = SavToZsavConverter.ConvertAsync(input, output, cancellationToken: caller.Token);
        await input.Started.Task.WaitAsync(TimeSpan.FromSeconds(5));
        caller.Cancel();
        var error = await Assert.ThrowsAnyAsync<OperationCanceledException>(() => task.WaitAsync(TimeSpan.FromSeconds(5)));
        Assert.Equal(caller.Token, error.CancellationToken);
        Assert.Equal(0, output.Length);
        Assert.True(input.CanRead && output.CanWrite);
    }

    private sealed class InterruptibleInput(byte[] bytes) : MemoryStream(bytes)
    {
        public Action? BeforeRead { get; set; }
        public override ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            BeforeRead?.Invoke();
            return base.ReadAsync(buffer, token);
        }
    }

    private sealed class PendingInput : MemoryStream
    {
        internal TaskCompletionSource Started { get; } = new(TaskCreationOptions.RunContinuationsAsynchronously);
        public override async ValueTask<int> ReadAsync(Memory<byte> buffer, CancellationToken token = default)
        {
            using var linked = CancellationTokenSource.CreateLinkedTokenSource(token);
            Started.SetResult();
            await Task.Delay(Timeout.InfiniteTimeSpan, linked.Token);
            return 0;
        }
    }

    [Fact]
    public async Task InputFailuresPropagateInPreflightAndPayload()
    {
        byte[] data = [.. Prefix(), .. new byte[12]];
        foreach (int offset in new[] { 0, 176, Prefix().Length, Prefix().Length + 1 })
        {
            using var input = new ShortInput(data, 1) { FailAt = offset };
            using var output = new ObservedOutput();
            await Assert.ThrowsAsync<IOException>(() => SavToZsavConverter.ConvertAsync(input, output));
            Assert.Equal(offset < Prefix().Length, output.Length == 0);
            Assert.True(input.CanRead && output.CanWrite);
        }
    }

    [Fact]
    public async Task ValidatesOptionsAndCapabilitiesBeforeMutation()
    {
        using var input = new MemoryStream(Prefix());
        using var output = new ObservedOutput();
        foreach (long sign in new[] { -1L, 0L, 1L })
        {
            int IntValue(int max) => sign > 0 ? max + 1 : (int)sign;
            long LongValue(long max) => sign > 0 ? max + 1 : sign;
            foreach (var bad in new SavToZsavOptions[] {
                new() { MaxDictionaryBytes = IntValue(16_777_216) }, new() { MaxBlocks = IntValue(16_384) },
                new() { MaxInputBytes = LongValue(68_719_476_736) }, new() { MaxOutputBytes = LongValue(75_161_927_680) } })
                await Assert.ThrowsAsync<ArgumentOutOfRangeException>(() => SavToZsavConverter.ConvertAsync(input, output, bad));
        }
        await Assert.ThrowsAsync<ArgumentNullException>(() => SavToZsavConverter.ConvertAsync(null!, output));
        await Assert.ThrowsAsync<ArgumentNullException>(() => SavToZsavConverter.ConvertAsync(input, null!));
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, input));
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(output, input));
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, new MemoryStream([], false)));
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, new NonseekableOutput()));
        input.Position = 1;
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, output));
        input.Position = 0;
        using var positioned = new MemoryStream { Position = 1 };
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, positioned));
        using var nonempty = new MemoryStream([42]);
        await Assert.ThrowsAsync<ArgumentException>(() => SavToZsavConverter.ConvertAsync(input, nonempty));
        Assert.Equal(42, nonempty.ToArray()[0]);
        foreach (bool failLength in new[] { true, false })
            await Assert.ThrowsAsync<IOException>(() => SavToZsavConverter.ConvertAsync(input, new BrokenProperties(failLength)));
        await Assert.ThrowsAnyAsync<OperationCanceledException>(() =>
            SavToZsavConverter.ConvertAsync(input, output, cancellationToken: new CancellationToken(true)));
        Assert.Equal(0, input.Position);
        Assert.Equal(0, output.Length);
    }

    private sealed class ShortInput(byte[] data, int cap) : MemoryStream
    {
        public override bool CanSeek => false;
        public override long Position { get => throw new NotSupportedException(); set => throw new NotSupportedException(); }
        public long Consumed { get; private set; }
        public int LargestRead { get; private set; }
        public int? FailAt { get; init; }
        public override ValueTask<int> ReadAsync(Memory<byte> memory, CancellationToken token = default)
        {
            if (Consumed == FailAt) throw new IOException();
            token.ThrowIfCancellationRequested();
            LargestRead = Math.Max(memory.Length, LargestRead);
            int count = Math.Min(Math.Min(memory.Length, cap), data.Length - (int)Consumed);
            data.AsMemory((int)Consumed, count).CopyTo(memory);
            Consumed += count;
            return ValueTask.FromResult(count);
        }
    }

    private sealed class NonseekableOutput : MemoryStream { public override bool CanSeek => false; }
    private sealed class BrokenProperties(bool length) : MemoryStream
    {
        public override long Length => length ? throw new IOException() : 0;
        public override long Position { get => throw new IOException(); set => throw new NotSupportedException(); }
    }

    private sealed class ObservedOutput : MemoryStream
    {
        public override bool CanRead => false;
        public override long Position
        {
            get => base.Position;
            set { Observe(); base.Position = value; }
        }
        public Action? BeforeOperation { get; set; }
        public int Operations { get; private set; }
        public int Flushes { get; private set; }
        public int LargestWrite { get; private set; }
        private void Observe() { Operations++; BeforeOperation?.Invoke(); }
        public override ValueTask WriteAsync(ReadOnlyMemory<byte> buffer, CancellationToken token = default)
        {
            Observe();
            LargestWrite = Math.Max(LargestWrite, buffer.Length);
            return base.WriteAsync(buffer, token);
        }
        public override Task FlushAsync(CancellationToken token)
        {
            Observe();
            Flushes++;
            return base.FlushAsync(token);
        }
    }
}
