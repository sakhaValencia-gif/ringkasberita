# RingkasBerita

Proyek UAS Sistem Operasi untuk meringkas berita bencana berbahasa
Indonesia menggunakan model AI yang dijalankan di sistem sendiri.

## Demo aplikasi

Dari WSL, buka direktori repo hasil clone. Dengan Docker Compose dan GNU Make
tersedia, jalankan:

```bash
make up
```

Buka http://localhost:8501. Tempel teks berita, pilih panjang ringkasan, lalu
jalankan peringkasan. Pada start pertama, model diunduh sebelum backend siap.
Gunakan `docker compose -f docker/docker-compose.yml ps` untuk memantau status.
Bisa juga pakai link artikel yang mengizinkan pengambilan konten.

- `make monitoring` menambahkan Prometheus di http://localhost:9090/targets
  dan Grafana di http://localhost:3000. Buka dashboard **RingkasBencana - Monitoring**.
- `make test` menguji ringkasan, penolakan teks kosong, dan pencatatan metrik.
- `make down` menghentikan layanan Compose.
- Ikuti [panduan Kubernetes](k8s/README.md) untuk deploy ke kind dan mengamati
  metrik per pod.

Alur aplikasi: Streamlit → FastAPI backend → FastAPI model service → model
peringkas. Prometheus mengambil metrik kedua API dan Grafana menampilkannya.

## Catat evaluasi di MLflow

```bash
python -m mlops.log_evaluations
mlflow server --backend-store-uri sqlite:///mlflow.db --host 127.0.0.1 --port 5000
```

Buka http://127.0.0.1:5000. Skrip mencatat hasil CSV evaluasi yang disimpan di
repo. Skrip `python -m mlops.register_model` tersedia untuk mendaftarkan model
ke registry secara lokal.

## Menjalankan proyek di WSL

```bash
python3 -m venv ~/ringkasbencana-venv
source ~/ringkasbencana-venv/bin/activate
python -m pip install -r requirements.txt
```

Dataset evaluasi disertakan langsung di repository untuk kolaborasi.
Setelah clone atau pull, direktori `data/uji_awal/` (30 berita) dan
`data/indosum_200/` (200 sampel) sudah tersedia, termasuk ringkasan acuan.

```bash
python -m experiments.evaluate --output experiments/hasil_rouge_lokal.csv
```

File `.dvc` dipertahankan sebagai catatan snapshot eksperimen sebelumnya.
Untuk pengembangan berikutnya, gunakan Git untuk memperbarui dataset ini;
jangan menjalankan `dvc add` terhadap dataset yang sudah dilacak Git.

## Monitoring lokal (sebelum integrasi Kubernetes)

Instal dependensi terbaru. Jalankan masing-masing API pada terminal WSL terpisah
dengan virtual environment aktif:

```bash
python -m uvicorn app.model_service:app --host 0.0.0.0 --port 8001
```

```bash
python -m uvicorn app.backend:app --host 0.0.0.0 --port 8000
```

Gunakan port tersebut hanya pada jaringan pengembangan tepercaya. Uji satu request:

```bash
python -c 'import httpx,pathlib; print(httpx.post("http://127.0.0.1:8000/summarize",json={"text":pathlib.Path("data/uji_awal/artikel/banjir_01.txt").read_text(encoding="utf-8"),"mode":"sedang"},timeout=60).json())'
curl -s http://127.0.0.1:8000/metrics | grep ringkasbencana
```

Dengan Docker dan Compose tersedia, jalankan dari root repository:

```bash
docker compose -f monitoring/compose.yaml up -d
```

- Prometheus: `http://localhost:9090/targets` (kedua target harus UP).
- Grafana: `http://localhost:3000` (default login `admin` / `admin`, ubah password).
- Dashboard: **RingkasBencana - Monitoring**.

Untuk memvalidasi pengambilan metrik Prometheus dari kedua API, jalankan:

```bash
python monitoring/check_prometheus.py
```

Pengujian mengirim satu request valid dan satu request kosong (HTTP 422),
memastikan counter bertambah, serta memeriksa histogram p95/p99, CPU dan RSS.
Hasil `LULUS` menandakan pengujian monitoring lokal berhasil.

Untuk memuat dashboard Grafana terbaru, restart hanya Grafana:

```bash
docker compose -f monitoring/compose.yaml restart grafana
```

Buka `http://localhost:3000/d/ringkasbencana` dan pilih rentang 15 menit terakhir.
Dashboard menampilkan status kedua target, latency p95/p99, request per detik,
error server (HTTP 5xx), CPU dan RSS proses, counter per status HTTP, serta total
request. Grafik latency dapat kosong ketika belum ada traffic dalam 5 menit;
jalankan kembali `python monitoring/check_prometheus.py` untuk menghasilkan data.
CPU throttling belum ditampilkan pada dashboard lokal karena memerlukan
metrik container pada tahap Kubernetes.

Konfigurasi awal mengakses API host melalui `host.docker.internal`. Jika target
DOWN, gunakan alamat IP WSL yang dapat dijangkau container pada `monitoring/prometheus.yml`,
kemudian restart Prometheus. Setelah layanan dikontainerisasi, gunakan nama service Docker.
Metrik CPU proses dan RSS tersedia pada Linux; CPU throttling memerlukan sumber
metrik container (cAdvisor/kubelet), yang akan ditambahkan pada tahap Kubernetes.
Percentile ditampilkan sebagai estimasi histogram untuk request `/summarize`.

