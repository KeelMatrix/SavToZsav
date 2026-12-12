using static KeelMatrix.SavToZsav.Tests.FileCases;
using static KeelMatrix.SavToZsav.SavToZsavError;

namespace KeelMatrix.SavToZsav.Tests;

public class DictionaryTests
{
    private static async Task Reject(byte[] data, SavToZsavError code)
    {
        using var output = new MemoryStream();
        using var input = new MemoryStream(data);
        var error = await Assert.ThrowsAsync<SavToZsavException>(() => SavToZsavConverter.ConvertAsync(input, output));
        Assert.Equal(code, error.Code);
        Assert.Equal(0, output.Length);
        Assert.True(input.CanRead && output.CanWrite);
        Assert.DoesNotContain("respondent", error.Message);
        Assert.InRange(error.ByteOffset, 0, data.Length);
    }

    [Fact]
    public async Task RejectsEveryTruncatedDictionaryPrefix()
    {
        byte[] data = [.. Header(), .. Variable, .. Words(3, 0, 4, 1, 1, 6, 1), .. new byte[80], .. Machine, .. Utf8, .. End];
        for (int length = 0; length < data.Length; length++)
            await Reject(data[..length], TruncatedInput);
    }

    public static TheoryData<byte[], SavToZsavError> BadRecords => new()
    {
        { [], UnsupportedFormat },
        { [.. Machine, .. Machine], InvalidDictionary },
        { [.. Utf8, .. Utf8], InvalidDictionary },
        { [.. Utf8, .. Words(7,3,4,8,0,0,0,0,1,1,2,1252)], UnsupportedFormat },
        { [.. Words(7,20,1,6), .. "UTF-8 "u8], UnsupportedFormat },
        { [.. Words(7,20,1,10), .. "respondent"u8], UnsupportedFormat },
        { Words(7,3,1,32), InvalidDictionary },
        { Words(7,3,4,8,0,0,0,0,2,1,2,65001), UnsupportedFormat },
        { Words(7,3,4,8,0,0,0,0,1,0,2,65001), UnsupportedFormat },
        { Words(7,3,4,8,0,0,0,0,1,1,1,65001), UnsupportedFormat },
        { Words(7,10,0,1), InvalidDictionary },
        { Words(7,42,2,-1), InvalidDictionary },
        { Words(7,42,int.MaxValue,int.MaxValue), InvalidDictionary },
        { Words(2,-2,0,0,0,0,0,0), InvalidDictionary },
        { Words(2,256,0,0,0,0,0,0), InvalidDictionary },
        { Words(2,0,2,0,0,0,0,0), InvalidDictionary },
        { Words(2,0,1,0,0,0,0,0,-1), InvalidDictionary },
        { Words(2,0,1,0,0,0,0,0,int.MaxValue), InvalidDictionary },
        { Words(2,0,0,-1,0,0,0,0), InvalidDictionary },
        { Words(3,-1), InvalidDictionary },
        { Words(3,int.MaxValue), InvalidDictionary },
        { Words(3,0,6,0), InvalidDictionary },
        { Words(3,0,4,1,0), InvalidDictionary },
        { Words(3,0,4,1,2), InvalidDictionary },
        { Words(3,0,4,-1), InvalidDictionary },
        { Words(4,0), InvalidDictionary },
        { Words(6,-1), InvalidDictionary },
        { Words(6,int.MaxValue), InvalidDictionary },
        { Words(999,1), InvalidDictionary },
        { Words(11), InvalidDictionary }
    };

    [Theory, MemberData(nameof(BadRecords))]
    public async Task RejectsMalformedOrUnsupportedRecords(byte[] records, SavToZsavError code) =>
        await Reject([.. Header(), .. Variable, .. records, .. End], code);

    [Fact]
    public async Task RejectsMissingVariableAndUnsupportedHeaders()
    {
        await Reject([.. Header(), .. Utf8, .. End], InvalidDictionary);
        foreach (var (offset, bytes, code) in new (int, byte[], SavToZsavError)[]
        {
            (0, "JUNK"u8.ToArray(), InvalidHeader), (0, "$FL3"u8.ToArray(), UnsupportedFormat),
            (64, new byte[]{0,0,0,2}, UnsupportedFormat), (72, Words(0), UnsupportedFormat),
            (72, Words(2), UnsupportedFormat), (84, new byte[8], UnsupportedFormat)
        })
        {
            byte[] input = Prefix();
            bytes.CopyTo(input, offset);
            await Reject(input, code);
        }
    }

    [Fact]
    public async Task AcceptsBothEncodingFormsAndAllParsedFieldWidths()
    {
        foreach (byte[] declaration in new byte[][] { Utf8, Machine, [.. Machine, .. Utf8], [.. Utf8, .. Machine] })
            foreach (int n in new[] { 0, 1, 2, 3, -2, -3 })
                foreach (int len in new[] { 0, 1, 3, 4, 7, 8, 255 })
                {
                    byte[] fields = [.. Words(2,255,1,n,0,0,0,0,len), .. new byte[(len+3)&~3],
                .. new byte[8*Math.Abs(n)], .. Words(2,-1,0,0,0,0,0,0), .. Words(3,1), .. new byte[8],
                (byte)len, .. new byte[((len+8)&~7)-1], .. Words(4,1,1,6,1), .. new byte[80], .. Words(7,120,9,0)];
                    byte[] file = [.. Header(), .. fields, .. declaration, .. End];
                    using var dest = new MemoryStream();
                    var result = await SavToZsavConverter.ConvertAsync(new MemoryStream(file), dest);
                    Assert.Equal(file.Length + 48, result.OutputBytes);
                }
    }
}
