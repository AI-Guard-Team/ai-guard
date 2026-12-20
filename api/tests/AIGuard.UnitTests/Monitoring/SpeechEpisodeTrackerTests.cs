using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using AIGuard.Domain.Enums;

namespace AIGuard.UnitTests.Monitoring;

/// <summary>SPEECH kuralı (K-52): art arda 2 konuşma parçası, bölümün sürmesi ve bitmesi, zaman hesabı, payload.</summary>
public class SpeechEpisodeTrackerTests
{
    private static readonly DateTimeOffset T0 = new(2026, 12, 1, 10, 0, 0, TimeSpan.Zero);

    private readonly CameraMonitorOptions _options = new();

    private static AudioMeasurement Speech(double prob = 0.9, double speechSec = 0.7, double duration = 1) => new(true, prob, speechSec, duration);

    private static AudioMeasurement Silence(double duration = 1) => new(false, 0.02, 0, duration);

    private static DateTimeOffset At(double second) => T0.AddSeconds(second);

    private static JsonElement Payload(CameraEpisode e) => JsonDocument.Parse(e.Payload).RootElement;

    [Fact]
    public void Single_speech_chunk_is_not_an_event()
    {
        var tracker = new SpeechEpisodeTracker(_options);

        Assert.Empty(tracker.Apply(At(1), Speech()));
        Assert.True(tracker.HasOpen);
        Assert.Empty(tracker.Apply(At(2), Silence()));
        Assert.False(tracker.HasOpen);
        Assert.Empty(tracker.CloseAll(EpisodeEnd.SessionEnd));
    }

    [Fact]
    public void Two_speech_chunks_make_one_speech_episode_when_speech_ends()
    {
        var tracker = new SpeechEpisodeTracker(_options);

        Assert.Empty(tracker.Apply(At(1), Speech(prob: 0.8, speechSec: 0.6)));
        Assert.Empty(tracker.Apply(At(2), Speech(prob: 0.95, speechSec: 0.9)));
        var episode = Assert.Single(tracker.Apply(At(3), Silence()));

        Assert.Equal(EventType.SPEECH, episode.Type);
        // İlk parça 0–1. sn'yi kapsıyor (alınma anı − süre); bitiş son konuşma parçasının alınma anı.
        Assert.Equal(At(0), episode.StartedAt);
        Assert.Equal(2, episode.DurationSec);
        Assert.Equal(0.95, episode.Confidence);
        Assert.Null(episode.Evidence);

        var p = Payload(episode);
        Assert.Equal(2, p.GetProperty("chunks").GetInt32());
        Assert.Equal(1.5, p.GetProperty("speechSec").GetDouble());
        Assert.Equal(0.95, p.GetProperty("maxProb").GetDouble());
        Assert.Equal(EpisodeEnd.Condition, p.GetProperty("closedBy").GetString());
    }

    [Fact]
    public void Episode_continues_while_speech_lasts()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        for (var s = 1; s <= 6; s++)
        {
            Assert.Empty(tracker.Apply(At(s), Speech(speechSec: 1)));
        }

        var episode = Assert.Single(tracker.Apply(At(7), Silence()));
        Assert.Equal(At(0), episode.StartedAt);
        Assert.Equal(6, episode.DurationSec);
        Assert.Equal(6, Payload(episode).GetProperty("chunks").GetInt32());
        Assert.Equal(6, Payload(episode).GetProperty("speechSec").GetDouble());
    }

    [Fact]
    public void Start_uses_the_first_chunks_own_duration()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(10), Speech(duration: 0.96));
        tracker.Apply(At(11), Speech(duration: 1.02));

        var episode = Assert.Single(tracker.CloseAll(EpisodeEnd.SessionEnd));
        Assert.Equal(At(10) - TimeSpan.FromSeconds(0.96), episode.StartedAt);
        Assert.Equal(1.96, episode.DurationSec, 6);
    }

    [Fact]
    public void Threshold_is_configurable()
    {
        _options.SpeechMinChunks = 3;
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(1), Speech());
        tracker.Apply(At(2), Speech());
        Assert.Empty(tracker.Apply(At(3), Silence()));

        tracker.Apply(At(4), Speech());
        tracker.Apply(At(5), Speech());
        tracker.Apply(At(6), Speech());
        Assert.Single(tracker.Apply(At(7), Silence()));
    }

    [Fact]
    public void Closing_writes_an_open_episode_and_drops_a_short_one()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(1), Speech());
        tracker.Apply(At(2), Speech());

        var episode = Assert.Single(tracker.CloseAll(EpisodeEnd.SessionEnd));
        Assert.Equal(EpisodeEnd.SessionEnd, Payload(episode).GetProperty("closedBy").GetString());
        Assert.False(tracker.HasOpen);
    }

    [Fact]
    public void Long_pause_does_not_continue_the_old_run()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(1), Speech());
        tracker.Apply(At(2), Speech());

        // 10 sn ses ölçümü yok (izin bekledi, ses kesildi): eski seri kesilme olarak kapanıyor, yenisi tek parça.
        var closed = Assert.Single(tracker.Apply(At(12), Speech()));
        Assert.Equal(EpisodeEnd.Stale, Payload(closed).GetProperty("closedBy").GetString());
        Assert.Equal(2, closed.DurationSec); // 0–2. sn; bekleme süresi bölüme eklenmiyor
        Assert.Empty(tracker.Apply(At(13), Silence())); // yeni seri tek parçaydı
    }

    [Fact]
    public void Pause_just_below_the_stale_limit_continues_the_run()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(1), Speech());
        Assert.Empty(tracker.Apply(At(10.9), Speech()));

        Assert.Single(tracker.CloseAll(EpisodeEnd.SessionEnd));
    }

    [Fact]
    public void Stale_check_follows_the_last_measurement()
    {
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(1), Speech());

        Assert.False(tracker.IsStale(At(10.9)));
        Assert.True(tracker.IsStale(At(11)));
        Assert.False(new SpeechEpisodeTracker(_options).IsStale(At(100))); // açık seri yok
    }

    [Fact]
    public void Result_older_than_the_last_measurement_is_ignored()
    {
        // İki parça yolda: 2. sn'nin sonucu 1. sn'ninkinden önce geldi. Geç gelen eski sonuç seriyi bozmuyor.
        var tracker = new SpeechEpisodeTracker(_options);
        tracker.Apply(At(2), Speech());
        Assert.Empty(tracker.Apply(At(1), Silence()));
        Assert.Equal(At(2), tracker.LastMeasurementAt);

        tracker.Apply(At(3), Speech());
        Assert.Single(tracker.Apply(At(4), Silence()));
    }
}
