# XiKea: ESP32 + ThingsBoard + cloud inference

Prototipe untuk case COMP6967. Berisi dataset asli, skrip training, **dua file model AI terpisah dalam `backend/models/`** (deteksi occupancy dan rekomendasi waktu), API FastAPI, firmware ESP32, tes integrasi, dan petunjuk rule chain. Tiap file model memiliki profil DHT22 sementara dan DHT11 final. **Belum terhubung ke akun ThingsBoard ataupun diuji dengan hardware pengguna.** Untuk perintah pindah folder, menjalankan backend, uji dua API, dan ngrok di Windows, mulai dari `RUN_LOCAL.md`.

## Yang tersisa untuk demo case

1. Susun dan periksa rangkaian ESP32-WROOM (pilihan Arduino IDE `ESP32 Dev Module`), DHT22 sementara, OLED, tombol, dan buzzer pasif. Uji LED bawaan GPIO2 bila tersedia sebagai indikator occupancy. Pasang resistor pull-up bila DHT yang dipakai berupa sensor polos; satukan GND.
2. Salin `firmware/XiKea_ESP32/credentials.example.h` menjadi `credentials.h` di folder yang sama, isi Wi-Fi dan token device, unggah firmware, lalu buktikan MQTT telemetry masuk ThingsBoard tiap 20 detik.
3. Jalankan backend dari folder `backend` dengan API key, buka HTTPS publik melalui ngrok selama demo, dan uji endpoint dari luar laptop. Ngrok hanya membuka tunnel ke proses lokal: laptop dan tunnel harus tetap menyala.
4. Konfigurasi dan uji rule chain ThingsBoard untuk memanggil **dua endpoint AI terpisah**, mengirim hasil balik ke ESP32, menyimpan telemetry, alarm, email saat `occupancyCount > 3`, serta dashboard chart/card dan dua widget kontrol buzzer.
5. Ketika DHT11 datang, ganti sensor dan `DHT_SENSOR_TYPE`, lalu ulangi pengujian telemetry, kedua inferensi, tombol/OLED, alarm, dan kontrol fisik. Siapkan dokumentasi `.docx`, foto, video tanpa edit maksimal 10 menit, dan demo fisik sesuai jadwal case.

Jika penilaian cloud AI mensyaratkan **prompt ke penyedia AI**, aktifkan dan uji adapter LLM untuk kedua use case; konfigurasi ini belum aktif. Periksa penafsiran klausa tersebut dengan asisten praktikum sebelum demo.

## Apa yang wajib menurut case?

Case mewajibkan **DHT11** untuk pengumpulan dan demo akhir, ESP32, ThingsBoard, dua use case AI, telemetry setiap 20 detik, buzzer pasif, tombol, OLED, LED, dashboard, alarm, kontrol, dan email. **Backend terpisah maupun deploy permanen tidak tertulis sebagai kewajiban.** Keduanya merupakan pilihan arsitektur paket ini karena model dijalankan di backend. Pada halaman AI tertulis: edge AI dapat melatih model dari CSV; jika memilih cloud AI, mahasiswa harus merancang prompt sendiri. Model ML yang hanya di-host di cloud *mungkin tidak dianggap memenuhi klausa prompt*; verifikasi penafsiran dengan asisten praktikum. Opsi prompt berbasis layanan LLM tersedia di bawah, tetapi tidak aktif sebelum alamat, model, dan kunci penyedia diisi. Jangan mengklaim jalur prompt sudah berjalan sebelum berhasil diuji ke penyedia pilihanmu.

## Kapan backend harus di-deploy?

Jika **ThingsBoard Cloud memanggil API** melalui REST API Call node, endpoint API perlu HTTPS publik yang bisa dijangkau oleh server ThingsBoard. Untuk pengerjaan lokal, jalankan FastAPI di laptop dan gunakan ngrok HTTPS yang tetap aktif saat demo. Alamat `localhost:8000` laptop tidak dapat diakses langsung oleh ThingsBoard Cloud. Hosting yang selalu online lebih stabil untuk penilaian langsung. MQTT device → ThingsBoard tetap bekerja meskipun API prediksi tidak tersedia, tetapi LED/buzzer berbasis hasil prediksi tidak akan memperoleh pembaruan.

Jika backend hanya lokal di jaringan Wi-Fi yang sama dengan ESP32 tanpa tunnel, ESP32 dapat memanggilnya langsung via LAN, tetapi itu menjadi **komputasi lokal**, tidak mengikuti arsitektur cloud inference lewat ThingsBoard dalam paket ini.

**Ngrok sementara (Windows PowerShell, di folder proyek):**

```powershell
.venv\Scripts\Activate.ps1
$env:XIKEA_API_KEY = 'buat-secret-panjang-sendiri'
cd backend
uvicorn app:app --host 127.0.0.1 --port 8000
```

Di terminal PowerShell lain (setelah ngrok terinstal dan authtoken ngrok dipasang):

```powershell
ngrok http 8000
```

Salin **URL HTTPS persis yang ditampilkan ngrok**, tambahkan `/tb/predict` dan `/tb/recommend` pada dua REST API Call node. Free ngrok saat ini memberi satu domain dev tetap per akun, tetapi ada batas **20.000 request HTTP per bulan**. Satu pengukuran tiap 20 detik yang memanggil backend ~4.320 kali/hari; kuota itu habis sekitar 4,6 hari bila alat hidup terus. Matikan alat/rule chain saat tidak diuji, atau pakai hosting berbayar. Jika laptop/tunnel mati, inferensi berhenti. Lihat [batas free ngrok](https://ngrok.com/docs/pricing-limits/free-plan-limits).

**Alternatif deploy selain Render:** Railway Hobby mendukung Dockerfile ini, domain HTTPS otomatis, dan service yang terus aktif. Harga dasarnya USD 5/bulan termasuk USD 5 kredit penggunaan; biaya bisa lebih besar menurut RAM/CPU/traffic ([harga](https://railway.com/pricing), [domain HTTPS](https://docs.railway.com/networking/public-networking)). DigitalOcean App Platform punya ukuran 512 MiB USD 5/bulan dan 1 GiB USD 10/bulan; untuk sklearn 1 GiB adalah pilihan lebih lapang, tetapi belum diuji kebutuhan RAM aktual saat deployment ([harga](https://docs.digitalocean.com/products/app-platform/details/pricing/)).

Di Railway, unggah isi folder ini ke repo privat sebagai root service, pilih Dockerfile, set `XIKEA_API_KEY` di Variables, deploy, lalu `Generate Domain`; `Dockerfile` sudah membaca `PORT` dari platform. **Jangan deploy file `.env` asli atau kredensial Wi-Fi/ThingsBoard ke repo publik.** Nyalakan endpoint, buka `https://DOMAIN/health`, dan coba POST `/tb/predict` sebelum memasang URL pada rule chain. Pemilihan hosting/pembayaran perlu dilakukan dari akunmu sendiri; paket ini tidak mengaktifkan layanan eksternal.

## Menjalankan backend

Pakai Python 3.12. Di **Windows PowerShell**, buka folder proyek:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r backend\requirements.txt
$env:XIKEA_API_KEY = 'your-long-random-key'
cd backend
python train.py --data ..\dataset.csv --output models
python -m unittest discover -s tests -v
uvicorn app:app --host 127.0.0.1 --port 8000
```

Di macOS/Linux: aktifkan venv dengan `source .venv/bin/activate` dan set key dengan `export XIKEA_API_KEY='your-long-random-key'`. File model sudah ada dalam paket; perintah training di atas dipakai bila ingin menghasilkan ulang dari CSV. `backend/models/occupancy_model.joblib` dan `backend/models/time_recommender_model.joblib` adalah **dua model/use case berbeda**, masing-masing memuat profil DHT22 dan DHT11 dalam satu artefak.

Untuk container: `docker build -t xikea .` lalu jalankan container dengan `XIKEA_API_KEY` dan mapping port `8000`. Buat HTTPS di sisi hosting/proxy. Jangan memasukkan token perangkat ThingsBoard ke kode backend; token hanya tersimpan di firmware/perangkat. Simpan `XIKEA_API_KEY` dalam secret environment, jangan di repository.

Coba API:

```bash
curl http://127.0.0.1:8000/health
curl -X POST http://127.0.0.1:8000/tb/predict \
  -H 'Content-Type: application/json' -H 'X-API-Key: your-long-random-key' \
  -d '{"temperature":23,"humidity":28,"humidityRatio":0.0049,"sampleId":1}'
```

Contoh respons: `{"occupancy":1,"occupancyScore":0.7123,"sensorType":"DHT22","sampleId":1}`. Angka score hanya ilustrasi; ambil hasil nyata dari API. Endpoint rekomendasi: `/tb/recommend` menerima bentuk `{ "method":"getRecommendation", "params": {"sensorType":"DHT22","tz_offset_minutes":420,"history":[{"timestamp":"2026-12-17T09:00:00+07:00","temperature":23,"humidity":28,"humidityRatio":0.0049,"occupancy":1}]}}`. Jika `history` kosong atau timestamp tanpa offset, API menolak permintaan.

## Wiring (contoh ESP32-WROOM dengan pilihan board `ESP32 Dev Module`)

| Komponen | ESP32 | Catatan |
| --- | --- | --- |
| DHT22 sementara / DHT11 final VCC/GND/DATA | 3V3/GND/GPIO4 | DHT11 wajib untuk demo akhir. Sensor polos 4 kaki: dengan kisi menghadap kita, urutan kiri ke kanan umumnya VCC, DATA, NC, GND; tetap baca label produknya. Sensor polos memerlukan resistor pull-up sekitar 10 kΩ antara DATA dan 3V3; modul 3 kaki biasanya sudah punya. |
| OLED I2C VCC/GND/SDA/SCL | 3V3/GND/GPIO21/GPIO22 | Alamat default contoh `0x3C`; lakukan I2C scan bila layar gelap. |
| Push button | GPIO16 ke GND | Pada beberapa board berlabel `RX2`. Firmware memakai `INPUT_PULLUP`; hubungkan satu kaki di masing-masing sisi sakelar, dua kaki lain kosong. |
| Passive buzzer | GPIO17 dan GND | Pada beberapa board berlabel `TX2`; UART2 tidak dipakai. Periksa arus modul; bila melebihi kemampuan GPIO, gunakan transistor driver. **Active buzzer** tidak cocok untuk variasi tone. |
| LED occupancy | GPIO2 bila ada LED bawaan yang dapat dikontrol | Pilihan `ESP32 Dev Module` di IDE tidak menjamin LED fisik berada di GPIO2. Jika board-mu tidak memilikinya, gunakan LED eksternal pada GPIO27 melalui resistor 220–330 Ω ke GND dan ubah `PIN_OCC_LED = 27`. LED power yang selalu menyala tidak cukup. |

Semua GND disatukan. **Jangan percaya nomor pin pada foto:** board dan breakout perlu dicek labelnya dahulu. Pilihan board `ESP32 Dev Module` adalah pilihan kompilasi generik, bukan identitas papan fisik; GPIO16/17 cocok untuk ESP32-WROOM tetapi dapat dipakai PSRAM pada ESP32-WROVER. Firmware ini untuk Arduino-ESP32 core 3.x, dengan library `DHT sensor library`, `Adafruit Unified Sensor`, `Adafruit GFX`, `Adafruit SSD1306`, `ArduinoJson` 7.x, dan `PubSubClient`. Lihat [panduan sensor DHT Adafruit](https://learn.adafruit.com/dht/connecting-to-a-dhtxx-sensor) sebelum menyambungkan sensor polos.

Sebelum membuka sketch di Arduino IDE, salin `firmware/XiKea_ESP32/credentials.example.h` menjadi **`firmware/XiKea_ESP32/credentials.h`** di folder yang sama dengan `.ino` (Windows PowerShell: `Copy-Item firmware\XiKea_ESP32\credentials.example.h firmware\XiKea_ESP32\credentials.h`). Isi `WIFI_SSID`, `WIFI_PASSWORD`, `TB_HOST`, dan `TB_ACCESS_TOKEN` di `credentials.h`; file itu sengaja tidak ada dalam ZIP/repo dan sudah diabaikan Git agar nilai rahasia tidak terpublikasi. API key backend **terpisah**: `XIKEA_API_KEY` diset sebagai environment variable di backend dan sebagai header pada ThingsBoard rule chain, bukan di ESP32.

Di `firmware/XiKea_ESP32/XiKea_ESP32.ino`, ubah GPIO jika perlu. Saat ini `#define DHT_SENSOR_TYPE DHT22`; ketika DHT11 datang ubah menjadi `#define DHT_SENSOR_TYPE DHT11`, cek wiring dan jalankan ulang pengujian sensor/model/dashboard. Telemetry membawa `sensorType`, sehingga backend memilih profil sensor dalam masing-masing file model. Template kredensial memakai host MQTT resmi `mqtt.eu.thingsboard.cloud` port 1883 untuk ThingsBoard Cloud EU dan waktu Asia/Jakarta. Jika akun ThingsBoard memakai regional host lain, ganti hostnya. Perintah `mosquitto_pub` hanya tes pengiriman dari komputer; saat perangkat berfungsi, ESP32 mengirim telemetry sendiri ke topik yang sama. Untuk deployment serius, pindahkan transport ke MQTT/TLS dengan sertifikat broker yang diverifikasi; port 1883 saat ini adalah prototipe jaringan tepercaya. NTP harus tersinkron agar timestamp dan rekomendasi berjalan.

## Setup ThingsBoard

1. Buat device, ambil access token, lalu unggah firmware. Device publish pesan JSON `kind=measurement`, `sensorType`, `temperature`, `humidity`, `humidityRatio`, `timestamp`, dan `sampleId` ke `v1/devices/me/telemetry` setiap 20 detik.
2. Pastikan **telemetry asli tetap masuk ke Save Time Series**. Pada cabang paralel di root rule chain, pilih `POST_TELEMETRY_REQUEST` dan filter `kind == 'measurement'`; kirim ke `REST API Call` dengan method POST, URL `https://YOUR-PUBLIC-API/tb/predict`, header `Content-Type: application/json`, `X-API-Key: <secret>`. Node ini mengirim JSON telemetry ke API, lalu mengganti data pesan dengan JSON hasil API.
3. Dari `Success` REST node, simpan `occupancy` dan `occupancyScore` melalui `Save Time Series`. Pada cabang berikutnya, ubah respons menjadi `{ "method":"applyPrediction", "params":{"occupancy": <nilai>, "sampleId": <nilai>} }`, lalu kirim melalui `RPC Call Request` ke device yang sama. ESP32 mengabaikan prediksi yang `sampleId`-nya sudah kedaluwarsa. Jalur `Failure` sebaiknya dipantau pada debug rule chain. **Jangan proses telemetry hasil backend lagi sebagai measurement**, karena akan membuat loop.
4. Untuk tombol: ESP32 melakukan client-side MQTT RPC `getRecommendation` dengan `params.history` (maksimal 30 rekaman, sekitar 10 menit). Di cabang terpisah pilih `TO_SERVER_RPC_REQUEST` dan `method == 'getRecommendation'`, POST body ke `https://YOUR-PUBLIC-API/tb/recommend`, lalu teruskan responsnya ke `RPC Call Reply`. Pertahankan metadata `serviceId`, `sessionId`, dan `requestId` sepanjang jalur agar respons tiba di ESP32; OLED akan menampilkan `hourLabel`. Jika balasan tidak datang dalam 15 detik, OLED menampilkan `Cloud timeout` dan respons terlambat diabaikan. Ini wajar sebelum backend dan rule chain berjalan.
5. Tambahkan chart temperature/humidity, card occupancy, alarm jika `occupancy == 1`, dan dua control widget dengan method RPC `setBuzzer`, params `true` dan `false` (atau konversi params lewat script menjadi boolean). Tambahkan filter event `kind == 'occupancy_event' && occupancyCount > 3` di rule chain email. ESP32 menaikkan count saat status berubah ke `1`, tidak setiap 20 detik, sehingga email tidak meledak selama orang tetap berada di ruangan.

Contoh script **Script Filter** (TBEL) untuk cabang prediksi, setelah jalur Save Time Series asli:

```js
return msgType == 'POST_TELEMETRY_REQUEST' && msg.kind == 'measurement';
```

Contoh **Script Transformation** pada cabang REST Success → RPC Call Request:

```js
return {
  msg: {method: 'applyPrediction', params: {occupancy: msg.occupancy, sampleId: msg.sampleId}},
  metadata: metadata,
  msgType: msgType
};
```

Pada cabang REST Success → Save Time Series, gunakan transform terpisah supaya hanya output model yang disimpan:

```js
return {
  msg: {occupancy: msg.occupancy, occupancyScore: msg.occupancyScore},
  metadata: metadata,
  msgType: 'POST_TELEMETRY_REQUEST'
};
```

Contoh filter cabang tombol (saat memilih pesan `TO_SERVER_RPC_REQUEST`):

```js
return msgType == 'TO_SERVER_RPC_REQUEST' && msg.method == 'getRecommendation';
```

Semua langkah pada dashboard/rule chain di atas adalah **konfigurasi yang harus dilakukan di akun ThingsBoard kalian**; paket ini tidak menyertakan token, akun, atau dashboard yang sudah dikonfigurasi. Uji node demi node dengan Debug Mode pada instance kalian. Saat client-side RPC gagal, OLED tidak mendapat rekomendasi; saat data belum ada, OLED menampilkan `No sensor data` tanpa mengirim request.

Referensi resmi: [MQTT telemetry](https://thingsboard.io/docs/paas/reference/mqtt-api/telemetry/), [MQTT RPC](https://thingsboard.io/docs/paas/reference/mqtt-api/rpc/), [REST API Call rule node](https://thingsboard.io/docs/paas/reference/rule-engine/nodes/external/rest-api-call/), [RPC Call Reply node](https://thingsboard.io/docs/paas/reference/rule-engine/nodes/action/rpc-call-reply/), [Save Time Series](https://thingsboard.io/docs/paas/reference/rule-engine/nodes/action/save-timeseries/).

## Opsional: cloud AI berbasis prompt

Case secara eksplisit meminta prompt rancangan sendiri bila cloud AI dipilih. Adapter `backend/xikea/llm.py` sudah menyimpan **dua prompt buatan untuk dua use case**. Bila penyedia punya endpoint **chat completions yang kompatibel**, set `XIKEA_LLM_URL` (HTTPS endpoint), `XIKEA_LLM_MODEL`, dan `XIKEA_LLM_API_KEY` sebagai secret di hosting.

Saat tombol ditekan, backend mengirim riwayat sensor dan lima kandidat jam terbaik dari model statistik ke layanan itu; hanya indeks kandidat yang valid boleh dipilih. Jika provider gagal/timeout/JSON salah, model recommender terlatih memberi fallback. `inferenceSource` adalah `llm_prompt_with_model_shortlist` bila panggilan sukses, atau `trained_model` jika fallback.

Untuk **opsi prompt pada deteksi occupancy juga**, set `XIKEA_LLM_OCCUPANCY_ENABLED=1`. Backend mengirim tiga angka sensor serta skor baseline model terlatih dan hanya menerima label `0/1`. Setiap sampel 20 detik dapat memicu satu panggilan berbayar (hingga sekitar 4.320 per hari saat alat terus hidup); jangan aktifkan tanpa memperkirakan biaya dan latensi. Nilai `occupancyScore` tetap skor model statistik, **bukan** skor keyakinan LLM. Saat opsi ini mati, deteksi tetap dari model terlatih. Semua panggilan prompt punya fallback jika provider gagal. Kedua jalur prompt baru diuji dengan respons mock, **belum diuji pada layanan nyata**; pilih penyedia dan lakukan tes langsung sebelum mengklaim pemenuhan klausul cloud AI.

## Training dan batas klaim

Sumber: `dataset.csv`, SHA-256 tercatat di `backend/models/report.json`. Dataset mengandung dua embedded header yang dibuang. Ada 20.560 baris valid (15.810 label kosong, 4.750 terisi). Baris duplikat persis tetap disimpan karena timestamp hanya beresolusi menit dan penghapusan mentah dapat menghilangkan observasi. Untuk profil DHT11, temperatur dan RH dibulatkan ke angka bulat; untuk DHT22, ke satu angka desimal; humidity ratio dihitung kembali dari keduanya. Ini pendekatan domain, **bukan bukti bahwa data 2015 berasal dari DHT11 ataupun DHT22**.

Pembagian waktu untuk setiap profil: train 2–11 Februari (11.360 baris), validasi 12–13 Februari (2.880), test 14–18 Februari (6.320). Bandingkan Logistic Regression, Random Forest, dan HistGradientBoosting pada validasi F1; latih ulang pemenang train+validasi, uji sekali di tanggal test. Ambang kelas `1` tetap 0,5. **DHT22 proxy saat ini:** Random Forest, F1 test occupancy **0,5116**, precision **0,4826**, recall **0,5442**; F1 kandidat jam **0,7406**. **DHT11 proxy untuk final:** Logistic Regression, F1 test occupancy **0,5734**, precision **0,4616**, recall **0,7566**; F1 kandidat jam **0,7333**. Pada data uji, banyak alarm positif bisa salah; jangan presentasikan sebagai keamanan rumah yang sudah andal.

Model recommender terpisah memakai timestamp tujuan, kondisi sensor terkini, occupancy prediction terkini, ringkasan 10 menit terakhir, dan horizon jam. Untuk setiap anchor, ia mempelajari apakah masing-masing jam berikutnya punya setidaknya satu occupancy; rekomendasi adalah kandidat jam dengan skor tertinggi, atau pilihan prompt dari lima kandidat teratas bila diaktifkan. Hasil test per kandidat jam sangat berkorelasi dan hanya berasal dari 105 anchor pada lima tanggal test. Hasil ini **bukan akurasi rekomendasi pada ribuan hari independen**. Output `score` belum dikalibrasi sebagai probabilitas kejadian pencurian. Waktu di dataset diperlakukan sebagai waktu lokal ruangan; firmware memakai WIB. Bila lokasi lain, ganti offset firmware dan API.

### Run card singkat

| Aspek | Status dan bukti |
| --- | --- |
| Dataset | `dataset.csv`, SHA-256 di `backend/models/report.json`; 2 header tidak valid dibuang, tidak ada imputasi label. |
| Unit & split | Sampel menit untuk occupancy; kandidat jam dan anchor untuk recommender; split tanggal, label jam target tidak menyeberang partisi. |
| Model & seed | Tiga kandidat klasifikasi per sensor; seed 42, pilih berdasarkan F1 validasi. Satu recommender logistic per sensor dengan C=0,2. |
| Evaluasi | Dua file model terpisah berhasil fit dan disimpan (`occupancy_model.joblib`, `time_recommender_model.joblib`); setiap file memuat profil DHT22 dan DHT11. Test occupancy dan recommender dihitung pada partisi test. |
| API | Tes integrasi otomatis memuat dua file model, mengecek auth, dua profil sensor, prediksi, rekomendasi, data kosong/tidak masuk akal, urutan split, dan dua prompt adapter dengan mock response. |
| Belum diuji | Kompilasi Arduino, wiring perangkat, koneksi Wi-Fi/MQTT asli, konfigurasi ThingsBoard, email, webhook HTTPS publik, dan penyedia LLM nyata. |

Data baru di ruangan sebenarnya perlu dikumpulkan dengan label ground truth (orang hadir/tidak hadir) untuk evaluasi dan kalibrasi ulang. Dokumentasi kasus mengharuskan demonstrasi fisik di pertemuan ke-12, foto/video tanpa edit (maksimum 10 menit), dan dokumentasi `.docx`; paket prototipe ini bukan pengganti deliverable tersebut.
