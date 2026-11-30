using Curiosity.SPSS.DataReader;
using Curiosity.SPSS.SpssDataset;

foreach (int rows in new[] { 0, 1, 100_000 })
{
    var columns = new List<Variable>
    {
        new("response_code") { Type = DataType.Numeric, Label = "Response", Width = 8,
            PrintFormat = new(FormatType.F, 8, 0), WriteFormat = new(FormatType.F, 8, 0),
            ValueLabels = new Dictionary<double, string>() { [1] = "Yes", [2] = "No" } },
        new("survey_response_text") { Type = DataType.Text, Label = "Ответ", TextWidth = 64,
            Width = 64, PrintFormat = new(FormatType.A, 64, 0), WriteFormat = new(FormatType.A, 64, 0) }
    };
    using var stream = File.Create(Path.Combine(args[0], $"curiosity-{rows}.sav"));
    using var writer = new SpssWriter(stream, columns, [], new SpssOptions());
    for (int i = 0; i < rows; i++)
    {
        var row = writer.CreateRecord();
        row[0] = 1d + (i % 2);
        row[1] = $"Ответ {i:D6} alphabetic synthetic survey text 123456789";
        writer.WriteRecord(row);
    }
    writer.EndFile();
}
