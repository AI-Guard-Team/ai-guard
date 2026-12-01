using System.Globalization;
using System.Net;
using System.Text;
using System.Text.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Monitoring;
using AIGuard.Infrastructure.Vision;
using Microsoft.Extensions.Configuration;

namespace AIGuard.UnitTests.Monitoring;

/// <summary>
/// /internal/analyze/audio istemcisinin docs/contracts.md 6. bölümdeki yanıtlara tepkisi. INVALID_AUDIO adayın
/// parçası (atlanıyor); servis ve sözleşme sorunları Unavailable (ses kaynaklı MONITORING_GAP, K-52).
/// </summary>
public class VisionAudioAnalysisServiceTests
{
    private static readonly Guid Session = Guid.Parse("8f3c0000-0000-0000-0000-000000000002");
    private static readonly DateTimeOffset Ts = new(2026, 11, 24, 10, 15, 30, TimeSpan.Zero);
    private static readonly byte[] WebM = [0x1A, 0x45, 0xDF, 0xA3, 0x01];

    private sealed class StubHandler(Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> respond) : HttpMessageHandler
    {
        public int Requests { get; private set; }

        public JsonElement? Body { get; private set; }

        public string? Key { get; private set; }

        public string? Path { get; private set; }

        protected override async Task<HttpResponseMessage> SendAsync(HttpRequestMessage request, CancellationToken ct)
        {
            Requests++;
            Path = request.RequestUri?.AbsolutePath;
            Key = request.Headers.TryGetValues("X-Service-Key", out var keys) ? keys.Single() : null;
            if (request.Content is not null)
            {
                Body = JsonDocument.Parse(await request.Content.ReadAsStringAsync(ct)).RootElement.Clone();
            }

            return await respond(request, ct);
        }
    }

    private static (VisionAudioAnalysisService Service, StubHandler Handler) Create(
        HttpStatusCode status, string body, string? key = "test-key", double timeoutSeconds = 3) =>
        Create((_, _) => Task.FromResult(new HttpResponseMessage(status) { Content = new StringContent(body, Encoding.UTF8, "application/json") }),
            key, timeoutSeconds);

    private static (VisionAudioAnalysisService Service, StubHandler Handler) Create(
        Func<HttpRequestMessage, CancellationToken, Task<HttpResponseMessage>> respond, string? key = "test-key", double timeoutSeconds = 3)
    {
        var handler = new StubHandler(respond);
        var client = new HttpClient(handler);
        var configuration = new ConfigurationBuilder()
            .AddInMemoryCollection(new Dictionary<string, string?>
            {
                [VisionFaceService.KeySetting] = key,
                [VisionFaceService.UrlSetting] = "http://vision:8000",
            })
            .Build();
        VisionAudioAnalysisService.Configure(client, configuration, new CameraMonitorOptions { VisionTimeoutSeconds = timeoutSeconds });
        return (new VisionAudioAnalysisService(client), handler);
    }

    private static string Error(string code) => JsonSerializer.Serialize(new { error = new { code, message = "x" } });

    private static string Response(
        bool? speech = true, double? prob = 0.87, double? speechSec = 0.7, double? durationSec = 1.0, string? sessionId = null) =>
        JsonSerializer.Serialize(new
        {
            sessionId = sessionId ?? Session.ToString(),
            ts = "2026-11-24T10:15:30.000Z",
            speech,
            prob,
            speechSec,
            durationSec,
            processingMs = 11,
        });

    private static Task<AudioAnalysisResult> Analyze(VisionAudioAnalysisService service, AudioFormat format = AudioFormat.WebM) =>
        service.AnalyzeAsync(Session, WebM, format, Ts);

    // ---------- istek ----------

    [Theory]
    [InlineData(AudioFormat.WebM, "webm")]
    [InlineData(AudioFormat.Wav, "wav")]
    public async Task Request_follows_the_contract(AudioFormat format, string expected)
    {
        var (service, handler) = Create(HttpStatusCode.OK, Response());

        await Analyze(service, format);

        var body = handler.Body!.Value;
        Assert.Equal("/internal/analyze/audio", handler.Path);
        Assert.Equal("test-key", handler.Key);
        Assert.Equal(Session.ToString(), body.GetProperty("sessionId").GetString());
        Assert.Equal(Convert.ToBase64String(WebM), body.GetProperty("chunk").GetString());
        Assert.Equal(expected, body.GetProperty("format").GetString());
        Assert.Equal("2026-11-24T10:15:30.000Z", body.GetProperty("ts").GetString());
    }

    [Fact]
    public async Task Missing_service_key_sends_nothing()
    {
        var (service, handler) = Create(HttpStatusCode.OK, Response(), key: null);

        var result = await Analyze(service);

        Assert.Equal(0, handler.Requests);
        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Null(result.HttpStatus);
        Assert.Equal("NOT_CONFIGURED", result.Code);
    }

    [Fact]
    public async Task Timestamp_is_formatted_independently_of_the_current_culture()
    {
        var (service, handler) = Create(HttpStatusCode.OK, Response());
        var previous = CultureInfo.CurrentCulture;
        try
        {
            CultureInfo.CurrentCulture = new CultureInfo("th-TH");
            await Analyze(service);
        }
        finally
        {
            CultureInfo.CurrentCulture = previous;
        }

        Assert.Equal("2026-11-24T10:15:30.000Z", handler.Body!.Value.GetProperty("ts").GetString());
    }

    // ---------- yanıt ----------

    [Fact]
    public async Task Speech_measurement_is_returned()
    {
        var (service, _) = Create(HttpStatusCode.OK, Response());

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Ok, result.Status);
        Assert.Equal(new AudioMeasurement(true, 0.87, 0.7, 1.0), result.Measurement);
    }

    [Fact]
    public async Task Silence_and_boundary_values_are_valid()
    {
        // speech = false iken speechSec 0; süre tam 10 sn; konuşma bütün parça.
        var (silence, _) = Create(HttpStatusCode.OK, Response(speech: false, prob: 0.01, speechSec: 0, durationSec: 10));
        var (full, _) = Create(HttpStatusCode.OK, Response(prob: 1, speechSec: 1, durationSec: 1));

        Assert.Equal(new AudioMeasurement(false, 0.01, 0, 10), (await Analyze(silence)).Measurement);
        Assert.Equal(new AudioMeasurement(true, 1, 1, 1), (await Analyze(full)).Measurement);
    }

    [Fact]
    public async Task Invalid_audio_is_the_candidates_chunk_not_a_service_problem()
    {
        var (service, _) = Create(HttpStatusCode.UnprocessableEntity, Error("INVALID_AUDIO"));

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.InvalidAudio, result.Status);
        Assert.Equal(422, result.HttpStatus);
    }

    [Theory]
    [InlineData(HttpStatusCode.UnprocessableEntity, "VALIDATION_ERROR")]
    [InlineData(HttpStatusCode.UnprocessableEntity, "INVALID_IMAGE")]
    [InlineData(HttpStatusCode.Unauthorized, "UNAUTHORIZED")]
    [InlineData(HttpStatusCode.ServiceUnavailable, "MODELS_NOT_READY")]
    [InlineData(HttpStatusCode.InternalServerError, "INTERNAL_ERROR")]
    public async Task Service_errors_are_unavailable_with_status_and_code(HttpStatusCode status, string code)
    {
        var (service, _) = Create(status, Error(code));

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Equal((int)status, result.HttpStatus);
        Assert.Equal(code, result.Code);
    }

    [Fact]
    public async Task Non_contract_error_body_is_unavailable_without_code()
    {
        var (service, _) = Create(HttpStatusCode.NotFound, "{\"detail\":\"Not Found\"}");

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Equal(404, result.HttpStatus);
        Assert.Null(result.Code);
    }

    [Fact]
    public async Task Connection_failure_is_unreachable()
    {
        var (service, _) = Create((_, _) => throw new HttpRequestException("bağlantı reddedildi"));

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Null(result.HttpStatus);
        Assert.Equal("UNREACHABLE", result.Code);
    }

    [Fact]
    public async Task Slow_service_times_out()
    {
        var (service, _) = Create(async (_, ct) =>
        {
            await Task.Delay(Timeout.Infinite, ct);
            return new HttpResponseMessage(HttpStatusCode.OK);
        }, timeoutSeconds: 0.1);

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Equal("TIMEOUT", result.Code);
    }

    [Fact]
    public async Task Cancelled_request_is_not_a_gap()
    {
        var (service, _) = Create(async (_, ct) =>
        {
            await Task.Delay(Timeout.Infinite, ct);
            return new HttpResponseMessage(HttpStatusCode.OK);
        });
        using var cts = new CancellationTokenSource(TimeSpan.FromMilliseconds(50));

        await Assert.ThrowsAnyAsync<OperationCanceledException>(() =>
            service.AnalyzeAsync(Session, WebM, AudioFormat.WebM, Ts, cts.Token));
    }

    [Fact]
    public async Task Unreadable_success_body_is_a_gap_not_an_exception()
    {
        var (service, _) = Create((_, _) =>
        {
            var content = new ByteArrayContent(Encoding.UTF8.GetBytes(Response()));
            content.Headers.TryAddWithoutValidation("Content-Type", "application/json; charset=bogus-charset");
            return Task.FromResult(new HttpResponseMessage(HttpStatusCode.OK) { Content = content });
        });

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Equal(200, result.HttpStatus);
        Assert.Equal("INVALID_RESPONSE", result.Code);
    }

    [Fact]
    public async Task Unreadable_response_is_unavailable()
    {
        var (service, _) = Create(HttpStatusCode.OK, "not json");

        Assert.Equal("UNREADABLE_RESPONSE", (await Analyze(service)).Code);
    }

    // İlk değer satırın adı: JSON gövdesi test adında kesildiği için satırlar aynı adla birleşmesin. Oturum kimliği
    // sabit; rastgele değer keşif ile çalıştırma arasında satırın adını değiştirirdi.
    public static TheoryData<string, string> ContractViolations() => new()
    {
        { "speech yok", Response(speech: null) },
        { "prob yok", Response(prob: null) },
        { "prob 1'den büyük", Response(prob: 1.2) },
        { "prob negatif", Response(prob: -0.1) },
        { "süre yok", Response(durationSec: null) },
        { "süre 0", Response(durationSec: 0) },
        { "süre 10 sn'den uzun", Response(durationSec: 10.5) },
        { "speechSec yok", Response(speechSec: null) },
        { "speechSec negatif", Response(speechSec: -0.1) },
        { "konuşma parçadan uzun", Response(speechSec: 1.5, durationSec: 1.0) },
        { "speech false iken speechSec dolu", Response(speech: false, speechSec: 0.3) },
        { "başka oturumun yanıtı", Response(sessionId: "8f3c0000-0000-0000-0000-0000000000ff") },
        { "boş nesne", "{}" },
    };

    [Theory]
    [MemberData(nameof(ContractViolations))]
    public async Task Response_outside_the_contract_is_unavailable(string violation, string body)
    {
        _ = violation;
        var (service, _) = Create(HttpStatusCode.OK, body);

        var result = await Analyze(service);

        Assert.Equal(AudioAnalysisStatus.Unavailable, result.Status);
        Assert.Equal("INVALID_RESPONSE", result.Code);
    }
}
