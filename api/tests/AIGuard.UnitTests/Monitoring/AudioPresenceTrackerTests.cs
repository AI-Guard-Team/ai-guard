using System.Text.Json;
using AIGuard.Application.Monitoring;
using AIGuard.Domain.Enums;

namespace AIGuard.UnitTests.Monitoring;

/// <summary>
/// S-24 (K-52): kareler gelirken ses gelmeyen oturumda ses kaynaklı MONITORING_GAP. Eşik ve sınır değeri, başlangıç
/// noktası, kapanış yolları, kare yokken açılmaması, kesintiden sonra sayacın sıfırlanması.
/// </summary>
public class AudioPresenceTrackerTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 10, 0, 0, TimeSpan.Zero);

    private readonly CameraMonitorOptions _options = new();

    private static DateTimeOffset At(double second) => T0.AddSeconds(second);

    private static JsonElement Payload(CameraEpisode e) => JsonDocument.Parse(e.Payload).RootElement;

    private static void Frames(AudioPresenceTracker tracker, double from, double to)
    {
        for (var s = from; s <= to; s++)
        {
            tracker.OnFrame(At(s));
        }
    }

    [Fact]
    public void Gap_opens_at_the_threshold_not_before()
    {
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 9);
        tracker.OnFrame(At(9.9));
        Assert.False(tracker.HasOpen);

        tracker.OnFrame(At(10)); // sınır değerde açılıyor
        Assert.True(tracker.HasOpen);
        Assert.Equal(At(0), tracker.Gap!.StartedAt); // kare akışının başladığı an
    }

    [Fact]
    public void Threshold_is_measured_from_the_last_audio_chunk()
    {
        var tracker = new AudioPresenceTracker(_options);
        for (var s = 0; s <= 5; s++)
        {
            tracker.OnFrame(At(s));
            tracker.OnAudio(At(s + 0.5));
        }

        // Son ses 5,5. sn'de; kareler sürüyor.
        Frames(tracker, 6, 15);
        Assert.False(tracker.HasOpen);
        tracker.OnFrame(At(15.5));
        Assert.True(tracker.HasOpen);
        Assert.Equal(At(5.5), tracker.Gap!.StartedAt);
    }

    [Fact]
    public void Audio_closes_the_gap_with_its_duration_once()
    {
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 20);

        var gap = Assert.Single(tracker.OnAudio(At(20.5)));
        Assert.Equal(EventType.MONITORING_GAP, gap.Type);
        Assert.Equal(At(0), gap.StartedAt);
        Assert.Equal(20.5, gap.DurationSec);
        Assert.Null(gap.Confidence);

        var p = Payload(gap);
        Assert.Equal("audio", p.GetProperty("component").GetString());
        Assert.Equal(MonitoringGap.NoAudioCode, p.GetProperty("code").GetString());
        Assert.Equal(11, p.GetProperty("framesWithoutAudio").GetInt32()); // 10…20
        Assert.Equal(JsonValueKind.Null, p.GetProperty("status").ValueKind);
        Assert.Equal(EpisodeEnd.Recovered, p.GetProperty("closedBy").GetString());

        // Ses sürünce yeni boşluk yok; ikinci ses parçası bir şey yazmıyor.
        Assert.Empty(tracker.OnAudio(At(21.5)));
        tracker.OnFrame(At(21));
        Assert.False(tracker.HasOpen);
    }

    [Fact]
    public void No_frames_no_gap()
    {
        // Kare de ses de gelmiyor: bu CONNECTION_LOST'un işi, S-24 değil.
        var tracker = new AudioPresenceTracker(_options);
        Assert.False(tracker.HasOpen);
        Assert.Null(tracker.CloseIfStale(At(100)));
        Assert.Null(tracker.Close(EpisodeEnd.SessionEnd));

        // Tek kare, sonra uzun sessizlik ve yeniden tek kare: kesintiden sonra sayaç baştan, boşluk yok.
        tracker.OnFrame(At(0));
        tracker.OnFrame(At(40));
        Assert.False(tracker.HasOpen);
    }

    [Fact]
    public void Frames_stopping_close_the_gap_at_the_last_frame()
    {
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 14);

        Assert.Null(tracker.CloseIfStale(At(23.9)));
        var gap = tracker.CloseIfStale(At(24))!;
        Assert.Equal(14, gap.DurationSec);
        Assert.Equal(EpisodeEnd.Stale, Payload(gap).GetProperty("closedBy").GetString());
        Assert.False(tracker.HasOpen);
    }

    [Fact]
    public void Resumed_frames_close_the_old_gap_and_restart_the_count()
    {
        // İzin bekledi ya da bağlantı koptu: kareler 30 sn kesildi. Kesinti ses boşluğuna eklenmiyor, PERMISSION_REVOKED
        // ile çakışmıyor; dönüşte sayaç kare akışının yeniden başladığı andan.
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 12);

        var closed = Assert.Single(tracker.OnFrame(At(42)));
        Assert.Equal(12, closed.DurationSec);
        Assert.Equal(EpisodeEnd.Stale, Payload(closed).GetProperty("closedBy").GetString());
        Assert.False(tracker.HasOpen);

        Frames(tracker, 43, 51);
        Assert.False(tracker.HasOpen);
        tracker.OnFrame(At(52));
        Assert.Equal(At(42), tracker.Gap!.StartedAt);
    }

    [Fact]
    public void Audio_after_frames_stopped_ends_the_gap_at_the_last_frame()
    {
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 12);

        var gap = Assert.Single(tracker.OnAudio(At(30)));
        Assert.Equal(12, gap.DurationSec);
        Assert.Equal(EpisodeEnd.Stale, Payload(gap).GetProperty("closedBy").GetString());
    }

    [Fact]
    public void Session_end_closes_the_gap_at_the_last_frame()
    {
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 15);

        var gap = tracker.Close(EpisodeEnd.SessionEnd)!;
        Assert.Equal(15, gap.DurationSec);
        Assert.Equal(EpisodeEnd.SessionEnd, Payload(gap).GetProperty("closedBy").GetString());
    }

    [Fact]
    public void Threshold_is_configurable()
    {
        _options.AudioMissingAfterSeconds = 5;
        var tracker = new AudioPresenceTracker(_options);
        Frames(tracker, 0, 4);
        Assert.False(tracker.HasOpen);
        tracker.OnFrame(At(5));
        Assert.True(tracker.HasOpen);
    }

    [Fact]
    public void Camera_gap_payload_is_unchanged_and_carries_its_component()
    {
        var gap = MonitoringGap.Camera(At(0), 503, "MODELS_NOT_READY");
        gap.Fail(At(1));

        var p = Payload(gap.Recover(At(2), _options.StaleAfter));
        Assert.Equal("camera", p.GetProperty("component").GetString());
        Assert.Equal(2, p.GetProperty("failedFrames").GetInt32());
        Assert.Equal(503, p.GetProperty("status").GetInt32());
        Assert.Equal("MODELS_NOT_READY", p.GetProperty("code").GetString());
    }
}
