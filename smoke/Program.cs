using KeelMatrix.SavToZsav;

if (args is ["--files", var directory])
{
    await ApiCheck.RunAsync(File.ReadAllBytes(Path.Combine(directory, "readstat-1.sav")));
    var inputs = Directory.GetFiles(directory, "*.sav");
    if (inputs.Length == 0) throw new InvalidOperationException("No fixture files.");
    foreach (var file in inputs)
    {
        using var input = File.OpenRead(file);
        var target = Path.ChangeExtension(file, ".zsav");
        using var output = new FileStream(target, File.Exists(target) ? FileMode.Create : FileMode.CreateNew);
        var result = await SavToZsavConverter.ConvertAsync(input, output);
        if (result.OutputBytes != output.Length || output.Position != output.Length || result.InputBytes != input.Length ||
            !input.CanRead || !output.CanWrite)
            throw new InvalidDataException("Incorrect conversion counts.");
    }
}
else
{
    await ResourceCheck.RunAsync(args.Contains("--full-cap", StringComparer.Ordinal));
}
Console.WriteLine($"Consumer passed on {System.Runtime.InteropServices.RuntimeInformation.FrameworkDescription}.");
