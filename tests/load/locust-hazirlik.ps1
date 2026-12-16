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
    [string]$Videolar = 'E:\deney3',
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

function Test-Videolar {
    Write-Baslik "Videolar ($Videolar)"
    if (-not (Test-Path $Videolar)) { Stop-Hata "$Videolar yok. VeraCrypt kasasını E: olarak bağlayın, sonra yeniden çalıştırın." }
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

function Test-Giris([string]$sifre) {
    $govde = [Text.Encoding]::UTF8.GetBytes((@{ email = $Yonetici; password = $sifre } | ConvertTo-Json))
    try {
        Invoke-RestMethod -Method Post -Uri "$script:Api/api/auth/login" -ContentType 'application/json; charset=utf-8' -Body $govde -TimeoutSec 10 | Out-Null
        return $true
    } catch { return $false }
}

function ConvertTo-DuzMetin([Security.SecureString]$gizli) {
    $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($gizli)
    try { return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr) }
    finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr) }
}

function Set-Sifre {
    Write-Baslik 'Sanal adayların şifresi'
    if (Test-Path $SifreDosyasi) {
        try {
            $sifre = ConvertTo-DuzMetin ((Get-Content $SifreDosyasi -Raw).Trim() | ConvertTo-SecureString)
            if (Test-Giris $sifre) { $env:DENEY3_SIFRE = $sifre; Write-Tamam 'Kayıtlı şifre geçerli'; return }
        } catch { }
        Remove-Item $SifreDosyasi -Force
        Write-Uyari 'Kayıtlı şifre geçersiz; yeniden sorulacak.'
    }
    foreach ($deneme in 1..3) {
        $gizli = Read-Host 'Şifre (Yağmur''un söylediği Seed__DefaultPassword; yazarken görünmez)' -AsSecureString
        $sifre = ConvertTo-DuzMetin $gizli
        if ($sifre -and (Test-Giris $sifre)) {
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
        Stop-Hata ("Saat farkı ölçülemedi (sunucu NTP sorusuna yanıt vermedi). Yağmur'un DENEY3-SUNUCU.cmd ekranında 'Saat sunucusu' TAMAM mı?`n" + ($cikti -join "`n"))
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

function Set-Uyku {
    Write-Baslik 'Güç ve uyku'
    & powercfg /change standby-timeout-ac 0
    & powercfg /change hibernate-timeout-ac 0
    # Ekran kapanınca bazı dizüstüler (Modern Standby) ağ bağlantısını kısabiliyor; kapak kapanınca uyumasın.
    & powercfg /change monitor-timeout-ac 0
    & powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0
    & powercfg /setactive SCHEME_CURRENT
    Write-Tamam 'Prizdeyken uyku ve ekran kapanması kapalı, kapak kapanınca hiçbir şey yapmaz (yine de kapağı açık bırakın)'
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
    Write-Baslik '50 sanal adayın rızası ve kayıt fotoğrafı (hazır olanlar atlanır)'
    & $Python hazirla.py adaylar --api $script:Api --videolar $Videolar --adaylar 50
    if ($LASTEXITCODE -ne 0) { Stop-Hata 'Sanal adaylar hazırlanamadı (mesaj yukarıda). "tek ve net yüz bulunamadı" ise o videonun ilk 10 sn''si yüz göstermiyor; Yağmur''a haber verin.' }
    Write-Tamam '50 aday hazır'
}

function Invoke-Deneme {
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
        if (Test-Path $Depo) { Remove-Item $Depo -Recurse -Force }
        & powercfg /change standby-timeout-ac 30
        & powercfg /change monitor-timeout-ac 10
        & powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 1
        & powercfg /setactive SCHEME_CURRENT
        Write-Tamam 'Kayıtlı şifre ve sunucu adresi silindi; uyku 30 dk, ekran 10 dk, kapak kapanınca uyku.'
    }
}
