using System.Buffers.Binary;

namespace KeelMatrix.SavToZsav.Tests;

internal static class FileCases
{
    internal static byte[] Header()
    {
        byte[] h = new byte[176];
        "$FL2"u8.CopyTo(h);
        BinaryPrimitives.WriteInt32LittleEndian(h.AsSpan(64), 2);
        BinaryPrimitives.WriteInt32LittleEndian(h.AsSpan(72), 1);
        BinaryPrimitives.WriteDoubleLittleEndian(h.AsSpan(84), 100);
        return h;
    }

    internal static byte[] Words(params int[] fields)
    {
        var bytes = new byte[fields.Length * 4];
        for (int i = 0; i < fields.Length; i++)
            BinaryPrimitives.WriteInt32LittleEndian(bytes.AsSpan(i * 4), fields[i]);
        return bytes;
    }

    internal static readonly byte[] Variable = Words(2, 0, 0, 0, 0, 0, 0, 0);
    internal static readonly byte[] Utf8 = [.. Words(7, 20, 1, 5), .. "uTf-8"u8];
    internal static readonly byte[] Machine = Words(7, 3, 4, 8, 1, 2, 3, 4, 1, 1, 2, 65001);
    internal static readonly byte[] End = Words(999, 0);
    internal static byte[] Prefix() => [.. Header(), .. Variable, .. Utf8, .. End];
}
