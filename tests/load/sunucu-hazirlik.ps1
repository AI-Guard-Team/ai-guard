<#
.SYNOPSIS
Deney 3 (A6): sunucu bilgisayarında (Yağmur) hazırlık, ölçüm sırasında kaynak izleme ve analiz. Ayrıntı: OLCUM-GUNU.md.

.DESCRIPTION
Normalde çift tıklanan iki dosyayla çalışır:
  DENEY3-SUNUCU.cmd  (-Adim basla)  Docker'ı açar, servisleri başlatır, ağı Özel yapar, denetler, sonra
                                    işlemci/bellek ölçümünü başlatır (ölçüm bitince Ctrl+C).
  DENEY3-ANALIZ.cmd  (-Adim analiz) Ayşenur'un deney3-sonuclar.zip'i Masaüstündeyse açar, analiz ve grafikler.

Diğer adımlar (elle): kontrol, ozel, izle.
#>
param(
    [ValidateSet('basla', 'kontrol', 'ozel', 'izle', 'analiz')][string]$Adim = 'basla',
    # Verilmezse sonuclar\saat_farki.csv'deki ölçüm öncesi/sonrası değerlerin ortalaması kullanılır.
    [Nullable[double]]$SaatFarkiMs = $null
)

$ErrorActionPreference = 'Continue'
$Load = $PSScriptRoot
$Kok = (Resolve-Path (Join-Path $Load '..\..')).Path
$Python = Join-Path $Load '.venv\Scripts\python.exe'
$Sonuclar = Join-Path $Load 'sonuclar'
$script:Hatalar = 0
$script:Ip = $null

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
    return Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
}

function Set-OzelAg {
    $baglanti = Get-AgBaglantisi
    if (-not $baglanti) { return }
    $ad = $baglanti.InterfaceAlias
    if ("$((Get-NetConnectionProfile -InterfaceAlias $ad).NetworkCategory)" -eq 'Private') { return }
    Write-Baslik "Ağ profili Özel yapılıyor ($ad) - yönetici izni penceresinde Evet deyin"
    Start-Process powershell -Verb RunAs -Wait -ArgumentList "-NoProfile -Command Set-NetConnectionProfile -InterfaceAlias '$ad' -NetworkCategory Private"
}

function Start-Docker {
    Write-Baslik 'Docker'
    docker info --format '{{.NCPU}}' 2>$null | Out-Null
    if ($LASTEXITCODE -ne 0) {
        Write-Host '    Docker Desktop açılıyor (1-2 dk)...'
        Start-Process (Join-Path $env:ProgramFiles 'Docker\Docker\Docker Desktop.exe')
        $sure = 0
        do { Start-Sleep 5; $sure += 5; docker info --format '{{.NCPU}}' 2>$null | Out-Null } while ($LASTEXITCODE -ne 0 -and $sure -lt 240)
        if ($LASTEXITCODE -ne 0) { Write-Hata 'Docker Desktop 4 dk içinde açılmadı.'; return }
    }
    Push-Location $Kok
    docker compose up -d 2>&1 | Out-Null
    Pop-Location
    Write-Host '    API bekleniyor...'
    $sure = 0
    do {
        Start-Sleep 5; $sure += 5
        try { $hazir = (Invoke-WebRequest 'http://127.0.0.1:8080/health' -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200 } catch { $hazir = $false }
    } while (-not $hazir -and $sure -lt 180)
    if ($hazir) { Write-Tamam 'Servisler açık' } else { Write-Hata 'API 3 dk içinde açılmadı (depo kökünde: docker compose logs api --tail 50).' }
}

function Invoke-Kontrol {
    Write-Baslik 'Ağ'
    $baglanti = Get-AgBaglantisi
    if (-not $baglanti) { Write-Hata 'Bağlı ağ yok.' }
    else {
        $script:Ip = @($baglanti.IPv4Address)[0].IPAddress
        $profil = (Get-NetConnectionProfile -InterfaceAlias $baglanti.InterfaceAlias).NetworkCategory
        Write-Host "    Bağdaştırıcı: $($baglanti.InterfaceAlias)   Ağ: $($baglanti.NetProfile.Name)   IP: $script:Ip"
        if ($script:Ip -like '172.20.10.*') { Write-Uyari 'Telefon hotspot''u: kurulum için olur, ölçüm ev ağında yapılır.' }
        elseif ($baglanti.InterfaceAlias -like '*Wi-Fi*') { Write-Uyari 'Wi-Fi ile bağlısınız; mümkünse modeme kabloyla bağlanın.' }
        if ("$profil" -ne 'Private') { Write-Hata "Ağ profili $profil (Özel olmalı; -Adim ozel)." } else { Write-Tamam 'Ağ profili Özel' }
    }

    Write-Baslik 'Docker kaynakları ve servisler'
    $bilgi = docker info --format '{{.NCPU}} {{.MemTotal}}' 2>$null
    if ($LASTEXITCODE -ne 0) { Write-Hata 'Docker Desktop çalışmıyor.' }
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
        if ($calisan -contains 'api') { Write-Tamam "Servisler: $($calisan -join ', ')" }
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
    if ("$retention".Trim() -ne 'false') { Write-Hata "API'de Retention__Enabled '$retention'; docker compose up -d çalıştırın." }
    else { Write-Tamam '.env ve API ayarları deney için doğru (saklama görevi kapalı)' }

    Write-Baslik 'Ağdan API erişimi'
    if ($script:Ip) {
        try {
            $kod = (Invoke-WebRequest "http://$($script:Ip):8080/health" -UseBasicParsing -TimeoutSec 5).StatusCode
            Write-Tamam "http://$($script:Ip):8080/health $kod"
        } catch { Write-Hata "http://$($script:Ip):8080/health yanıt vermedi: $($_.Exception.Message)" }
    }

    Write-Baslik 'Güvenlik duvarı'
    foreach ($kural in 'AI-Guard Deney 3 API (TCP 8080)', 'AI-Guard Deney 3 NTP (UDP 123)') {
        $k = Get-NetFirewallRule -DisplayName $kural -ErrorAction SilentlyContinue
        if (-not $k -or "$($k.Enabled)" -ne 'True') { Write-Hata "'$kural' kuralı yok ya da kapalı (README 1. adım, yönetici)." }
        else { Write-Tamam "$kural ($($k.Profile))" }
    }

    Write-Baslik 'Saat sunucusu'
    if ((Get-Service w32time).Status -ne 'Running') { Write-Hata 'Windows Saat hizmeti çalışmıyor (yönetici: Start-Service w32time).' }
    $hedef = if ($script:Ip) { $script:Ip } else { '127.0.0.1' }
    $cikti = w32tm /stripchart /computer:$hedef /samples:2 /dataonly 2>&1
    if (($cikti -join ' ') -match '[+-]\d+\.\d+s') { Write-Tamam "NTP sorusuna yanıt veriyor ($hedef)" }
    else { Write-Hata "NTP yanıtı yok: $($cikti -join ' ')" }
    # Bilgisayarın kendi adresine sorusu güvenlik duvarından geçmiyor; dışarıdan erişimi belirleyen ağ profili.
    # 8080 Docker'ın kendi kuralıyla Ortak ağda da açık olabiliyor, UDP 123 ise yalnızca Özel ağda.
    $baglanti = Get-AgBaglantisi
    if ($baglanti -and "$((Get-NetConnectionProfile -InterfaceAlias $baglanti.InterfaceAlias).NetworkCategory)" -ne 'Private') {
        Write-Hata 'Ağ Özel olmadığı için saat sorusu dışarıdan engelli: Ayşenur saat farkını ölçemez (API''ye ulaşsa bile). -Adim ozel'
    }

    Write-Baslik 'Güç'
    $uyku = powercfg /query SCHEME_CURRENT SUB_SLEEP STANDBYIDLE | Select-String 'Current AC Power Setting Index: (0x[0-9a-f]+)'
    if ($uyku -and [Convert]::ToInt32($uyku.Matches[0].Groups[1].Value, 16) -ne 0) {
        powercfg /change standby-timeout-ac 0
        Write-Uyari 'Prizdeyken uyku açıktı, kapatıldı.'
    } else { Write-Tamam 'Prizdeyken uyku kapalı' }
    $pil = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue
    if ($pil -and $pil.BatteryStatus -ne 2) { Write-Hata 'Bilgisayar prizde değil.' }
}

function Start-Izleme {
    New-Item -ItemType Directory -Force $Sonuclar | Out-Null
    $dosya = Join-Path $Sonuclar 'kaynak.csv'
    Write-Host "İşlemci ve bellek $dosya dosyasına yazılıyor." -ForegroundColor Cyan
    Write-Host 'Bu pencereyi ölçüm bitene kadar KAPATMAYIN. Ayşenur "ÖLÇÜM BİTTİ" görünce Ctrl+C.' -ForegroundColor Cyan
    & $Python (Join-Path $Load 'kaynak_izle.py') --kip docker --cikti $dosya
}

switch ($Adim) {
    'basla' {
        Start-Docker
        Set-OzelAg
        Invoke-Kontrol
        Write-Host ''
        if ($script:Hatalar -gt 0) { Write-Host "$script:Hatalar sorun var; yukarıdaki kırmızı satırlara bakın." -ForegroundColor Red; exit 1 }
        Write-Host '=================================================================' -ForegroundColor Green
        Write-Host "  SUNUCU HAZIR ($script:Ip)." -ForegroundColor Green
        Write-Host '  Ayşenur şimdi DENEY3-OLCUM.cmd dosyasına çift tıklayabilir.' -ForegroundColor Green
        Write-Host '=================================================================' -ForegroundColor Green
        Start-Izleme
    }
    'ozel' { Set-OzelAg; Get-NetConnectionProfile | Select-Object InterfaceAlias, Name, NetworkCategory | Format-Table -AutoSize }
    'kontrol' {
        Invoke-Kontrol
        Write-Host ''
        if ($script:Hatalar -gt 0) { Write-Host "$script:Hatalar sorun var." -ForegroundColor Red; exit 1 }
        Write-Host "Sunucu hazır ($script:Ip)." -ForegroundColor Green
    }
    'izle' { Start-Izleme }
    'analiz' {
        $zip = Join-Path ([Environment]::GetFolderPath('Desktop')) 'deney3-sonuclar.zip'
        if (Test-Path $zip) {
            Write-Host "Masaüstündeki $zip açılıyor..."
            New-Item -ItemType Directory -Force $Sonuclar | Out-Null
            Expand-Archive $zip -DestinationPath $Sonuclar -Force
        }
        $kosular = @(Get-ChildItem $Sonuclar -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName 'kosu.json') })
        Write-Host "Tamamlanan koşu: $($kosular.Count) / 60"
        if ($kosular.Count -eq 0) { Write-Hata "Koşu yok: Ayşenur'un deney3-sonuclar.zip dosyasını Masaüstüne koyun."; exit 1 }
        if (-not (Test-Path (Join-Path $Sonuclar 'kaynak.csv'))) { Write-Hata 'sonuclar\kaynak.csv yok (ölçüm sırasında izleme çalışmamış).'; exit 1 }
        if ($null -eq $SaatFarkiMs) {
            $saat = Join-Path $Sonuclar 'saat_farki.csv'
            if (-not (Test-Path $saat)) { Write-Hata 'sonuclar\saat_farki.csv yok; -SaatFarkiMs ile verin.'; exit 1 }
            $olcumler = @(Import-Csv $saat | Where-Object { $_.etiket -like 'olcum-*' })
            if ($olcumler.Count -eq 0) { $olcumler = @(Import-Csv $saat) }
            $olcumler | Format-Table -AutoSize
            $SaatFarkiMs = ($olcumler | ForEach-Object { [double]::Parse($_.fark_ms, [Globalization.CultureInfo]::InvariantCulture) } | Measure-Object -Average).Average
        }
        $farkMetni = ([double]$SaatFarkiMs).ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
        Write-Host "Ölçülen saat farkı: $farkMetni ms (arama merkezi; her koşunun farkı kendi verisinden kestiriliyor)"
        $port = Get-EnvDegeri 'POSTGRES_PORT'
        if (-not $port) { $port = '5432' }
        $env:DENEY3_DB = 'Host=127.0.0.1;Port={0};Database={1};Username={2};Password={3}' -f `
            $port, (Get-EnvDegeri 'POSTGRES_DB'), (Get-EnvDegeri 'POSTGRES_USER'), (Get-EnvDegeri 'POSTGRES_PASSWORD')
        try {
            & $Python (Join-Path $Load 'analiz.py') --sonuclar $Sonuclar --kaynak (Join-Path $Sonuclar 'kaynak.csv') "--saat-farki-ms=$farkMetni" --saat-farki-kosu
        } finally { Remove-Item Env:\DENEY3_DB }
        if ($LASTEXITCODE -eq 0) { Write-Tamam "Çıktılar: $(Join-Path $Sonuclar 'analiz')"; Invoke-Item (Join-Path $Sonuclar 'analiz') }
    }
}
