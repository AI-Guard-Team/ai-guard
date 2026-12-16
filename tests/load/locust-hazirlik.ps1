<#
.SYNOPSIS
Deney 3 (A6): Locust bilgisayarında (Ayşenur) kurulum, denetim ve koşular. Ayrıntı: OLCUM-GUNU.md.

.DESCRIPTION
Normalde çift tıklanan iki dosyayla çalışır:
  DENEY3-KURULUM.cmd  (-Adim kurulum) Bir kez: paketler, videolar, 50 sanal aday, deneme koşusu. Hotspot'ta da olur.
  DENEY3-OLCUM.cmd    (-Adim hepsi)   Ölçüm günü: denetim, eksik kurulum adımları, 60 koşu. Ev ağında.

Diğer adımlar (elle): kontrol, adaylar, deneme, olcum, saat, temizle.
Sunucu verilmezse yerel ağda 8080'de AI-Guard API'si aranır; bulunan adres hatırlanır.
Şifre (sunucudaki Seed__DefaultPassword) ilk seferde sorulur, sunucuda doğrulanır ve bu Windows hesabına bağlı
şifreli bir dosyada (%LOCALAPPDATA%\AIGuard-Deney3, DPAPI) tutulur; deneyden sonra "-Adim temizle" siler.
#>
param(
    [string]$Sunucu = '',
    # Verilmezse bütün sürücülerde \deney3 klasörü aranır (VeraCrypt kasası E: dışında bir harfte olabilir).
    [string]$Videolar = '',
    [ValidateSet('hepsi', 'kurulum', 'kontrol', 'adaylar', 'deneme', 'olcum', 'saat', 'temizle')][string]$Adim = 'hepsi'
)

$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
$Python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$Sonuclar = Join-Path $PSScriptRoot 'sonuclar'
$DenemeIsareti = Join-Path $PSScriptRoot 'sonuclar-deneme\BASARILI.txt'
$Depo = Join-Path $env:LOCALAPPDATA 'AIGuard-Deney3'
$SunucuDosyasi = Join-Path $Depo 'sunucu.txt'
$SifreDosyasi = Join-Path $Depo 'sifre.dat'
$Yonetici = 'admin@aiguard.local'
$VideoUzantilari = @('.mp4', '.mkv', '.webm', '.avi', '.mov')
$script:Api = ''

function Write-Tamam([string]$m) { Write-Host "  [TAMAM] $m" -ForegroundColor Green }
function Write-Uyari([string]$m) { Write-Host "  [UYARI] $m" -ForegroundColor Yellow }
function Stop-Hata([string]$m) { Write-Host "  [HATA]  $m" -ForegroundColor Red; exit 1 }
function Write-Baslik([string]$m) { Write-Host ""; Write-Host "== $m" -ForegroundColor Cyan }

function Test-Python {
    Write-Baslik 'Python 3.11 ve sanal ortam'
    # Windows PowerShell 5.1'de yerel komutun stderr'i 'Stop' ile hataya dönüşüyor; burada kendimiz denetliyoruz.
    $ErrorActionPreference = 'Continue'
    $surum = & py -3.11 --version 2>$null
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Python 3.11 yok. python.org/downloads adresinden 3.11 kurun ("py launcher" seçili kalsın), sonra yeniden çalıştırın.' }
    Write-Tamam $surum
    if (-not (Test-Path $Python)) {
        & py -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) { Stop-Hata 'Sanal ortam (.venv) kurulamadı.' }
    }
    & $Python -m pip install --disable-pip-version-check -q -r requirements.txt
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Paketler kurulamadı (internet bağlantısını kontrol edin).' }
    Write-Tamam 'Paketler kurulu (.venv)'
}

function Find-VideoKlasoru {
    # -Videolar verildiyse o; yoksa sürücülerin kökündeki ilk "deney3" klasörü (içinde video olan).
    if ($Videolar) { return $Videolar }
    foreach ($surucu in Get-PSDrive -PSProvider FileSystem) {
        $aday = Join-Path $surucu.Root 'deney3'
        if (-not (Test-Path $aday -ErrorAction SilentlyContinue)) { continue }
        $var = @(Get-ChildItem $aday -File -ErrorAction SilentlyContinue | Where-Object { $VideoUzantilari -contains $_.Extension.ToLower() })
        if ($var.Count -gt 0) { return $aday }
    }
    return ''
}

function Test-Videolar {
    if (-not $Videolar) { Stop-Hata 'Hiçbir sürücüde \deney3 klasörü bulunamadı. VeraCrypt kasasını bağlayın (harf önemli değil), sonra yeniden çalıştırın.' }
    Write-Baslik "Videolar ($Videolar)"
    if (-not (Test-Path $Videolar)) { Stop-Hata "$Videolar yok. VeraCrypt kasasını bağlayın, sonra yeniden çalıştırın." }
    $dosyalar = @(Get-ChildItem $Videolar -File | Where-Object { $VideoUzantilari -contains $_.Extension.ToLower() })
    if ($dosyalar.Count -eq 0) { Stop-Hata 'Klasörde video yok.' }
    $dosyalar | ForEach-Object { Write-Host ("    {0}  ({1:N0} MB)" -f $_.Name, ($_.Length / 1MB)) }
    if ($dosyalar.Count -ne 10) { Write-Uyari "$($dosyalar.Count) video var, plan 10 video. Betik klasördeki bütün videoları kullanır." }
    else { Write-Tamam '10 video' }
}

function Get-YerelIp {
    $yapi = Get-NetIPConfiguration | Where-Object { $_.IPv4DefaultGateway -and $_.NetAdapter.Status -eq 'Up' } | Select-Object -First 1
    if (-not $yapi) { return $null }
    return @($yapi.IPv4Address)[0].IPAddress
}

function Test-AIGuard([string]$ip) {
    try {
        $yanit = Invoke-WebRequest "http://${ip}:8080/health" -UseBasicParsing -TimeoutSec 3
        return ($yanit.StatusCode -eq 200 -and "$($yanit.Content)".Trim() -eq 'Healthy')
    } catch { return $false }
}

function Search-Sunucu {
    # Yerel /24 ağında 8080'i açık ve /health'i "Healthy" dönen makine; yoksa $null (betiği kapatmaz).
    $yerel = Get-YerelIp
    if (-not $yerel) { return $null }
    $on = $yerel.Substring(0, $yerel.LastIndexOf('.') + 1)
    Write-Host "    ${on}0/24 ağında 8080 portu taranıyor..."
    $denemeler = @()
    foreach ($i in 1..254) {
        $ip = "$on$i"
        if ($ip -eq $yerel) { continue }
        $istemci = New-Object System.Net.Sockets.TcpClient
        $denemeler += [pscustomobject]@{ Ip = $ip; Istemci = $istemci; Is = $istemci.ConnectAsync($ip, 8080) }
    }
    Start-Sleep -Milliseconds 1500
    $acik = @($denemeler | Where-Object { $_.Is.Status -eq 'RanToCompletion' } | ForEach-Object { $_.Ip })
    $denemeler | ForEach-Object { $_.Istemci.Dispose() }
    foreach ($ip in $acik) { if (Test-AIGuard $ip) { return $ip } }
    return $null
}

function Set-SunucuAdresi([string]$ip) {
    New-Item -ItemType Directory -Force $Depo | Out-Null
    Set-Content $SunucuDosyasi $ip
    $script:Api = "http://${ip}:8080"
    $script:SunucuIp = $ip
}

function Find-Sunucu {
    Write-Baslik 'Sunucu (Yağmur''un bilgisayarı)'
    if ($Sunucu) {
        if (-not (Test-AIGuard $Sunucu)) { Stop-Hata "http://${Sunucu}:8080 yanıt vermiyor." }
        $bulunan = $Sunucu
    } else {
        $bulunan = $null
        if (Test-Path $SunucuDosyasi) {
            $onceki = (Get-Content $SunucuDosyasi -Raw).Trim()
            if ($onceki -and (Test-AIGuard $onceki)) { $bulunan = $onceki }
        }
        if (-not $bulunan) { $bulunan = Search-Sunucu }
        if (-not $bulunan) {
            Stop-Hata ("Ağda AI-Guard sunucusu bulunamadı. Yağmur'un bilgisayarı aynı ağda mı ve DENEY3-SUNUCU.cmd 'SUNUCU HAZIR' dedi mi?`n" +
                "          IP'yi biliyorsanız: locust-hazirlik.ps1 -Sunucu <IP> -Adim $Adim")
        }
    }
    Set-SunucuAdresi $bulunan
    Write-Tamam "Sunucu: $script:Api"
}

function Confirm-Sunucu {
    # Ağ değiştiyse (ör. hotspot'tan ev ağına) kayıtlı adres artık geçersiz; yeniden bulunur.
    if ($script:SunucuIp -and (Test-AIGuard $script:SunucuIp)) { return }
    if ($Sunucu) { Stop-Hata "http://${Sunucu}:8080 yanıt vermiyor." }
    Write-Uyari 'Sunucuya eski adresten ulaşılamıyor (ağ değişmiş olabilir); yeniden aranıyor.'
    $yeni = Search-Sunucu
    if (-not $yeni) { Stop-Hata "Ağda AI-Guard sunucusu bulunamadı. Yağmur'un bilgisayarı aynı ağda mı, DENEY3-SUNUCU.cmd 'SUNUCU HAZIR' dedi mi?" }
    Set-SunucuAdresi $yeni
    Write-Tamam "Sunucu: $script:Api"
}

function Test-Giris([string]$sifre) {
    # Sonuç: dogru (200), yanlis (401/400), kilitli (429: 5 hatalı denemede 15 dk kilit ya da hız sınırı),
    # ulasilamadi (ağ hatası, zaman aşımı, 5xx). Ağ hatası "şifre yanlış" sayılmaz.
    $govde = [Text.Encoding]::UTF8.GetBytes((@{ email = $Yonetici; password = $sifre } | ConvertTo-Json))
    try {
        Invoke-RestMethod -Method Post -Uri "$script:Api/api/auth/login" -ContentType 'application/json; charset=utf-8' -Body $govde -TimeoutSec 10 | Out-Null
        return 'dogru'
    } catch {
        $kod = $null
        if ($_.Exception.Response) { $kod = [int]$_.Exception.Response.StatusCode }
        if ($kod -eq 401 -or $kod -eq 400) { return 'yanlis' }
        if ($kod -eq 429) { return 'kilitli' }
        return 'ulasilamadi'
    }
}

function Test-GirisSunucuyla([string]$sifre) {
    # Sunucuya ulaşılamazsa adresi yenileyip bir kez daha dener.
    $sonuc = Test-Giris $sifre
    if ($sonuc -eq 'ulasilamadi') { Confirm-Sunucu; $sonuc = Test-Giris $sifre }
    if ($sonuc -eq 'ulasilamadi') { Stop-Hata "Sunucuya ulaşılamadı ($script:Api). Şifre denenemedi; Yağmur'un bilgisayarını kontrol edin." }
    if ($sonuc -eq 'kilitli') { Stop-Hata 'Yönetici hesabı çok fazla hatalı deneme yüzünden 15 dk kilitli. 15 dk bekleyip yeniden çalıştırın.' }
    return $sonuc
}

function ConvertTo-DuzMetin([Security.SecureString]$gizli) {
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($gizli)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

function Set-Sifre {
    Write-Baslik 'Sanal adayların şifresi'
    Confirm-Sunucu
    if (Test-Path $SifreDosyasi) {
        $sifre = $null
        try { $sifre = ConvertTo-DuzMetin ((Get-Content $SifreDosyasi -Raw).Trim() | ConvertTo-SecureString) } catch { }
        if ($sifre -and (Test-GirisSunucuyla $sifre) -eq 'dogru') { $env:DENEY3_SIFRE = $sifre; Write-Tamam 'Kayıtlı şifre geçerli'; return }
        Remove-Item $SifreDosyasi -Force
        Write-Uyari 'Kayıtlı şifre sunucuda reddedildi; yeniden sorulacak.'
    }
    # 3 deneme: API 5 hatalı denemede hesabı 15 dk kilitliyor.
    foreach ($deneme in 1..3) {
        $gizli = Read-Host 'Şifre (Yağmur''un söylediği Seed__DefaultPassword; yazarken görünmez)' -AsSecureString
        $sifre = ConvertTo-DuzMetin $gizli
        if (-not $sifre) { Write-Uyari 'Şifre boş.'; continue }
        if ((Test-GirisSunucuyla $sifre) -eq 'dogru') {
            New-Item -ItemType Directory -Force $Depo | Out-Null
            ConvertFrom-SecureString $gizli | Set-Content $SifreDosyasi
            $env:DENEY3_SIFRE = $sifre
            Write-Tamam 'Şifre doğru; bu bilgisayarda şifreli olarak saklandı, bir daha sorulmayacak.'
            return
        }
        Write-Uyari 'Şifre yanlış.'
    }
    Stop-Hata 'Şifre üç kez yanlış girildi.'
}

function Get-SaatFarki {
    # w32tm çıktısı: "21:14:12, +00.0123456s" -> sunucu saati eksi bu bilgisayarın saati.
    $ErrorActionPreference = 'Continue'
    $cikti = & w32tm /stripchart /computer:$script:SunucuIp /samples:10 /dataonly 2>&1
    $degerler = @()
    foreach ($satir in $cikti) {
        if ("$satir" -match ',\s*([+-]\d+\.\d+)s') {
            $degerler += [double]::Parse($Matches[1], [Globalization.CultureInfo]::InvariantCulture) * 1000
        }
    }
    if ($degerler.Count -lt 5) {
        Stop-Hata ("Saat farkı ölçülemedi (sunucu NTP sorusuna yanıt vermedi). Çoğunlukla Yağmur'un bilgisayarında ağ profili Ortak (Public):`n" +
            "          Yağmur DENEY3-SUNUCU.cmd'yi yeniden çalıştırsın ve yönetici izninde Evet desin (ağı Özel yapar).`n" + ($cikti -join "`n"))
    }
    return ($degerler | Measure-Object -Average).Average
}

function Save-SaatFarki([string]$etiket) {
    Write-Baslik "Saat farkı ($etiket)"
    $ms = Get-SaatFarki
    Write-Host ("    Sunucu saati - bu bilgisayar: {0:N1} ms" -f $ms)
    if ([math]::Abs($ms) -gt 200) {
        Write-Uyari 'Fark 200 ms''den büyük. İki bilgisayarda da Ayarlar > Saat ve dil > "Şimdi eşitle", sonra yeniden çalıştırın.'
    } else { Write-Tamam 'Fark kabul edilebilir' }
    New-Item -ItemType Directory -Force $Sonuclar | Out-Null
    $dosya = Join-Path $Sonuclar 'saat_farki.csv'
    if (-not (Test-Path $dosya)) { 'zaman,etiket,fark_ms' | Out-File $dosya -Encoding utf8 }
    $satir = '{0},{1},{2}' -f (Get-Date -Format s), $etiket, $ms.ToString('0.0', [Globalization.CultureInfo]::InvariantCulture)
    Add-Content $dosya $satir -Encoding utf8
}

# Prizdeyken (AC) değiştirilen güç ayarları: alt grup, ayar, deney değeri. Wi-Fi: Kablosuz Bağdaştırıcı > Güç Tasarrufu.
$GucAyarlari = @(
    @{ Ad = 'uyku'; Alt = 'SUB_SLEEP'; Ayar = 'STANDBYIDLE'; Deger = 0 },
    @{ Ad = 'hazirda_bekletme'; Alt = 'SUB_SLEEP'; Ayar = 'HIBERNATEIDLE'; Deger = 0 },
    @{ Ad = 'ekran'; Alt = 'SUB_VIDEO'; Ayar = 'VIDEOIDLE'; Deger = 0 },
    @{ Ad = 'kapak'; Alt = 'SUB_BUTTONS'; Ayar = 'LIDACTION'; Deger = 0 },
    @{ Ad = 'wifi_tasarruf'; Alt = '19cbb8fa-5279-450e-9fac-8a3d5fedd0c1'; Ayar = '12bbebe6-58d6-4636-95bb-3217ef867c1a'; Deger = 0 }
)
$GucYedegi = Join-Path $Depo 'guc-yedek.json'

function Get-GucDegeri([string]$alt, [string]$ayar) {
    $ErrorActionPreference = 'Continue'
    $satir = & powercfg /q SCHEME_CURRENT $alt $ayar 2>$null | Select-String 'Current AC Power Setting Index: (0x[0-9a-fA-F]+)'
    if ($satir) { return [Convert]::ToInt32($satir.Matches[0].Groups[1].Value, 16) }
    return $null
}

function Set-Uyku {
    Write-Baslik 'Güç ve uyku'
    $ErrorActionPreference = 'Continue'
    # Eski değerler yalnızca deney ayarı henüz yapılmamışken saklanır; "-Adim temizle" bunları geri yükler.
    if (-not (Test-Path $GucYedegi) -and (Get-GucDegeri 'SUB_SLEEP' 'STANDBYIDLE') -ne 0) {
        $yedek = @{}
        foreach ($g in $GucAyarlari) { $yedek[$g.Ad] = Get-GucDegeri $g.Alt $g.Ayar }
        New-Item -ItemType Directory -Force $Depo | Out-Null
        $yedek | ConvertTo-Json | Set-Content $GucYedegi -Encoding utf8
        Write-Tamam "Eski güç ayarları saklandı ($GucYedegi)"
    }
    # Ekran kapanınca bazı dizüstüler (Modern Standby) ağ bağlantısını kısabiliyor; kapak kapanınca uyumasın.
    foreach ($g in $GucAyarlari) { & powercfg /setacvalueindex SCHEME_CURRENT $g.Alt $g.Ayar $g.Deger 2>$null }
    & powercfg /setactive SCHEME_CURRENT
    Write-Tamam 'Prizdeyken uyku, hazırda bekletme ve ekran kapanması kapalı; kapak kapanınca bir şey olmaz; Wi-Fi güç tasarrufu kapalı'
    $pil = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue
    if ($pil -and $pil.BatteryStatus -ne 2) { Write-Uyari 'Bilgisayar prizde değil gibi görünüyor; prize takın.' }
    elseif ($pil) { Write-Tamam 'Prizde' }
}

function Invoke-Kontrol {
    Test-Python
    Test-Videolar
    Find-Sunucu
    Save-SaatFarki 'kontrol'
    Set-Uyku
}

function Invoke-Adaylar {
    Confirm-Sunucu
    Write-Baslik '50 sanal adayın rızası ve kayıt fotoğrafı (hazır olanlar atlanır)'
    & $Python hazirla.py adaylar --api $script:Api --videolar $Videolar --adaylar 50
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Sanal adaylar hazırlanamadı (mesaj yukarıda). "tek ve net yüz bulunamadı" ise o videonun ilk 10 sn''si yüz göstermiyor; Yağmur''a haber verin.' }
    Write-Tamam '50 aday hazır'
}

function Invoke-Deneme {
    Confirm-Sunucu
    $klasor = Join-Path $PSScriptRoot ('sonuclar-deneme\' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    Write-Baslik 'Deneme koşusu: 10 aday, saniyede 1 kare, 60 sn ölçüm (en fazla 7 dk)'
    $sinav = (& $Python hazirla.py sinav --api $script:Api --adaylar 10 --ad 'Deney 3 deneme' | Select-Object -Last 1)
    if ($LASTEXITCODE -ne 0 -or -not $sinav) { Stop-Hata 'Deneme sınavı oluşturulamadı.' }
    $sinav = $sinav.Trim()
    & $Python -m locust -f locustfile.py --headless --only-summary -u 10 -r 10 --run-time 7m --host $script:Api `
        --sinav-id $sinav --kare-hizi 1 --videolar $Videolar --olcum-sn 60 --cikti $klasor
    if (-not (Test-Path (Join-Path $klasor 'olcum.json'))) { Stop-Hata "Deneme sonuç yazmadı ($klasor). Yağmur'a haber verin." }
    $adaylar = @(Import-Csv (Join-Path $klasor 'adaylar.csv'))
    $hatali = @($adaylar | Where-Object { $_.hata })
    $olcum = Get-Content (Join-Path $klasor 'olcum.json') -Raw -Encoding utf8 | ConvertFrom-Json
    Write-Baslik 'Deneme sonucu'
    Write-Host "    Hazır aday: $($olcum.hazir) / 10; kurulum hatası: $($hatali.Count)"
    $hatali | ForEach-Object { Write-Host "    $($_.eposta): $($_.hata)" -ForegroundColor Red }
    if ($hatali.Count -gt 0 -or $olcum.hazir -ne 10) { Stop-Hata "Deneme başarısız; ayrıntı $klasor. Ölçüme geçilmez, Yağmur'a haber verin." }
    $gonderilen = ($adaylar | Measure-Object -Property gonderilen_kare -Sum).Sum
    "$(Get-Date -Format s) $klasor $gonderilen kare" | Set-Content $DenemeIsareti
    Write-Tamam "Deneme başarılı ($gonderilen kare gönderildi)"
}

function Test-Hotspot {
    if ((Get-YerelIp) -like '172.20.10.*') {
        Stop-Hata 'Telefon hotspot''undasınız; ölçüm hotspot''ta yapılmaz (gecikmeye ağ eklenir). Ev ağına bağlanıp yeniden çalıştırın.'
    }
}

function Get-BitenKosular {
    return @(Get-ChildItem $Sonuclar -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName 'kosu.json') })
}

function Move-HataliKosu([IO.DirectoryInfo]$klasor, [string]$neden) {
    # Silinmiyor, ayrı klasöre alınıyor: kosu.py onu yapılmamış sayıp yeniden çalıştırır, analiz görmez.
    $hedef = Join-Path (Join-Path $PSScriptRoot 'sonuclar-hatali') ($klasor.Name + '_' + (Get-Date -Format 'yyyyMMdd-HHmmss'))
    New-Item -ItemType Directory -Force (Split-Path $hedef) | Out-Null
    Move-Item $klasor.FullName $hedef
    Write-Uyari "$($klasor.Name) yeniden yapılacak ($neden); eski hâli $hedef"
}

function Test-KosuSaglam {
    # Locust'un çıkış kodu kullanılmıyor: yükte beklenen 429/409 yanıtları da onu 1 yapıyor.
    foreach ($k in Get-BitenKosular) {
        $olcumDosyasi = Join-Path $k.FullName 'olcum.json'
        if (-not (Test-Path $olcumDosyasi)) { Move-HataliKosu $k 'olcum.json yok, Locust yarıda kapanmış'; continue }
        $kosu = Get-Content (Join-Path $k.FullName 'kosu.json') -Raw -Encoding utf8 | ConvertFrom-Json
        $olcum = Get-Content $olcumDosyasi -Raw -Encoding utf8 | ConvertFrom-Json
        if ($olcum.hazir -lt $kosu.aday) { Move-HataliKosu $k "hazır aday $($olcum.hazir) / $($kosu.aday)" }
    }
}

function Wait-Sunucu {
    # Gece modem ya da sunucu kısa süre giderse sabahı beklemeden kendiliğinden devam etsin.
    $bitis = (Get-Date).AddMinutes(30)
    while ((Get-Date) -lt $bitis) {
        if (Test-AIGuard $script:SunucuIp) { return $true }
        if (-not $Sunucu) {
            $yeni = Search-Sunucu
            if ($yeni) { Set-SunucuAdresi $yeni; Write-Tamam "Sunucu yeni adreste: $script:Api"; return $true }
        }
        Write-Host "    $(Get-Date -Format HH:mm) sunucu yok, 1 dk sonra yeniden denenecek..."
        Start-Sleep 60
    }
    return $false
}

function Invoke-Olcum {
    Test-Hotspot
    Confirm-Sunucu
    Test-KosuSaglam
    Save-SaatFarki 'olcum-oncesi'
    Write-Baslik '60 koşu başlıyor (8-9 saat). Pencereyi kapatmayın, bilgisayarda başka iş yapmayın.'
    foreach ($tur in 1..10) {
        & $Python kosu.py --api $script:Api --videolar $Videolar --sonuclar $Sonuclar
        $kod = $LASTEXITCODE
        if ($kod -eq 0) { break }
        # kosu.py durdu (çoğunlukla sunucuya ulaşılamadı): son biten koşu kesintiden etkilenmiş olabilir.
        Write-Uyari "$(Get-Date -Format HH:mm) koşular durdu (çıkış kodu $kod)."
        $son = Get-BitenKosular | Sort-Object { (Get-Item (Join-Path $_.FullName 'kosu.json')).LastWriteTime } | Select-Object -Last 1
        if ($son) { Move-HataliKosu $son 'kesinti sırasında bitmiş olabilir' }
        if (-not (Wait-Sunucu)) { break }
        Test-KosuSaglam
        Write-Host "    $(Get-Date -Format HH:mm) sunucu geri geldi, kaldığı yerden sürüyor (deneme $($tur + 1))."
    }
    Save-SaatFarki 'olcum-sonrasi'
    $biten = (Get-BitenKosular).Count
    Write-Host "    Tamamlanan koşu: $biten / 60"
    if ($biten -lt 60) { Stop-Hata 'Koşular tamamlanamadı (sunucu 30 dk boyunca gelmedi). Yağmur DENEY3-SUNUCU.cmd, sonra DENEY3-OLCUM.cmd''ye yeniden çift tıklayın; bitenler atlanır.' }
    $zip = Join-Path ([Environment]::GetFolderPath('Desktop')) 'deney3-sonuclar.zip'
    Compress-Archive -Path (Join-Path $Sonuclar '*') -DestinationPath $zip -Force
    Write-Tamam "ÖLÇÜM BİTTİ. Masaüstündeki deney3-sonuclar.zip dosyasını Yağmur'a verin."
}

if ($Adim -notin @('temizle', 'saat')) { $Videolar = Find-VideoKlasoru }

switch ($Adim) {
    'kurulum' {
        Invoke-Kontrol; Set-Sifre; Invoke-Adaylar; Invoke-Deneme
        Write-Host ''; Write-Host 'KURULUM BİTTİ. Ölçüm günü yalnızca DENEY3-OLCUM.cmd çalıştırılacak.' -ForegroundColor Green
    }
    'hepsi' {
        Test-Hotspot
        Invoke-Kontrol; Set-Sifre; Invoke-Adaylar
        if (Test-Path $DenemeIsareti) { Write-Baslik 'Deneme koşusu'; Write-Tamam "Daha önce başarılı: $((Get-Content $DenemeIsareti -Raw).Trim())" }
        else { Invoke-Deneme }
        Invoke-Olcum
    }
    'kontrol' { Invoke-Kontrol }
    'adaylar' { Find-Sunucu; Set-Sifre; Invoke-Adaylar }
    'deneme' { Find-Sunucu; Set-Sifre; Invoke-Deneme }
    'olcum' { Test-Hotspot; Find-Sunucu; Set-Sifre; Invoke-Olcum }
    'saat' { Find-Sunucu; Save-SaatFarki 'elle' }
    'temizle' {
        $ErrorActionPreference = 'Continue'
        if (Test-Path $GucYedegi) {
            $yedek = Get-Content $GucYedegi -Raw -Encoding utf8 | ConvertFrom-Json
            foreach ($g in $GucAyarlari) {
                $eski = $yedek.($g.Ad)
                if ($null -ne $eski) { & powercfg /setacvalueindex SCHEME_CURRENT $g.Alt $g.Ayar $eski 2>$null }
            }
            & powercfg /setactive SCHEME_CURRENT
            Write-Tamam 'Güç ayarları deneyden önceki değerlerine döndü.'
        } else {
            Write-Uyari 'Eski güç ayarlarının yedeği yok (ayarlar betikten önce değiştirilmiş); Ayarlar > Sistem > Güç''ten elle geri alın.'
        }
        if (Test-Path $Depo) { Remove-Item $Depo -Recurse -Force }
        Write-Tamam 'Kayıtlı şifre ve sunucu adresi silindi.'
    }
}
