"""Deney 2 analizi (D7): ölçüm dosyalarını API'nin olay kurallarından geçirir (MIMARI-KARARLAR K-61).

Olayları Python değil, API'nin kendi kodu üretir: api/tools/AIGuard.Deney2Replay gerçek CameraMonitor ve
CameraEpisodeCloser'ı, ölçümleri döndüren sahte bir görüntü servisi ve bellekte tutulan depolamayla çalıştırır.
Bütün oturumlar tek `dotnet run` çağrısında (derleme artımlı, ilk seferden sonra birkaç saniye). .NET 8 SDK gerekir
(api/global.json).

Çıktı her oturum için `<session_id>_sistem.csv`: etiketlerle aynı biçim (session_id,event_type,start_sec,end_sec);
tek ölçümlük bölümün süresi 0 olabilir. Türetilmiş dosya; her çalıştırmada yeniden yazılır.
"""

from __future__ import annotations

import json
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from deney2.compare_labels import Label, read_labels
from deney2.record_session import REPO_ROOT

API_DIR = REPO_ROOT / "api"
PROJECT = API_DIR / "tools" / "AIGuard.Deney2Replay" / "AIGuard.Deney2Replay.csproj"


class ReplayError(Exception):
    """Tekrar oynatma aracı çalışmadı ya da bir oturumu işleyemedi."""


@dataclass
class ReplayOutput:
    session_id: str
    path: Path
    events: dict[str, int] = field(default_factory=dict)
    other: dict[str, int] = field(default_factory=dict)  # ör. MONITORING_GAP; süreç içinde beklenmiyor


def system_path(measurement: Path, session_id: str) -> Path:
    return measurement.with_name(f"{session_id}_sistem.csv")


def command(pairs: list[tuple[Path, Path]]) -> list[str]:
    args = [str(p) for pair in pairs for p in pair]
    return ["dotnet", "run", "--project", str(PROJECT), "-c", "Release", "--", *args]


def run(pairs: list[tuple[Path, Path]], runner=subprocess.run) -> dict[str, ReplayOutput]:
    """(ölçüm, sistem çıktısı) çiftlerini araca verir; oturum başına sonuç. Bir oturum bile başarısızsa ReplayError."""
    if not pairs:
        return {}
    try:
        # api/ içinden: global.json .NET 8 SDK'yı seçsin.
        proc = runner(command(pairs), cwd=API_DIR, capture_output=True, text=True, encoding="utf-8")
    except FileNotFoundError as e:
        raise ReplayError("dotnet bulunamadı; .NET 8 SDK kurun (winget install Microsoft.DotNet.SDK.8)") from e
    out: dict[str, ReplayOutput] = {}
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue  # dotnet run'ın derleme satırları
        obj = json.loads(line)
        out[obj["sessionId"]] = ReplayOutput(obj["sessionId"], Path(obj["output"]), obj.get("events") or {},
                                             obj.get("other") or {})
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout).strip().splitlines()[-20:]
        raise ReplayError("Tekrar oynatma aracı hata verdi:\n" + "\n".join(detail))
    return out


def read_system(path: Path, session_id: str) -> list[Label]:
    """Sistem çıktısını etiket dosyasıyla aynı kurallarla okur (compare_labels.read_labels); süre 0 olabilir."""
    _, events = read_labels(path, session_id, allow_zero_length=True)
    return events
