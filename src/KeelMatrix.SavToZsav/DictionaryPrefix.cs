using System.Buffers.Binary;
using System.Security.Cryptography;

namespace KeelMatrix.SavToZsav;

// Stage exactly the requested fields. Fixed-size pages never relocate earlier data and
// permit small files to avoid paying the maximum dictionary allocation.
internal sealed class DictionaryPrefix(Stream input, SavToZsavOptions limits, CancellationToken token) : IDisposable
{
    private const int PageSize = 64 * 1024;
    private readonly List<byte[]> pages = [];
    private int? record;
    private int recordStart;
    private int variables;
    private bool machineInfo;
    private bool encoding;

    internal int Length { get; private set; }

    internal async Task ReadAsync()
    {
        await TakeAsync(176).ConfigureAwait(false);
        var header = pages[0];
        if (!header.AsSpan(0, 4).SequenceEqual("$FL2"u8))
            throw new SavToZsavException(header.AsSpan(0, 4).SequenceEqual("$FL3"u8) ||
                header.AsSpan(8, 9).SequenceEqual("ENCRYPTED"u8) ? SavToZsavError.UnsupportedFormat : SavToZsavError.InvalidHeader, 0);
        if (IntAt(64) != 2) throw Unsupported(64);
        if (IntAt(72) != 1) throw Unsupported(72);
        if (BinaryPrimitives.ReadDoubleLittleEndian(header.AsSpan(84)) != 100.0) throw Unsupported(84);

        // Top-level types are ordered 2, 3, 6, 7, 999. Each 3 consumes its own 4.
        int previousGroup = 0;
        while (true)
        {
            record = null;
            recordStart = Length;
            int group = await NextIntAsync().ConfigureAwait(false);
            record = group;
            if (group < previousGroup) throw Invalid();
            previousGroup = group;
            switch (group)
            {
                case 2:
                    await VariableAsync().ConfigureAwait(false);
                    variables++;
                    break;
                case 3:
                    await LabelsAsync().ConfigureAwait(false);
                    break;
                case 6:
                    await TakeAsync(80L * await NonnegativeAsync().ConfigureAwait(false)).ConfigureAwait(false);
                    break;
                case 7:
                    await ExtensionAsync().ConfigureAwait(false);
                    break;
                case 999:
                    if (await NextIntAsync().ConfigureAwait(false) != 0 || variables == 0) throw Invalid();
                    if (!machineInfo && !encoding) throw Unsupported(recordStart);
                    header[3] = (byte)'3';
                    BinaryPrimitives.WriteInt32LittleEndian(header.AsSpan(72), 2);
                    return;
                default:
                    throw Invalid();
            }
        }
    }

    private async ValueTask VariableAsync()
    {
        int fields = await TakeAsync(28).ConfigureAwait(false);
        int type = IntAt(fields), label = IntAt(fields + 4), missing = IntAt(fields + 8);
        if (type is < -1 or > 255 || label is not (0 or 1) || missing is not (0 or 1 or 2 or 3 or -2 or -3))
            throw Invalid();
        if (label == 1)
        {
            long size = await NonnegativeAsync().ConfigureAwait(false);
            await TakeAsync((size + 3) & ~3L).ConfigureAwait(false);
        }
        await TakeAsync(Math.Abs(missing) * 8).ConfigureAwait(false);
    }

    private async ValueTask LabelsAsync()
    {
        int count = await NonnegativeAsync().ConfigureAwait(false);
        CheckLength(16L * count);
        for (int i = 0; i < count; i++)
        {
            int pos = await TakeAsync(9).ConfigureAwait(false);
            int labelBytes = ByteAt(pos + 8);
            await TakeAsync(((labelBytes + 8) & ~7) - 1).ConfigureAwait(false);
        }

        recordStart = Length;
        record = await NextIntAsync().ConfigureAwait(false);
        if (record != 4) throw Invalid();
        int associations = await NonnegativeAsync().ConfigureAwait(false);
        if (associations == 0 || associations > variables) throw Invalid();
        CheckLength(4L * associations);
        for (int i = 0; i < associations; i++)
        {
            int index = await NextIntAsync().ConfigureAwait(false);
            if (index <= 0 || index > variables) throw Invalid();
        }
    }

    private async ValueTask ExtensionAsync()
    {
        int subtype = await NextIntAsync().ConfigureAwait(false);
        int size = await NextIntAsync().ConfigureAwait(false);
        int count = await NonnegativeAsync().ConfigureAwait(false);
        if (size <= 0) throw Invalid();
        if (subtype == 3 && (machineInfo || size != 4 || count != 8)) throw Invalid();
        if (subtype == 20 && (encoding || size != 1)) throw Invalid();
        int start = await TakeAsync((long)size * count).ConfigureAwait(false);
        if (subtype == 3)
        {
            if (IntAt(start + 16) != 1 || IntAt(start + 20) != 1 || IntAt(start + 24) != 2 || IntAt(start + 28) != 65001)
                throw Unsupported(start);
            machineInfo = true;
        }
        if (subtype == 20)
        {
            if (count != 5 || (ByteAt(start) | 32) != 'u' || (ByteAt(start + 1) | 32) != 't' ||
                (ByteAt(start + 2) | 32) != 'f' || ByteAt(start + 3) != '-' || ByteAt(start + 4) != '8')
                throw Unsupported(start);
            encoding = true;
        }
    }

    private async ValueTask<int> NonnegativeAsync()
    {
        int value = await NextIntAsync().ConfigureAwait(false);
        return value >= 0 ? value : throw Invalid();
    }

    private async ValueTask<int> NextIntAsync() => IntAt(await TakeAsync(4).ConfigureAwait(false));

    private byte ByteAt(int offset) => pages[offset / PageSize][offset % PageSize];

    private int IntAt(int offset)
    {
        int within = offset % PageSize;
        if (within <= PageSize - 4) return BinaryPrimitives.ReadInt32LittleEndian(pages[offset / PageSize].AsSpan(within));
        return ByteAt(offset) | (ByteAt(offset + 1) << 8) | (ByteAt(offset + 2) << 16) | (ByteAt(offset + 3) << 24);
    }

    private void CheckLength(long bytes)
    {
        if (bytes > int.MaxValue) throw Invalid();
        if (bytes > limits.MaxDictionaryBytes - Length)
            throw new SavToZsavException(SavToZsavError.LimitExceeded, Length, record, nameof(limits.MaxDictionaryBytes));
        if (bytes > limits.MaxInputBytes - Length)
            throw new SavToZsavException(SavToZsavError.LimitExceeded, Length, record, nameof(limits.MaxInputBytes));
    }

    private async ValueTask<int> TakeAsync(long bytes)
    {
        token.ThrowIfCancellationRequested();
        CheckLength(bytes);
        int start = Length;
        while (bytes > 0)
        {
            token.ThrowIfCancellationRequested();
            int within = Length % PageSize;
            if (within == 0) pages.Add(new byte[Math.Min(PageSize, limits.MaxDictionaryBytes - Length)]);
            int slice = (int)Math.Min(bytes, PageSize - within);
            int read = await input.ReadAsync(pages[^1].AsMemory(within, slice), token).ConfigureAwait(false);
            if (read == 0) throw new SavToZsavException(SavToZsavError.TruncatedInput, Length, record);
            bytes -= read;
            Length += read;
        }
        return start;
    }

    internal async Task WriteAsync(Stream output)
    {
        int remaining = Length;
        foreach (var page in pages)
        {
            token.ThrowIfCancellationRequested();
            int count = Math.Min(remaining, page.Length);
            await output.WriteAsync(page.AsMemory(0, count), token).ConfigureAwait(false);
            remaining -= count;
        }
    }

    private SavToZsavException Invalid() => new(SavToZsavError.InvalidDictionary, recordStart, record);
    private SavToZsavException Unsupported(int at) => new(SavToZsavError.UnsupportedFormat, at, record);
    public void Dispose()
    {
        foreach (var page in pages) CryptographicOperations.ZeroMemory(page);
        pages.Clear();
    }
}
