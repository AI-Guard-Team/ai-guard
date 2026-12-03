using System.Net;
using System.Net.Http.Json;
using AIGuard.Application.Abstractions;
using AIGuard.Application.Sessions;
using AIGuard.Domain.Entities;
using AIGuard.Domain.Enums;
using AIGuard.IntegrationTests.Biometrics;
using Microsoft.EntityFrameworkCore;
using Microsoft.Extensions.DependencyInjection;
using static AIGuard.IntegrationTests.E2E.E2EFlow;

namespace AIGuard.IntegrationTests.E2E;

/// <summary>
/// 1. entegrasyon kontrol noktası (E5a): temel akış uçtan uca, yalnızca HTTP üzerinden.
/// davet → şifre → giriş → kayıt fotoğrafı → sınava başla → rıza → ajan eşleştirme → ajan sinyali
/// → kimlik doğrulama → sınav → teslim.
/// </summary>
/// <remarks>
/// Her adım ekibin gerçek uçlarını çağırıyor (E2, E3, E4, A3, Y1, Y2). Yalnızca iki dış bağımlılık sahte:
/// görüntü servisi (Python, ayrı süreç) ve kanıt karesi dosya deposu. Ajanın yaptığını test yapıyor:
/// kodu /api/agent/pair'e iletip dönen oturum anahtarıyla imzalı sinyal gönderiyor. CI'da her PR'da çalışıyor.
/// Ortak adımlar <see cref="E2EFlow"/>'da (E5b testi de kullanıyor); bir adım bozulursa test o adımın adıyla düşüyor.
/// </remarks>
public class CandidateFlowE2ETests(PostgresFixture fx) : IClassFixture<PostgresFixture>
{
    private readonly FakeFaceService _vision = new();
    private TestApi? _api;

    private TestApi Api => _api ??= new TestApi(fx, services: s =>
    {
        s.AddSingleton<IFaceService>(_vision);
        s.AddSingleton<IEvidenceStore>(new MemoryEvidenceStore());
    });

    [SkippableFact]
    public async Task Candidate_goes_from_invitation_to_submitted_exam()
    {
        Skip.If(fx.ConnectionString is null, "PostgreSQL yok.");

        // Hazırlık: sistemde bir yönetici var (örnek veri ya da kurulum).
        var adminUser = TestData.UserWithRole(UserRole.Admin);
        await using (var db = fx.CreateContext())
        {
            db.Users.Add(adminUser);
            await db.SaveChangesAsync();
        }

        // 1–9. davet → şifre → giriş → sınav hazırlığı → kayıt fotoğrafı → sınava başla → rıza → ajan eşleştirme
        // → ajan sinyali → kimlik doğrulama.
        var exam = await new E2EFlow(Api).StartExamAsync(adminUser);
        var candidate = exam.Candidate;

        // 10. Sınav (E4): sorular doğru seçeneksiz gelir; cevap sıra numarasıyla kaydedilir.
        var view = await Body<SessionView>(await Step("sınav ekranı", HttpStatusCode.OK, candidate.GetAsync(exam.SessionUrl)));
        Assert.NotNull(view.EndsAt);
        var question = Assert.Single(view.Questions);
        await Step("cevap", HttpStatusCode.Created, candidate.PostAsJsonAsync($"{exam.SessionUrl}/answers",
            new { questionId = question.Id, selectedOption = 1, seq = 1, clientTime = DateTimeOffset.UtcNow }));

        // 11. Teslim (E4).
        await Step("teslim", HttpStatusCode.NoContent, candidate.PostAsync($"{exam.SessionUrl}/submit", null));

        // Sonuç: veritabanında akışın bütün izleri olmalı.
        await using var check = fx.CreateContext();
        var stored = await check.ExamSessions.AsNoTracking()
            .Include(s => s.Answers).Include(s => s.ConsentRecords).Include(s => s.Verifications).Include(s => s.AgentPairing)
            .SingleAsync(s => s.Id == exam.SessionId);
        var assignment = await check.ExamAssignments.AsNoTracking().SingleAsync(a => a.ExamId == exam.ExamId && a.UserId == exam.CandidateId);

        Assert.Equal(SessionState.Completed, stored.State);
        Assert.NotNull(stored.EndedAt);
        Assert.Equal(1, Assert.Single(stored.Answers).SelectedOption);
        Assert.Contains(stored.ConsentRecords, c => c.Type == ConsentType.Session);
        Assert.Contains(stored.Verifications, v => v.Kind == VerificationKind.Initial);
        Assert.Equal(AgentPlatform.Windows, stored.AgentPairing!.Platform);
        Assert.NotNull(assignment.AttemptUsedAt); // tek oturum hakkı kullanıldı
        Assert.True(await check.ReferenceFaceTemplates.AnyAsync(t => t.UserId == exam.CandidateId)); // yalnızca şifreli vektör
        Assert.True(await check.AuditLogs.AnyAsync(a => a.TargetId == exam.CandidateId && a.Action == "user.login"));
        Assert.Equal(2, _vision.Calls); // kayıt + doğrulama; görüntü servisi başka yerden çağrılmadı

        // Tek oturum hakkı: aynı sınava ikinci kez başlanamaz.
        await Step("ikinci başlatma reddi", HttpStatusCode.Conflict, candidate.PostAsync($"/api/exams/{exam.ExamId}/sessions", null));
    }
}
