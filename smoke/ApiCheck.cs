using KeelMatrix.SavToZsav;

internal static class ApiCheck
{
    internal static async Task RunAsync()
    {
        using var input = new MemoryStream(new byte[176]);
        using var output = new MemoryStream();
        try
        {
            await SavToZsavConverter.ConvertAsync(input, output, new SavToZsavOptions { MaxBlocks = 1 });
            throw new InvalidOperationException("Missing header error.");
        }
        catch (SavToZsavException e) when (e.Code == SavToZsavError.InvalidHeader && e.ByteOffset == 0 &&
            e.RecordType is null && e.LimitName is null)
        { }
        input.Position = 0;
        using var cancellation = new CancellationTokenSource();
        cancellation.Cancel();
        try
        {
            await SavToZsavConverter.ConvertAsync(input, output, cancellationToken: cancellation.Token);
            throw new InvalidOperationException("Missing cancellation.");
        }
        catch (OperationCanceledException e) when (e.CancellationToken == cancellation.Token) { }
        if (!input.CanRead || !output.CanWrite || input.Position != 0 || output.Length != 0)
            throw new InvalidOperationException("Unexpected preflight mutation.");
    }
}
