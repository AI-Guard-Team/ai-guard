using System.Globalization;
using System.Text.Json;
using System.Text.RegularExpressions;

namespace AIGuard.Deney2Replay;

/// <summary>Kare ölçümü (vision'ın <c>/internal/analyze/frame</c> yanıtının alanları). Telefon her karede ölçülmüş.</summary>
public sealed record FrameLine(double T, bool InvalidImage, int FaceCount, double? Yaw, double? Pitch, bool? GazeAway,
    bool PhoneDetected, double PhoneConfidence);

/// <summary>Ses parçası ölçümü (<c>/internal/analyze/audio</c>); <see cref="T"/> parçanın alınma anı (sonu).</summary>
public sealed record AudioLine(double T, bool InvalidAudio, bool Speech, double Prob, double SpeechSec, double DurationSec);

/// <summary>
/// Python'un (vision/deney2/measure.py) yazdığı <c>&lt;session_id&gt;_olcum.jsonl</c>: ilk satır başlık, sonra dosya
/// sırasıyla kare ve ses satırları, son satır <c>end</c>. Satır sırası tarayıcıdaki gönderim sırası; araç sırayı
/// değiştirmiyor. <c>end</c> satırı yoksa dosya yarımdır, okunmaz.
/// </summary>
public sealed class MeasurementFile
{
    public const int Version = 1;

    private static readonly Regex SessionPattern = new(@"^P(0[1-9]|[1-9][0-9])_(senaryolu_[AB]|temiz)$", RegexOptions.CultureInvariant);

    private static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web);

    public required string SessionId { get; init; }

    public required double DurationSec { get; init; }

    /// <summary>Dosya sırasıyla <see cref="FrameLine"/> ve <see cref="AudioLine"/>.</summary>
    public required IReadOnlyList<object> Items { get; init; }

    public static MeasurementFile Read(string path) => Parse(File.ReadLines(path), Path.GetFileName(path));

    public static MeasurementFile Parse(IEnumerable<string> lines, string name)
    {
        string? session = null;
        double duration = 0;
        var items = new List<object>();
        var ended = false;
        double lastFrame = double.NegativeInfinity, lastAudio = double.NegativeInfinity;
        var no = 0;

        foreach (var text in lines)
        {
            no++;
            if (string.IsNullOrWhiteSpace(text))
            {
                continue;
            }

            if (ended)
            {
                throw Error(name, no, "end satırından sonra satır var");
            }

            Line line;
            try
            {
                line = JsonSerializer.Deserialize<Line>(text, Json) ?? throw Error(name, no, "boş satır");
            }
            catch (JsonException e)
            {
                throw Error(name, no, $"JSON okunamadı ({e.Message})");
            }

            if (session is null)
            {
                if (line.Kind != "header")
                {
                    throw Error(name, no, "ilk satır başlık (kind: header) olmalı");
                }

                if (line.Version != Version)
                {
                    throw Error(name, no, $"sürüm {line.Version}, {Version} olmalı");
                }

                if (line.SessionId is not { } sid || !SessionPattern.IsMatch(sid))
                {
                    throw Error(name, no, $"session_id {line.SessionId ?? "(yok)"}; P07_senaryolu_A ya da P08_temiz biçiminde olmalı");
                }

                session = sid;
                duration = line.DurationSec is > 0 and var d ? d : throw Error(name, no, "durationSec pozitif olmalı");
                continue;
            }

            switch (line.Kind)
            {
                case "frame":
                    var frame = ParseFrame(line, name, no);
                    lastFrame = Ordered(frame.T, lastFrame, name, no);
                    items.Add(frame);
                    break;

                case "audio":
                    var audio = ParseAudio(line, name, no);
                    lastAudio = Ordered(audio.T, lastAudio, name, no);
                    items.Add(audio);
                    break;

                case "end":
                    ended = true;
                    break;

                default:
                    throw Error(name, no, $"bilinmeyen satır türü {line.Kind ?? "(yok)"}");
            }
        }

        if (session is null)
        {
            throw new InvalidDataException($"{name}: dosya boş");
        }

        if (!ended)
        {
            throw new InvalidDataException($"{name}: end satırı yok; ölçüm yarıda kalmış");
        }

        return new MeasurementFile { SessionId = session, DurationSec = duration, Items = items };
    }

    private static FrameLine ParseFrame(Line l, string name, int no)
    {
        var t = Time(l, name, no);
        if (l.Status == "invalid_image")
        {
            return new FrameLine(t, true, 0, null, null, null, false, 0);
        }

        if (l.Status != "ok")
        {
            throw Error(name, no, $"kare durumu {l.Status ?? "(yok)"}; ok ya da invalid_image olmalı");
        }

        if (l.FaceCount is not { } faces || faces < 0)
        {
            throw Error(name, no, "faceCount yok ya da negatif");
        }

        if (l.Phone is not { Detected: { } detected, Confidence: { } confidence })
        {
            throw Error(name, no, "phone ölçümü yok (telefon her karede ölçülmeli; hangisinin kullanılacağına kurallar karar verir)");
        }

        // Kafa yönü üçü birlikte var ya da yok (docs/contracts.md 5. bölüm).
        if ((l.Yaw is null) != (l.GazeAway is null) || (l.Pitch is null) != (l.GazeAway is null))
        {
            throw Error(name, no, "yaw, pitch ve gazeAway birlikte dolu ya da birlikte boş olmalı");
        }

        return new FrameLine(t, false, faces, l.Yaw, l.Pitch, l.GazeAway, detected, confidence);
    }

    private static AudioLine ParseAudio(Line l, string name, int no)
    {
        var t = Time(l, name, no);
        if (l.Status == "invalid_audio")
        {
            return new AudioLine(t, true, false, 0, 0, 0);
        }

        if (l.Status != "ok")
        {
            throw Error(name, no, $"ses durumu {l.Status ?? "(yok)"}; ok ya da invalid_audio olmalı");
        }

        if (l is not { Speech: { } speech, Prob: { } prob, SpeechSec: { } speechSec, DurationSec: { } duration })
        {
            throw Error(name, no, "speech, prob, speechSec ve durationSec gerekli");
        }

        if (duration is <= 0 or > 10)
        {
            throw Error(name, no, $"durationSec {duration.ToString(CultureInfo.InvariantCulture)}; (0, 10] olmalı");
        }

        return new AudioLine(t, false, speech, prob, speechSec, duration);
    }

    private static double Time(Line l, string name, int no) =>
        l.T is >= 0 and var t ? t : throw Error(name, no, "t yok ya da negatif");

    private static double Ordered(double t, double last, string name, int no) =>
        t > last ? t : throw Error(name, no, "zamanlar artan sırada olmalı");

    private static InvalidDataException Error(string name, int no, string message) => new($"{name} satır {no}: {message}");

    private sealed record PhoneJson(bool? Detected, double? Confidence);

    private sealed record Line(
        string? Kind, int? Version, string? SessionId, double? DurationSec, double? T, string? Status,
        int? FaceCount, double? Yaw, double? Pitch, bool? GazeAway, PhoneJson? Phone,
        bool? Speech, double? Prob, double? SpeechSec);
}
