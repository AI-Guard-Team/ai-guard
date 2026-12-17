// Deney 2 analizi (D7, K-61): ölçüm dosyalarını API'nin olay kurallarından geçirip sistem çıktısı CSV'si yazar.
//
//   dotnet run --project api/tools/AIGuard.Deney2Replay -c Release -- <olcum.jsonl> <sistem.csv> [<olcum.jsonl> <sistem.csv> ...]
//
// Normalde vision/deney2/analyze.py çağırır. Her oturum için stdout'a bir JSON satırı yazar (oturum, olay sayıları,
// diğer türler). Dosyalar şifreli diskte kalır; araç yalnızca verilen yollara yazar ve var olan sistem çıktısının
// üzerine yazar (türetilmiş dosya, her çalıştırmada yeniden üretilir).
using System.Text;
using System.Text.Json;
using AIGuard.Deney2Replay;

if (args.Length == 0 || args.Length % 2 != 0)
{
    Console.Error.WriteLine("Kullanım: AIGuard.Deney2Replay <olcum.jsonl> <sistem.csv> [<olcum.jsonl> <sistem.csv> ...]");
    return 2;
}

var failed = false;
for (var i = 0; i < args.Length; i += 2)
{
    var (input, output) = (args[i], args[i + 1]);
    try
    {
        var result = await ReplayRunner.RunAsync(MeasurementFile.Read(input));
        var temp = output + ".tmp";
        await File.WriteAllTextAsync(temp, ReplayRunner.ToCsv(result), new UTF8Encoding(false));
        File.Move(temp, output, overwrite: true);
        Console.WriteLine(JsonSerializer.Serialize(new
        {
            sessionId = result.SessionId,
            output,
            events = result.Events.GroupBy(e => e.Type.ToString()).ToDictionary(g => g.Key, g => g.Count()),
            other = result.Other,
        }));
    }
    catch (Exception e) when (e is IOException or InvalidDataException or UnauthorizedAccessException)
    {
        Console.Error.WriteLine($"HATA: {e.Message}");
        failed = true;
    }
}

return failed ? 1 : 0;
