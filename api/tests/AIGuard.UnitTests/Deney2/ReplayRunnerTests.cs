using System.Text.Json;
using AIGuard.Deney2Replay;
using AIGuard.Domain.Enums;

namespace AIGuard.UnitTests.Deney2;

/// <summary>
/// Deney 2 tekrar oynatma aracı (D7, K-61): ölçüm dosyası, gerçek CameraMonitor kurallarından geçip etiket biçiminde
/// CSV oluyor. Ortak sentetik örnek (vision/tests/deney2_ornek) Python tarafının testinde de kullanılıyor: iki dilin
/// dosya biçimi sözleşmesi.
/// </summary>
public class ReplayRunnerTests
{
    private const string Session = "P01_senaryolu_A";

    private static string ExampleDir()
    {
        for (var dir = new DirectoryInfo(AppContext.BaseDirectory); dir is not null; dir = dir.Parent)
        {
            var candidate = Path.Combine(dir.FullName, "vision", "tests", "deney2_ornek");
            if (Directory.Exists(candidate))
            {
                return candidate;
            }
        }

        throw new DirectoryNotFoundException("vision/tests/deney2_ornek bulunamadı");
    }

    // JsonSerializer sayıları kültürden bağımsız yazar (Türkçe bölge ayarında "1,5" olmasın).
    private static string Json(object value) => JsonSerializer.Serialize(value);

    private static string Header(double duration = 40) =>
        Json(new { kind = "header", version = 1, sessionId = Session, durationSec = duration });

    private static string Frame(double t, int faces = 1, bool gaze = false, bool phone = false) => Json(new
    {
        kind = "frame",
        t,
        status = "ok",
        faceCount = faces,
        yaw = faces == 0 ? (double?)null : gaze ? 45 : 1,
        pitch = faces == 0 ? (double?)null : 0,
        gazeAway = faces == 0 ? (bool?)null : gaze,
        phone = new { detected = phone, confidence = phone ? 0.9 : 0.1 },
    });

    private static string Audio(double t, bool speech = false) => Json(new
    {
        kind = "audio",
        t,
        status = "ok",
        speech,
        prob = speech ? 0.9 : 0.05,
        speechSec = speech ? 0.8 : 0,
        durationSec = 1.0,
    });

    private static Task<ReplayResult> Run(params string[] lines) =>
        ReplayRunner.RunAsync(MeasurementFile.Parse([Header(), .. lines, """{"kind":"end"}"""], "test.jsonl"));

    [Fact]
    public async Task Shared_example_produces_the_expected_system_csv()
    {
        var dir = ExampleDir();
        var result = await ReplayRunner.RunAsync(MeasurementFile.Read(Path.Combine(dir, "olcum.jsonl")));

        var expected = File.ReadAllText(Path.Combine(dir, "sistem.csv")).ReplaceLineEndings("\n");
        Assert.Equal(expected, ReplayRunner.ToCsv(result));
        Assert.Empty(result.Other);
    }

    [Fact]
    public async Task Phone_is_checked_every_three_seconds_like_the_api()
    {
        // Telefon yalnızca 2. ve 3. sn'de görünüyor; kontroller 1. ve 4. sn'de: olay yok.
        var missed = await Run(Frame(1), Frame(2, phone: true), Frame(3, phone: true), Frame(4), Frame(5));
        Assert.Empty(missed.Events);

        var caught = await Run(Frame(1), Frame(2), Frame(3), Frame(4, phone: true), Frame(5));
        Assert.Equal([new ReplayEvent(EventType.PHONE, 4, 4)], caught.Events);
    }

    [Fact]
    public async Task Speech_needs_two_chunks_and_starts_at_the_first_chunk_start()
    {
        var single = await Run(Audio(1, speech: true), Audio(2), Audio(3));
        Assert.Empty(single.Events);

        var pair = await Run(Audio(1), Audio(2, speech: true), Audio(3, speech: true), Audio(4));
        Assert.Equal([new ReplayEvent(EventType.SPEECH, 1, 3)], pair.Events);
    }

    [Fact]
    public async Task Open_episodes_are_closed_at_the_end_of_the_recording()
    {
        var result = await Run(Frame(1, gaze: true), Frame(2, gaze: true), Frame(3, gaze: true), Frame(4, gaze: true),
            Frame(5, gaze: true), Audio(5, speech: true), Audio(6, speech: true));

        Assert.Equal(
            [new ReplayEvent(EventType.GAZE_AWAY, 1, 5), new ReplayEvent(EventType.SPEECH, 4, 6)],
            result.Events);
    }

    [Fact]
    public async Task Csv_has_the_label_header_and_invariant_numbers()
    {
        var result = await Run(Frame(1.5, faces: 2), Frame(2.5));

        Assert.Equal("session_id,event_type,start_sec,end_sec\nP01_senaryolu_A,MULTIPLE_FACES,1.5,1.5\n", ReplayRunner.ToCsv(result));
    }

    [Theory]
    [InlineData(false)]
    [InlineData(true)]
    public void Incomplete_or_headless_files_are_rejected(bool headless)
    {
        string[] lines = headless ? [Frame(1), """{"kind":"end"}"""] : [Header(), Frame(1)];
        Assert.Throws<InvalidDataException>(() => MeasurementFile.Parse(lines, "x.jsonl"));
    }

    [Theory]
    [InlineData("""{"kind":"frame","t":1,"status":"ok","faceCount":1,"yaw":1,"pitch":0,"gazeAway":false}""", "phone")]
    [InlineData("""{"kind":"frame","t":1,"status":"ok","faceCount":1,"yaw":1,"pitch":null,"gazeAway":false,"phone":{"detected":false,"confidence":0}}""", "birlikte")]
    [InlineData("""{"kind":"audio","t":1,"status":"ok","speech":true,"prob":0.9,"speechSec":0.5,"durationSec":12}""", "durationSec")]
    [InlineData("""{"kind":"frame","t":1,"status":"bozuk"}""", "durum")]
    [InlineData("""{"kind":"kare","t":1}""", "bilinmeyen")]
    [InlineData("{bozuk json", "JSON")]
    public void Invalid_lines_are_rejected_with_the_line_number(string line, string message)
    {
        var e = Assert.Throws<InvalidDataException>(() => MeasurementFile.Parse([Header(), line, """{"kind":"end"}"""], "x.jsonl"));
        Assert.Contains("satır 2", e.Message);
        Assert.Contains(message, e.Message);
    }

    [Fact]
    public void Times_must_increase_per_stream()
    {
        var e = Assert.Throws<InvalidDataException>(() =>
            MeasurementFile.Parse([Header(), Frame(2), Frame(1), """{"kind":"end"}"""], "x.jsonl"));
        Assert.Contains("artan", e.Message);
    }

    [Fact]
    public void Session_id_must_be_a_participant_code()
    {
        var e = Assert.Throws<InvalidDataException>(() => MeasurementFile.Parse(
            ["""{"kind":"header","version":1,"sessionId":"Ayse_temiz","durationSec":300}""", """{"kind":"end"}"""], "x.jsonl"));
        Assert.Contains("session_id", e.Message);
    }
}
