<#
.SYNOPSIS
Deney 3 (A6): sunucu bilgisayarında (Yağmur) denetim, ölçüm sırasında kaynak izleme ve analiz. Ayrıntı: OLCUM-GUNU.md.

.DESCRIPTION
  kontrol  Ağ profili, IP, Docker kaynakları, servisler, .env değerleri, güvenlik duvarı, saat sunucusu, uyku
  ozel     Bağlı ağın profilini Özel yapar (yönetici izni ister)
  izle     İşlemci ve bellek ölçümü (ölçüm boyunca açık kalır; Ctrl+C ile durur)
  analiz   Ayşenur'un sonuclar klasörü tests\load\sonuclar'a konduktan sonra analiz ve grafikler

Depo kökünden ya da tests\load'dan çalışır:
  powershell -ExecutionPolicy Bypass -File tests\load\sunucu-hazirlik.ps1 -Adim kontrol
#>
param(
    [ValidateSet('kontrol', 'ozel', 'izle', 'analiz')][string]$Adim = 'kontrol',
    # Verilmezse sonuclar\saat_farki.csv'deki ölçümlerin ortalaması kullanılır.
    [Nullable[double]]$SaatFarkiMs = $null
)

$ErrorActionPreference = 'Continue'
$Load = $PSScriptRoot
$Kok = (Resolve-Path (Join-Path $Load '..\..')).Path
$Python = Join-Path $Load '.venv\Scripts\python.exe'
$Sonuclar = Join-Path $Load 'sonuclar'
$Hatalar = 0

function Write-Tamam([string]$m) { Write-Host "  [TAMAM] $m" -ForegroundColor Green }
function Write-Uyari([string]$m) { Write-Host "  [UYARI] $m" -ForegroundColor Yellow }
function Write-Hata([string]$m) { Write-Host "  [HATA]  $m" -ForegroundColor Red; $script:Hatalar++ }
function Write-Baslik([string]$m) { Write-Host ""; Write-Host "== $m" -ForegroundColor Cyan }

function Get-EnvDegeri([string]$ad) {
    $satir = Get-Content (Join-Path $Kok '.env') -Encoding utf8 | Where-Object { $_ -match "^$ad=" } | Select-Object -Last 1
    if ($satir) { return ($satir -split '=', 2)[1].Trim() }
    return $null
}

function Get-AgBaglantisi {
    # Varsayılan ağ geçidi olan (internete çıkan) bağdaştırıcı; VMware/WSL sanal bağdaştırıcıları elenir.
    $yapi = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
    return $yapi
}

switch ($Adim) {
    'ozel' {
        $baglanti = Get-AgBaglantisi
        if (-not $baglanti) { Write-Hata 'Bağlı ağ bulunamadı.'; exit 1 }
        $ad = $baglanti.InterfaceAlias
        Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -Command Set-NetConnectionProfile -InterfaceAlias '$ad' -NetworkCategory Private"
        Get-NetConnectionProfile -InterfaceAlias $ad | Select-Object InterfaceAlias, Name, NetworkCategory | Format-Table -AutoSize
    }

    'kontrol' {
        Write-Baslik 'Ağ'
        $baglanti = Get-AgBaglantisi
        if (-not $baglanti) { Write-Hata 'Bağlı ağ yok.' }
        else {
            $ip = $baglanti.IPv4Address.IPAddress
            $profil = (Get-NetConnectionProfile -InterfaceAlias $baglanti.InterfaceAlias).NetworkCategory
            Write-Host "    Bağdaştırıcı: $($baglanti.InterfaceAlias)   Ağ: $($baglanti.NetProfile.Name)"
            Write-Host "    BU BİLGİSAYARIN IP'Sİ (Ayşenur'a verin): $ip" -ForegroundColor White
            if ($ip -like '172.20.10.*') { Write-Uyari 'Telefon hotspot''u görünüyor; ev modemine bağlanın.' }
            if ($baglanti.InterfaceAlias -like '*Wi-Fi*') { Write-Uyari 'Wi-Fi ile bağlısınız; mümkünse modeme kabloyla bağlanın (gecikme ölçümü).' }
            if ("$profil" -ne 'Private') { Write-Hata "Ağ profili $profil. Düzeltmek için: -Adim ozel" } else { Write-Tamam 'Ağ profili Özel' }
        }

        Write-Baslik 'Docker'
        $bilgi = docker info --format '{{.NCPU}} {{.MemTotal}}' 2>$null
        if ($LASTEXITCODE -ne 0) { Write-Hata 'Docker Desktop çalışmıyor; açın ve bir dakika bekleyip yeniden deneyin.' }
        else {
            $cpu, $bellek = $bilgi -split ' '
            $gb = [math]::Round([double]$bellek / 1GB, 1)
            if ([int]$cpu -ne 8) { Write-Hata "Docker $cpu çekirdek görüyor, 8 olmalı (%USERPROFILE%\.wslconfig, sonra wsl --shutdown)." }
            else { Write-Tamam "Docker: 8 çekirdek, $gb GB" }
            Push-Location $Kok
            $calisan = @(docker compose ps --status running --services 2>$null)
            Pop-Location
            foreach ($servis in 'postgres', 'vision', 'api', 'web') {
                if ($calisan -notcontains $servis) { Write-Hata "$servis çalışmıyor (depo kökünde: docker compose up -d)" }
            }
            if ($calisan -contains 'api') { Write-Tamam "Servisler çalışıyor: $($calisan -join ', ')" }
        }

        Write-Baslik '.env (Deney 3 değerleri)'
        $beklenen = [ordered]@{
            'Seed__LoadTestCandidates' = '50'; 'VISION_WORKERS' = '4'; 'VISION_ORT_THREADS' = '1'
            'API_BIND' = '0.0.0.0'; 'RateLimiting__AuthPerMinute' = '1000'; 'Retention__Enabled' = 'false'
        }
        foreach ($ad in $beklenen.Keys) {
            $deger = Get-EnvDegeri $ad
            if ($deger -ne $beklenen[$ad]) { Write-Hata "$ad=$deger, olmalı $($beklenen[$ad]) (değiştirince: docker compose up -d)" }
        }
        Push-Location $Kok
        $retention = (docker compose exec -T api printenv Retention__Enabled 2>$null)
        Pop-Location
        if ("$retention".Trim() -ne 'false') { Write-Hata "API'de Retention__Enabled '$retention'; .env'den sonra docker compose up -d çalıştırın." }
        else { Write-Tamam '.env ve API ayarları deney için doğru (saklama görevi kapalı)' }

        Write-Baslik 'API erişimi'
        if ($ip) {
            try {
                $kod = (Invoke-WebRequest "http://${ip}:8080/health" -UseBasicParsing -TimeoutSec 5).StatusCode
                Write-Tamam "http://${ip}:8080/health $kod"
            } catch { Write-Hata "http://${ip}:8080/health yanıt vermedi: $($_.Exception.Message)" }
        }

        Write-Baslik 'Güvenlik duvarı'
        foreach ($kural in 'AI-Guard Deney 3 API (TCP 8080)', 'AI-Guard Deney 3 NTP (UDP 123)') {
            $k = Get-NetFirewallRule -DisplayName $kural -ErrorAction SilentlyContinue
            if (-not $k -or "$($k.Enabled)" -ne 'True') { Write-Hata "'$kural' kuralı yok ya da kapalı (README 1. adım, yönetici)." }
            else { Write-Tamam "$kural ($($k.Profile))" }
        }

        Write-Baslik 'Saat sunucusu'
        if ((Get-Service w32time).Status -ne 'Running') { Write-Hata 'Windows Saat hizmeti çalışmıyor (yönetici: Start-Service w32time).' }
        $cikti = w32tm /stripchart /computer:127.0.0.1 /samples:2 /dataonly 2>&1
        if (($cikti -join ' ') -match '[+-]\d+\.\d+s') { Write-Tamam 'NTP sorusuna yanıt veriyor' }
        else { Write-Hata "NTP yanıtı yok: $($cikti -join ' ')" }

        Write-Baslik 'Güç'
        $uyku = powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String 'Current AC Power Setting Index: (0x[0-9a-f]+)'
        if ($uyku -and [Convert]::ToInt32($uyku.Matches[0].Groups[1].Value, 16) -ne 0) {
            powercfg /change standby-timeout-ac 0
            Write-Uyari 'Prizdeyken uyku açıktı, kapatıldı.'
        } else { Write-Tamam 'Prizdeyken uyku kapalı' }
        $pil = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue
        if ($pil -and $pil.BatteryStatus -ne 2) { Write-Hata 'Bilgisayar prizde değil.' }

        Write-Host ''
        if ($Hatalar -gt 0) { Write-Host "$Hatalar sorun var; düzeltip yeniden çalıştırın." -ForegroundColor Red; exit 1 }
        Write-Host "Sunucu hazır. Ayşenur'a IP'yi verin: $ip" -ForegroundColor Green
    }

    'izle' {
        New-Item -ItemType Directory -Force $Sonuclar | Out-Null
        $dosya = Join-Path $Sonuclar 'kaynak.csv'
        Write-Host "İşlemci ve bellek $dosya dosyasına yazılıyor. Ölçüm bitene kadar bu pencereyi kapatmayın." -ForegroundColor Cyan
        Write-Host 'Bittiğinde Ctrl+C. Yarıda kesilirse aynı komut dosyaya eklemeye devam eder.' -ForegroundColor Cyan
        & $Python (Join-Path $Load 'kaynak_izle.py') --kip docker --cikti $dosya
    }

    'analiz' {
        $kosular = @(Get-ChildItem $Sonuclar -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName 'kosu.json') })
        Write-Host "Tamamlanan koşu: $($kosular.Count) / 60"
        if ($kosular.Count -eq 0) { Write-Hata "Ayşenur'un sonuclar klasörünü $Sonuclar içine kopyalayın."; exit 1 }
        if (-not (Test-Path (Join-Path $Sonuclar 'kaynak.csv'))) { Write-Hata 'sonuclar\kaynak.csv yok (-Adim izle).'; exit 1 }
        if ($null -eq $SaatFarkiMs) {
            $saat = Join-Path $Sonuclar 'saat_farki.csv'
            if (-not (Test-Path $saat)) { Write-Hata 'sonuclar\saat_farki.csv yok; -SaatFarkiMs ile verin.'; exit 1 }
            $olcumler = @(Import-Csv $saat | Where-Object { $_.etiket -like 'olcum-*' })
            if ($olcumler.Count -eq 0) { $olcumler = @(Import-Csv $saat) }
            $olcumler | Format-Table -AutoSize
            $SaatFarkiMs = ($olcumler | ForEach-Object { [double]::Parse($_.fark_ms, [Globalization.CultureInfo]::InvariantCulture) } | Measure-Object -Average).Average
        }
        $farkMetni = ([double]$SaatFarkiMs).ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
        Write-Host "Saat farkı: $farkMetni ms"
        $env:DENEY3_DB = 'Host=127.0.0.1;Port={0};Database={1};Username={2};Password={3}' -f `
            ($(if (Get-EnvDegeri 'POSTGRES_PORT') { Get-EnvDegeri 'POSTGRES_PORT' } else { '5432' })), (Get-EnvDegeri 'POSTGRES_DB'), `
            (Get-EnvDegeri 'POSTGRES_USER'), (Get-EnvDegeri 'POSTGRES_PASSWORD')
        try {
            & $Python (Join-Path $Load 'analiz.py') --sonuclar $Sonuclar --kaynak (Join-Path $Sonuclar 'kaynak.csv') "--saat-farki-ms=$farkMetni"
        } finally { Remove-Item Env:\DENEY3_DB }
        if ($LASTEXITCODE -eq 0) { Write-Tamam "Çıktılar: $(Join-Path $Sonuclar 'analiz')" }
    }
}
