using System.Net;
using System.Text;
using AIGuard.Agent.Core.Pairing;
using AIGuard.Agent.Core.Platform;
using AIGuard.Agent.Core.Signals;
using Microsoft.Extensions.Logging.Abstractions;
using Microsoft.Extensions.Options;

namespace AIGuard.Agent.Core.Tests;

/// <summary>Adayın saati kaymışsa imza zamanının sunucunun saatine göre verilmesi (Y7a, S-33).</summary>
public class ServerClockTests
{
    private static readonly DateTimeOffset ServerNow = new(2026, 12, 1, 13, 0, 0, TimeSpan.Zero);

    /// <summary>Yerel saati sabit, istenen kadar kaymış saat.</summary>
    private sealed class FixedClock(DateTimeOffset now) : TimeProvider
    {
        public override DateTimeOffset GetUtcNow() => now;
    }

    private sealed class DatedResponse(HttpStatusCode status, DateTimeOffset? date, string? json = null) : HttpMessageHandler
    {
        protected override Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            var response = new HttpResponseMessage(status);
            response.Headers.Date = date;
            if (json is not null)
            {
                response.Content = new StringContent(json, Encoding.UTF8, "application/json");
            }

            return Task.FromResult(response);
        }
    }

    [Theory]
    [InlineData(-120)] // senaryo 14: aday saati 2 dk ileri
    [InlineData(8 * 3600)] // VirtualBox konuğu ilk açılışta 8 saat geri
    public void Large_offset_is_applied_so_the_signed_time_is_the_server_time(int serverMinusLocalSeconds)
    {
        var local = ServerNow.AddSeconds(-serverMinusLocalSeconds);
        var clock = new ServerClock(new FixedClock(local));

        clock.Observe(ServerNow);

        Assert.Equal(ServerNow, clock.GetUtcNow());
    }

    [Theory]
    [InlineData(1)]
    [InlineData(-2)]
    public void Small_difference_is_measurement_error_and_is_ignored(int seconds)
    {
        var clock = new ServerClock(new FixedClock(ServerNow));

        clock.Observe(ServerNow.AddSeconds(seconds));

        Assert.Equal(ServerNow, clock.GetUtcNow());
    }

    [Fact]
    public void Response_without_a_date_keeps_the_last_offset()
    {
        var local = ServerNow.AddMinutes(2);
        var clock = new ServerClock(new FixedClock(local));
        clock.Observe(ServerNow);

        clock.Observe(null);

        Assert.Equal(ServerNow, clock.GetUtcNow());
    }

    [Fact]
    public async Task Pair_response_date_sets_the_offset_before_the_first_signal()
    {
        var serverClock = new ServerClock(new FixedClock(ServerNow.AddMinutes(2)));
        var key = Convert.ToBase64String(new byte[32]);
        var json = $$"""{"pairingId":"{{Guid.NewGuid()}}","sessionId":"{{Guid.NewGuid()}}","sessionKey":"{{key}}"}""";
        var client = new HttpPairingClient(
            new HttpClient(new DatedResponse(HttpStatusCode.OK, ServerNow, json)) { BaseAddress = new Uri("https://api.ornek.edu.tr/") },
            serverClock, NullLogger<HttpPairingClient>.Instance);

        Assert.Equal(PairingStatus.Paired, (await client.PairAsync("kod", "Windows")).Status);
        Assert.Equal(TimeSpan.FromMinutes(-2), serverClock.Offset);
    }

    [Fact]
    public async Task Rejected_signal_still_updates_the_offset_so_the_next_one_is_accepted()
    {
        // Aday saatini sınav sırasında değiştirirse: ilk sinyal reddedilir, yanıtın Date'iyle sonraki düzelir.
        var serverClock = new ServerClock(new FixedClock(ServerNow.AddMinutes(-5)));
        var client = new HttpSignalClient(
            new HttpClient(new DatedResponse(HttpStatusCode.Unauthorized, ServerNow)) { BaseAddress = new Uri("https://api.ornek.edu.tr/") },
            serverClock, NullLogger<HttpSignalClient>.Instance);

        var result = await client.SendAsync(new SignalRequest(Guid.Empty, 1, "AAAAAAAAAAAAAAAAAAAAAA", [], "c2ln"));

        Assert.Equal(SignalSendResult.Rejected, result);
        Assert.Equal(TimeSpan.FromMinutes(5), serverClock.Offset);
    }

    [Fact]
    public async Task Signal_is_signed_with_the_server_corrected_time()
    {
        var local = new FixedClock(ServerNow.AddMinutes(2));
        var serverClock = new ServerClock(local);
        serverClock.Observe(ServerNow);
        var state = new PairingState();
        state.Set(new PairingOutcome(PairingStatus.Paired, Guid.NewGuid(), Guid.NewGuid(), new byte[32]));
        var client = new CapturingClient();
        var sender = new SignalSender(state, new NoIndicators(), client, local, serverClock,
            Options.Create(new AgentOptions()), NullLogger<SignalSender>.Instance);

        await sender.SendOnceAsync();

        Assert.Equal(ServerNow.ToUnixTimeSeconds(), Assert.Single(client.Sent).Ts);
    }

    private sealed class NoIndicators : IDeviceInspector
    {
        public string Platform => "Windows";
        public Task<IReadOnlyList<DeviceIndicator>> InspectAsync(CancellationToken cancellationToken = default) =>
            Task.FromResult<IReadOnlyList<DeviceIndicator>>([]);
    }

    private sealed class CapturingClient : ISignalClient
    {
        public List<SignalRequest> Sent { get; } = [];

        public Task<SignalSendResult> SendAsync(SignalRequest signal, CancellationToken cancellationToken = default)
        {
            Sent.Add(signal);
            return Task.FromResult(SignalSendResult.Accepted);
        }
    }
}
