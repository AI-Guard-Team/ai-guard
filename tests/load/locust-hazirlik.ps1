<#
.SYNOPSIS
Deney 3 (A6): Locust bilgisayarında (Ayşenur) kurulum, denetim ve koşular. Ayrıntı: OLCUM-GUNU.md.

.DESCRIPTION
Adımlar sırayla çalıştırılır; her biri yeniden çalıştırılabilir:
  kontrol  Python, sanal ortam, paketler, videolar, sunucuya erişim, saat farkı, uyku ayarı (şifre istemez)
  adaylar  50 sanal adayın biyometrik rızası ve kayıt fotoğrafı (bir kez)
  deneme   10 adaylık kısa deneme koşusu ve sonucunun denetimi
  olcum    60 koşu (8-9 saat); önce ve sonra saat farkı ölçülür
  saat     Yalnızca saat farkı ölçümü (sonuclar\saat_farki.csv'ye eklenir)

Şifre (sunucudaki Seed__DefaultPassword) her seferinde gizli olarak sorulur; dosyaya ya da geçmişe yazılmaz.

.EXAMPLE
powershell -ExecutionPolicy Bypass -File .\locust-hazirlik.ps1 -Sunucu 192.168.1.23 -Adim kontrol
#>
param(
    [Parameter(Mandatory = $true)][string]$Sunucu,
    [string]$Videolar = 'E:\deney3',
    [ValidateSet('kontrol', 'adaylar', 'deneme', 'olcum', 'saat')][string]$Adim = 'kontrol'
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$Api = "http://${Sunucu}:8080"
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Sonuclar = Join-Path $PSScriptRoot 'sonuclar'
$VideoUzantilari = @('.mp4', '.mkv', '.webm', '.avi', '.mov')

function Write-Tamam([string]$m) { Write-Host "  [TAMAM] $m" -ForegroundColor Green }
function Write-Uyari([string]$m) { Write-Host "  [UYARI] $m" -ForegroundColor Yellow }
function Stop-Hata([string]$m) { Write-Host "  [HATA]  $m" -ForegroundColor Red; exit 1 }
function Write-Baslik([string]$m) { Write-Host ""; Write-Host "== $m" -ForegroundColor Cyan }

function Test-Python {
    Write-Baslik 'Python 3.11 ve sanal ortam'
    # Windows PowerShell 5.1'de yerel komutun stderr'i 'Stop' ile hataya dönüşüyor; burada kendimiz denetliyoruz.
    $ErrorActionPreference = 'Continue'
    $surum = & py -3.11 --version 2>$null
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Python 3.11 yok. python.org/downloads adresinden 3.11 kurun ("py launcher" seçili kalsın).' }
    Write-Tamam $surum
    if (-not (Test-Path $Python)) {
        & py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { Stop-Hata 'Sanal ortam (.venv) kurulamadı.' }
    }
    & $Python -m pip install --disable-pip-version-check -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Paketler kurulamadı (internet bağlantısını kontrol edin).' }
    Write-Tamam 'Paketler kurulu (.venv)'
}

function Test-Videolar {
    Write-Baslik "Videolar ($Videolar)"
    if (-not (Test-Path $Videolar)) { Stop-Hata "$Videolar yok. VeraCrypt kasasını E: olarak bağlayın ya da -Videolar ile doğru klasörü verin." }
    $dosyalar = @(Get-ChildItem $Videolar -File | Where-Object { $VideoUzantilari -contains $_.Extension.ToLower() })
    if ($dosyalar.Count -eq 0) { Stop-Hata 'Klasörde video yok.' }
    $dosyalar | ForEach-Object { Write-Host ("    {0}  ({1:N0} MB)" -f $_.Name, ($_.Length / 1MB)) }
    if ($dosyalar.Count -ne 10) { Write-Uyari "$($dosyalar.Count) video var, plan 10 video. Betik klasördeki bütün videoları kullanır." }
    else { Write-Tamam '10 video' }
}

function Test-Sunucu {
    Write-Baslik "Sunucuya erişim ($Api)"
    try {
        $yanit = Invoke-WebRequest "$Api/health" -UseBasicParsing -TimeoutSec 5
        Write-Tamam "/health $($yanit.StatusCode)"
    } catch {
        Stop-Hata ("Sunucuya ulaşılamadı: $($_.Exception.Message)`n" +
            "          Yağmur'un bilgisayarında: aynı ağda mı, ağ profili Özel mi, Docker açık mı (sunucu-hazirlik.ps1 kontrol)?")
    }
}

function Get-SaatFarki {
    # w32tm çıktısı: "21:14:12, +00.0123456s" -> sunucu saati eksi bu bilgisayarın saati.
    $ErrorActionPreference = 'Continue'
    $cikti = & w32tm /stripchart /computer:$Sunucu /samples:10 /dataonly 2>&1
    $degerler = @()
    foreach ($satir in $cikti) {
        if ("$satir" -match ',\s*([+-]\d+\.\d+)s') {
            $degerler += [double]::Parse($Matches[1], [Globalization.CultureInfo]::InvariantCulture) * 1000
        }
    }
    if ($degerler.Count -lt 5) {
        Stop-Hata ("Saat farkı ölçülemedi (sunucu NTP sorusuna yanıt vermedi). Yağmur: sunucu-hazirlik.ps1 kontrol.`n" + ($cikti -join "`n"))
    }
    return ($degerler | Measure-Object -Average).Average
}

function Save-SaatFarki([string]$etiket) {
    Write-Baslik "Saat farkı ($etiket)"
    $ms = Get-SaatFarki
    Write-Host ("    Sunucu saati - bu bilgisayar: {0:N1} ms" -f $ms)
    if ([math]::Abs($ms) -gt 200) {
        Write-Uyari 'Fark 200 ms''den büyük. İki bilgisayarda da Ayarlar > Saat ve dil > "Şimdi eşitle", sonra yeniden ölçün.'
    } else { Write-Tamam 'Fark kabul edilebilir' }
    New-Item -ItemType Directory -Force $Sonuclar | Out-Null
    $dosya = Join-Path $Sonuclar 'saat_farki.csv'
    if (-not (Test-Path $dosya)) { 'zaman,etiket,fark_ms' | Out-File $dosya -Encoding utf8 }
    $satir = '{0},{1},{2}' -f (Get-Date -Format s), $etiket, $ms.ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
    Add-Content $dosya $satir -Encoding utf8
    Write-Tamam "sonuclar\saat_farki.csv'ye yazıldı"
}

function Set-Uyku {
    Write-Baslik 'Güç ve uyku'
    & powercfg /change standby-timeout-ac 0
    & powercfg /change hibernate-timeout-ac 0
    Write-Tamam 'Prizdeyken uyku kapatıldı (eski hâline: powercfg /change standby-timeout-ac 30)'
    $pil = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue
    if ($pil -and $pil.BatteryStatus -ne 2) { Write-Uyari 'Bilgisayar prizde değil gibi görünüyor; ölçüm boyunca prize takın.' }
    elseif ($pil) { Write-Tamam 'Prizde' }
}

function Set-Sifre {
    if ($env:DENEY3_SIFRE) { return }
    $gizli = Read-Host 'Sanal adayların şifresi (Yağmur''un verdiği Seed__DefaultPassword)' -AsSecureString
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($gizli)
    try { $env:DENEY3_SIFRE = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
    if (-not $env:DENEY3_SIFRE) { Stop-Hata 'Şifre boş.' }
}

function Test-Hazir {
    if (-not (Test-Path $Python)) { Stop-Hata 'Önce "-Adim kontrol" çalıştırın.' }
}

switch ($Adim) {
    'kontrol' {
        Test-Python
        Test-Videolar
        Test-Sunucu
        Save-SaatFarki 'kontrol'
        Set-Uyku
        Write-Host ''
        Write-Host 'Kontrol bitti. Sıradaki: -Adim adaylar' -ForegroundColor Cyan
    }
    'adaylar' {
        Test-Hazir; Test-Sunucu; Set-Sifre
        Write-Baslik '50 sanal adayın rızası ve kayıt fotoğrafı'
        & $Python hazirla.py adaylar --api $Api --videolar $Videolar --adaylar 50
        if ($LASTEXITCODE -ne 0) { Stop-Hata 'hazirla.py adaylar başarısız (mesaj yukarıda). "tek ve net yüz bulunamadı" ise o videonun ilk 10 sn''si yüz göstermiyor.' }
        Write-Tamam 'Adaylar hazır. Sıradaki: -Adim deneme'
    }
    'deneme' {
        Test-Hazir; Test-Sunucu; Set-Sifre
        $klasor = Join-Path $PSScriptRoot ('sonuclar-deneme\' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
        Write-Baslik 'Deneme koşusu: 10 aday, saniyede 1 kare, 60 sn ölçüm (en fazla 7 dk)'
        $sinav = (& $Python hazirla.py sinav --api $Api --adaylar 10 --ad 'Deney 3 deneme' | Select-Object -Last 1).Trim()
        if ($LASTEXITCODE -ne 0 -or -not $sinav) { Stop-Hata 'Deneme sınavı oluşturulamadı.' }
        Write-Host "    Sınav: $sinav"
        & $Python -m locust -f locustfile.py --headless -u 10 -r 10 --run-time 7m --host $Api `
            --sinav-id $sinav --kare-hizi 1 --videolar $Videolar --olcum-sn 60 --cikti $klasor
        $adaylar = @(Import-Csv (Join-Path $klasor 'adaylar.csv'))
        $hatali = @($adaylar | Where-Object { $_.hata })
        $olcum = Get-Content (Join-Path $klasor 'olcum.json') -Raw -Encoding utf8 | ConvertFrom-Json
        Write-Baslik 'Deneme sonucu'
        Write-Host "    Hazır aday: $($olcum.hazir) / 10; kurulum hatası: $($hatali.Count)"
        $hatali | ForEach-Object { Write-Host "    $($_.eposta): $($_.hata)" -ForegroundColor Red }
        if ($hatali.Count -gt 0 -or $olcum.hazir -ne 10) { Stop-Hata "Deneme başarısız; ayrıntı $klasor. Ölçüme geçmeyin, Yağmur'a haber verin." }
        $gonderilen = ($adaylar | Measure-Object -Property gonderilen_kare -Sum).Sum
        Write-Tamam "Deneme başarılı ($gonderilen kare gönderildi). Sıradaki: -Adim olcum"
    }
    'olcum' {
        Test-Hazir; Test-Sunucu; Set-Sifre
        Save-SaatFarki 'olcum-oncesi'
        Write-Baslik '60 koşu başlıyor (8-9 saat). Bu pencereyi kapatmayın, bilgisayarda başka iş yapmayın.'
        & $Python kosu.py --api $Api --videolar $Videolar --sonuclar $Sonuclar
        $kod = $LASTEXITCODE
        Save-SaatFarki 'olcum-sonrasi'
        $biten = @(Get-ChildItem $Sonuclar -Directory | Where-Object { Test-Path (Join-Path $_.FullName 'kosu.json') }).Count
        Write-Host "    Tamamlanan koşu: $biten / 60"
        if ($kod -ne 0 -or $biten -lt 60) { Stop-Hata 'Koşular yarıda kaldı. Aynı komutu yeniden çalıştırın; bitenler atlanır.' }
        Write-Tamam 'Ölçüm bitti. tests\load\sonuclar klasörünü zipleyip Yağmur''a verin.'
    }
    'saat' { Save-SaatFarki 'elle' }
}
