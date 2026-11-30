using static KeelMatrix.SavToZsav.Tests.FileCases;

namespace KeelMatrix.SavToZsav.Tests;

public class PageBoundaryTests
{
    [Theory]
    [InlineData(-3)]
    [InlineData(-2)]
    [InlineData(-1)]
    [InlineData(0)]
    [InlineData(1)]
    public async Task ReadsLittleEndianFieldsAcrossDictionaryPages(int shift)
    {
        byte[] header = Header();
        int padding = 65536 + shift - header.Length - Variable.Length - 16;
        byte[] file = [.. header, .. Variable, .. Words(7, 900, 1, padding), .. new byte[padding],
            .. Machine, .. Utf8, .. End];
        using var output = new MemoryStream();
        await SavToZsavConverter.ConvertAsync(new MemoryStream(file), output, new() { MaxDictionaryBytes = file.Length });
        byte[] saved = output.ToArray();
        Assert.Equal(file.AsSpan(176).ToArray(), saved.AsSpan(176, file.Length - 176).ToArray());
        using var rejected = new MemoryStream();
        await Assert.ThrowsAsync<SavToZsavException>(() => SavToZsavConverter.ConvertAsync(
            new MemoryStream(file), rejected, new() { MaxDictionaryBytes = file.Length - 1 }));
        Assert.Equal(0, rejected.Length);
    }

    [Fact]
    public async Task RecognizesEncryptedWrapper()
    {
        byte[] header = new byte[176];
        "ENCRYPTEDSAV"u8.CopyTo(header.AsSpan(8));
        using var output = new MemoryStream();
        var error = await Assert.ThrowsAsync<SavToZsavException>(() =>
            SavToZsavConverter.ConvertAsync(new MemoryStream(header), output));
        Assert.Equal(SavToZsavError.UnsupportedFormat, error.Code);
        Assert.Equal(0, output.Length);
    }
}
