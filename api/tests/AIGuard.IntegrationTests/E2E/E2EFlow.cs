using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Text.Json;
using System.Text.Json.Serialization;
using AIGuard.Api.Controllers;
using AIGuard.Application.Agents;
using AIGuard.Application.Auth;
using AIGuard.Application.Sessions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.IntegrationTests.Biometrics;
using Microsoft.Extensions.DependencyInjection;

namespace AIGuard.IntegrationTests.E2E;

/// <summary>
/// Uçtan uca testlerin ortak adımları (E5a, E5b): yalnızca HTTP. Bir adım bozulursa test o adımın adıyla düşüyor.
/// </summary>
internal sealed class E2EFlow(TestApi api)
{
    public static readonly JsonSerializerOptions Json = new(JsonSerializerDefaults.Web) { Converters = { new JsonStringEnumConverter() } };
    public const string Password = "E2e-Aday-Sifresi-1";

    public sealed record StateBody(SessionState State);

    public sealed record PairBody(Guid PairingId, Guid SessionId, string SessionKey);

    public sealed record CodeBody(string Code);

    /// <summary>Sınava girmiş aday: oturum InProgress, ajan eşleşmiş.</summary>
    /// <param name="AgentKey">Ajanın oturum anahtarı; sonraki imzalı sinyaller için.</param>
    public sealed record StartedExam(HttpClient Admin, HttpClient Candidate, Guid CandidateId, Guid ExamId, Guid SessionId, byte[] AgentKey)
    {
        public string SessionUrl => $"/api/sessions/{SessionId}";
    }

    /// <summary>Adımı çalıştırır; başarısız olursa hangi adımda kalındığı ve yanıt gövdesi mesajda görünür.</summary>
    public static async Task<HttpResponseMessage> Step(string name, HttpStatusCode expected, Task<HttpResponseMessage> call)
    {
        var response = await call;
        Assert.True(response.StatusCode == expected,
            $"E2E adımı \"{name}\": beklenen {(int)expected}, gelen {(int)response.StatusCode}. Yanıt: {await response.Content.ReadAsStringAsync()}");
        return response;
    }

    public static async Task<T> Body<T>(HttpResponseMessage response) =>
        (await response.Content.ReadFromJsonAsync<T>(Json))!;

    /// <summary>API'nin saati (E5b'de FakeTimeProvider); ajan sinyalinin zaman damgası buna göre.</summary>
    private DateTimeOffset Now => api.Factory.Services.GetRequiredService<TimeProvider>().GetUtcNow();

    /// <summary>İmzalı ajan sinyali (Y2): ajanın yaptığını test yapıyor.</summary>
    public Task<HttpResponseMessage> AgentSignalAsync(Guid sessionId, byte[] key, params AgentIndicator[] indicators)
    {
        var ts = Now.ToUnixTimeSeconds();
        var nonce = Agents.PairedAgent.NewNonce();
        return api.Anonymous().PostAsJsonAsync("/api/agent/signal", new
        {
            sessionId, ts, nonce, indicators,
            sig = AgentSignature.Sign(key, sessionId, ts, nonce, indicators),
        });
    }

    /// <summary>
    /// E5a akışı: davet → şifre → giriş → sınav hazırlığı → kayıt fotoğrafı → sınava başla → rıza → ajan eşleştirme
    /// → ajan sinyali → kimlik doğrulama. Sonunda oturum InProgress.
    /// </summary>
    /// <param name="adminUser">Veritabanında kayıtlı yönetici.</param>
    /// <param name="reviewerId">Verilirse sınava değerlendirici olarak atanır (E5b).</param>
    public async Task<StartedExam> StartExamAsync(User adminUser, Guid? reviewerId = null)
    {
        var admin = api.As(adminUser);
        var email = $"e2e-{Guid.NewGuid():N}@test.local";

        // 1. Davet (E2): yönetici adayı oluşturur, e-postaya tek kullanımlık bağlantı gider.
        var created = await Body<CreatedUserResponse>(await Step("davet", HttpStatusCode.Created,
            admin.PostAsJsonAsync("/api/users", new { fullName = "E2E Aday", email, role = "Candidate" })));

        // 2. Şifre belirleme ve giriş (E2).
        await Step("şifre belirleme", HttpStatusCode.NoContent, api.Anonymous().PostAsJsonAsync("/api/auth/set-password",
            new { token = api.Emails.InviteTokenFor(email), password = Password }));
        var tokens = await Body<TokenResponse>(await Step("giriş", HttpStatusCode.OK,
            api.Anonymous().PostAsJsonAsync("/api/auth/login", new { email, password = Password })));
        var candidate = api.WithToken(tokens.AccessToken);

        // 3. Sınav hazırlığı (E3): yönetici sınavı, soruyu ve atamaları oluşturur.
        var exam = await Body<CreatedResponse>(await Step("sınav oluşturma", HttpStatusCode.Created, admin.PostAsJsonAsync("/api/exams", new
        {
            name = "E2E Genel Yetenek",
            type = "GeneralAptitude",
            durationMinutes = 30,
            windowStartAt = DateTimeOffset.UtcNow.AddHours(-1),
            windowEndAt = DateTimeOffset.UtcNow.AddDays(1),
        })));
        await Step("soru ekleme", HttpStatusCode.Created, admin.PostAsJsonAsync($"/api/exams/{exam.Id}/questions",
            new { text = "2, 4, 8, 16, ... sıradaki?", options = new[] { "24", "32", "30" }, correctOptionIndex = 1 }));
        await Step("aday atama", HttpStatusCode.Created, admin.PostAsJsonAsync($"/api/exams/{exam.Id}/assignments",
            new { userId = created.Id, role = "Candidate" }));
        if (reviewerId is { } reviewer)
        {
            await Step("değerlendirici atama", HttpStatusCode.Created, admin.PostAsJsonAsync($"/api/exams/{exam.Id}/assignments",
                new { userId = reviewer, role = "Reviewer" }));
        }

        // 4. Kayıt fotoğrafı (A3): aday biyometrik açık rıza verir, fotoğrafı yönetici yükler (ekip kararı 30 Kasım).
        await Step("biyometrik rıza", HttpStatusCode.NoContent, candidate.PostAsJsonAsync("/api/me/biometric-consent",
            new { textVersion = ConsentText.CurrentBiometricVersion }));
        using (var photo = new MultipartFormDataContent())
        {
            var file = new ByteArrayContent(BiometricTestHelpers.Jpeg());
            file.Headers.ContentType = new MediaTypeHeaderValue("image/jpeg");
            photo.Add(file, "photo", "kayit.jpg");
            await Step("kayıt fotoğrafı", HttpStatusCode.NoContent, admin.PostAsync($"/api/users/{created.Id}/photo", photo));
        }

        // 5. Sınava başla (E4): oturum ConsentPending.
        var session = await Body<StartSessionResponse>(await Step("sınava başla", HttpStatusCode.Created,
            candidate.PostAsync($"/api/exams/{exam.Id}/sessions", null)));
        Assert.Equal(SessionState.ConsentPending, session.State);
        var sessionUrl = $"/api/sessions/{session.SessionId}";

        // 6. Oturum rızası (A3): AgentPairing.
        var consent = await Body<StateBody>(await Step("rıza", HttpStatusCode.OK, candidate.PostAsJsonAsync($"{sessionUrl}/consent",
            new { accepted = true, textVersion = ConsentText.InitialSessionVersion })));
        Assert.Equal(SessionState.AgentPairing, consent.State);

        // 7. Ajan eşleştirme (Y1): tarayıcı kodu alır; ajan (burada test) kodu sunucuya iletir, oturum anahtarını alır.
        var code = await Body<CodeBody>(await Step("eşleştirme kodu", HttpStatusCode.Created, candidate.PostAsync($"{sessionUrl}/agent-code", null)));
        var pair = await Body<PairBody>(await Step("ajan eşleştirme", HttpStatusCode.OK,
            api.Anonymous().PostAsJsonAsync("/api/agent/pair", new { code = code.Code, os = "Windows" })));
        Assert.Equal(session.SessionId, pair.SessionId);

        // 8. İlk imzalı ajan sinyali (Y2): gösterge yok → kimlik doğrulama adımı.
        var key = Convert.FromBase64String(pair.SessionKey);
        await Step("ajan sinyali", HttpStatusCode.Accepted, AgentSignalAsync(session.SessionId, key));

        // 9. Kimlik doğrulama (A3, D2 sözleşmesi): canlılık ve eşleşme başarılı → sınav başlar, süre işler.
        using (var frames = new MultipartFormDataContent())
        {
            foreach (var (frame, i) in BiometricTestHelpers.Frames().Select((f, i) => (f, i)))
            {
                var part = new ByteArrayContent(frame);
                part.Headers.ContentType = new MediaTypeHeaderValue("image/jpeg");
                frames.Add(part, "frames", $"kare-{i + 1}.jpg");
            }

            var verified = await Body<StateBody>(await Step("kimlik doğrulama", HttpStatusCode.OK, candidate.PostAsync($"{sessionUrl}/verify", frames)));
            Assert.Equal(SessionState.InProgress, verified.State);
        }

        return new StartedExam(admin, candidate, created.Id, exam.Id, session.SessionId, key);
    }
}
