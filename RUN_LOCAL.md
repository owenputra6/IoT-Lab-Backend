# Jalankan backend XiKea di Windows + ngrok

Backend memakai **dua artefak model yang sudah dilatih**: `backend/models/occupancy_model.joblib` dan `backend/models/time_recommender_model.joblib`. Tidak perlu training ulang. Firmware ESP32 mengirim sensor lewat MQTT langsung ke ThingsBoard; backend menerima panggilan HTTPS dari rule chain ThingsBoard. Ngrok hanya memberi URL publik untuk backend yang masih berjalan di laptop.

## 1. Pindahkan folder dari Downloads

Jalankan di PowerShell. Perintah ini menyalin folder hasil ekstrak, termasuk file yang namanya diawali titik (`.dockerignore`, `.gitignore`), ke folder proyek di profil Windows. Tidak menghapus folder sumber.

```powershell
$src = Join-Path $env:USERPROFILE 'Downloads\XiKea_Cloud_Prototype'
$dst = Join-Path $env:USERPROFILE 'XiKea_Cloud_Prototype'
if (-not (Test-Path (Join-Path $src 'backend\models\occupancy_model.joblib'))) { throw "Folder sumber salah: $src" }
New-Item -ItemType Directory -Force -Path $dst | Out-Null
robocopy $src $dst /E /XD .venv __pycache__ .git
if ($LASTEXITCODE -ge 8) { throw "Penyalinan gagal; kode robocopy: $LASTEXITCODE" }
Set-Location $dst
```

Jika pernah menyalin versi lama ke `$dst`, perintah tersebut memperbarui file yang ada. Simpan rahasia hanya secara lokal; `firmware/XiKea_ESP32/credentials.h` diabaikan Git. Untuk menghindari konflik saat sudah ada perubahan kode pribadi, tinjau dulu file tujuan sebelum menyalin ulang.

## 2. Install dan jalankan backend

Pakai Python 3.12. Dari folder proyek, pada **PowerShell terminal pertama**:

```powershell
python --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r .\backend\requirements.txt
$env:XIKEA_API_KEY = Read-Host 'Masukkan API key backend panjang yang kamu buat sendiri'
Set-Location .\backend
& ..\.venv\Scripts\python.exe -m uvicorn app:app --host 127.0.0.1 --port 8000
```

Simpan API key itu di password manager milikmu: key yang sama harus dipasang sebagai header `X-API-Key` pada dua REST API Call node ThingsBoard. **Device access token MQTT berbeda dari API key backend.** Jangan menaruh keduanya di repository publik atau mengirimnya lewat chat.

Pada **PowerShell terminal kedua**, cek kesehatan service dan masing-masing endpoint:

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
$headers = @{ 'X-API-Key' = (Read-Host 'API key backend yang sama') }
$measurement = @{ temperature = 25.0; humidity = 50.0; sensorType = 'DHT22'; sampleId = 1 } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tb/predict -ContentType 'application/json' -Headers $headers -Body $measurement
$rpc = @{ method = 'getRecommendation'; params = @{ sensorType = 'DHT22'; tz_offset_minutes = 420; history = @(@{ timestamp = '2026-12-18T18:00:00+07:00'; temperature = 25.0; humidity = 50.0 }) } } | ConvertTo-Json -Depth 6
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/tb/recommend -ContentType 'application/json' -Headers $headers -Body $rpc
```

`/health` harus mengembalikan `status: ok` dan `models: 2`. Prediksi harus mengandung `occupancy` dan `sampleId: 1`; rekomendasi harus mengandung `hourLabel`. Contoh input di atas hanya **uji API**, bukan hasil pengukuran perangkat.

## 3. Buka URL HTTPS dan hubungkan ThingsBoard

Di **PowerShell terminal ketiga**, setelah ngrok dipasang dan akun diatur:

```powershell
ngrok http 8000
```

Salin URL `https://...` yang ditampilkan ngrok. Di ThingsBoard, REST API Call untuk telemetry harus POST ke `https://.../tb/predict`, sedangkan cabang tombol `getRecommendation` harus POST ke `https://.../tb/recommend`. Keduanya memakai header `X-API-Key` dengan key backend yang sama. Lanjutkan rule chain Save Time Series, RPC Call Request/Reply, dan dashboard seperti di `README.md`. **Menjalankan backend/ngrok saja tidak mengaktifkan rule chain.**

Saat salah satu proses lokal ditutup atau laptop terputus, permintaan rekomendasi pada OLED akan berakhir dengan `Cloud timeout` setelah 15 detik pada firmware versi terbaru. URL ngrok dapat berubah; bila berubah, ganti dua URL REST node. Di akhir demo, hentikan backend dan ngrok dengan `Ctrl+C`.

## Bila nanti ingin hosting permanen

Repository sudah punya `Dockerfile` di root, `.dockerignore`, dua file model, dan endpoint `/health`. Hosting yang membaca Dockerfile dari root proyek perlu environment variable `XIKEA_API_KEY`, port dari environment `PORT`, healthcheck path `/health`, dan domain HTTPS publik. Setelah deploy, uji ketiga endpoint seperti di atas dengan mengganti `http://127.0.0.1:8000` menjadi domain hosting, lalu ganti URL dua REST node di ThingsBoard. Jangan gunakan root directory `backend` untuk Dockerfile yang saat ini berada di root proyek.
