# Bilgisayar açıkken çalışır (Windows Görev Zamanlayıcı: oturum açılınca + 2 saatte bir).
# Bugün + 2 günün Shorts sürümlerinden biri eksikse GitHub'daki üretimi başlatır.
# Bilgisayar kapalıyken GitHub kendi zamanlamasıyla (günde 4 deneme) üretmeye devam eder;
# bu betik yalnızca ek güvence. Anahtar saklamaz: Git'in kayıtlı GitHub oturumunu kullanır.
$ErrorActionPreference = 'Stop'
$depo = 'Avmatik/avmatik-shorts'
$gunluk = Join-Path $PSScriptRoot 'tampon-tetik.log'
function Yaz($m) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $m" | Add-Content -Path $gunluk -Encoding utf8 }

try {
    # PowerShell 5.1'in boru hattı git'e satırları bozuk iletiyor; Git'in kendi bash'i üzerinden okunur
    $cred = & "$env:ProgramFiles\Git\bin\bash.exe" -c "printf 'protocol=https\nhost=github.com\n\n' | git credential fill"
    $token = "$(($cred | Where-Object { $_ -like 'password=*' } | Select-Object -First 1) -replace '^password=', '')".Trim()
    if (-not $token) { Yaz 'GitHub oturumu bulunamadı'; exit 1 }
    $h = @{ Authorization = "Bearer $token"; Accept = 'application/vnd.github+json'; 'User-Agent' = 'avmatik-tampon' }

    $tr = [System.TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow, 'Turkey Standard Time')
    $var = (Invoke-RestMethod "https://api.github.com/repos/$depo/releases?per_page=100" -Headers $h).tag_name
    $eksik = 0..2 | ForEach-Object { 'gun-' + $tr.AddDays($_).ToString('yyyy-MM-dd') } | Where-Object { $var -notcontains $_ }
    if (-not $eksik) { Yaz 'Tampon tam (3 gün hazır)'; exit 0 }

    $calisan = (Invoke-RestMethod "https://api.github.com/repos/$depo/actions/runs?per_page=5" -Headers $h).workflow_runs |
        Where-Object { $_.status -in 'queued', 'in_progress' }
    if ($calisan) { Yaz "Eksik: $($eksik -join ', ') — üretim zaten sürüyor"; exit 0 }

    Invoke-RestMethod "https://api.github.com/repos/$depo/actions/workflows/gunluk-shorts.yml/dispatches" -Method Post `
        -Headers $h -Body '{"ref":"main"}' -ContentType 'application/json' | Out-Null
    Yaz "Eksik: $($eksik -join ', ') — üretim başlatıldı"
} catch {
    Yaz "HATA: $($_.Exception.Message)"
    exit 1
}
