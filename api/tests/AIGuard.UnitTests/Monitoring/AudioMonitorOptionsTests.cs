using AIGuard.Application.Monitoring;

namespace AIGuard.UnitTests.Monitoring;

/// <summary>Ses analizinin eşikleri (D5, K-52): varsayılanlar ve tutarsız değerin reddi.</summary>
public class AudioMonitorOptionsTests
{
    [Fact]
    public void Default_audio_thresholds_match_the_decision()
    {
        var o = new CameraMonitorOptions();

        // SPEECH art arda 2 parça; S-24 ses 10 sn gelmezse.
        Assert.Equal((2, 10d), (o.SpeechMinChunks, o.AudioMissingAfterSeconds));
        Assert.Equal(TimeSpan.FromSeconds(10), o.AudioMissingAfter);
        Assert.True(new CameraMonitorOptionsValidator().Validate(null, o).Succeeded);
    }

    [Theory]
    [InlineData(0, 10)]  // en az bir parça
    [InlineData(2, 1)]   // ~1 sn'lik parça aralığı kesinti sayılmasın
    [InlineData(2, 0)]
    public void Inconsistent_audio_settings_are_rejected(int speechChunks, double audioMissing)
    {
        var o = new CameraMonitorOptions { SpeechMinChunks = speechChunks, AudioMissingAfterSeconds = audioMissing };

        Assert.True(new CameraMonitorOptionsValidator().Validate(null, o).Failed);
    }

    [Fact]
    public void Configurable_audio_thresholds_are_accepted()
    {
        var o = new CameraMonitorOptions { SpeechMinChunks = 1, AudioMissingAfterSeconds = 1.5 };

        Assert.True(new CameraMonitorOptionsValidator().Validate(null, o).Succeeded);
    }
}
