using KeelMatrix.SavToZsav;

if (args is ["--files", var directory])
{
    var inputs = Directory.GetFiles(directory, "*.sav");
    if (inputs.Length == 0) throw new InvalidOperationException("No fixture files.");
    foreach (var file in inputs)
    {
        using var input = File.OpenRead(file);
        using var output = new FileStream(Path.ChangeExtension(file, ".zsav"), FileMode.Create);
        var result = await SavToZsavConverter.ConvertAsync(input, output);
        if (result.OutputBytes != output.Position || result.InputBytes != input.Length)
            throw new InvalidDataException("Incorrect conversion counts.");
    }
}
else
{
    await ApiCheck.RunAsync();
    await ResourceCheck.RunAsync(args.Contains("--full-cap", StringComparer.Ordinal));
}
Console.WriteLine($"Consumer passed on {System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription}.");
