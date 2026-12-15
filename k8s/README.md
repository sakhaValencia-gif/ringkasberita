# Kubernetes (Day 7-8)

Tiga service (`model-service`, `backend`, `frontend`) berjalan di klaster lokal `kind`.
`model-service` dan `backend` memakai HPA (autoscaling CPU). Cache model memakai PVC bersama.

RAM WSL terbatas (~5,7 GiB): matikan Docker Compose sebelum menjalankan klaster, dan
`model-service` dibatasi maksimal 2 replika.

## 1. Pasang kubectl dan kind (sekali saja, di WSL)

    curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
    sudo install -m 0755 kubectl /usr/local/bin/kubectl
    curl -Lo kind https://github.com/kubernetes-sigs/kind/releases/latest/download/kind-linux-amd64
    sudo install -m 0755 kind /usr/local/bin/kind
    kubectl version --client && kind version

## 2. Siapkan image dan klaster

    docker compose -f docker/docker-compose.yml -f docker/docker-compose.monitoring.yml down
    docker compose -f docker/docker-compose.yml build
    kind create cluster --config k8s/kind-config.yaml
    kind load docker-image ringkasbencana-model-service:latest ringkasbencana-backend:latest ringkasbencana-frontend:latest --name ringkasbencana

## 3. Pasang metrics-server (agar HPA bisa membaca CPU)

    kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
    kubectl -n kube-system patch deployment metrics-server --type=json -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

(`--kubelet-insecure-tls` dibutuhkan karena kind memakai sertifikat kubelet sendiri.)

## 4. Deploy

    kubectl apply -k k8s/
    kubectl -n ringkasbencana get pods -w

Start pertama `model-service` mengunduh model (~1 GB) ke PVC dan bisa makan beberapa menit.
Setelah semua pod `Running` dan `READY 1/1`, buka http://localhost:8501.

## 5. Amati HPA

    kubectl -n ringkasbencana get hpa -w
    kubectl -n ringkasbencana top pods

Kolom TARGETS bernilai `<unknown>` selama ~1 menit pertama sampai metrics-server siap.

## Monitoring klaster

Setelah aplikasi siap, jalankan `make k8s-monitoring` dari root repo.
Alternatifnya, pakai `kubectl apply -k monitoring/`. Konfigurasi ini membuat
Prometheus, Grafana, dan dua Service headless agar Prometheus menemukan setiap
pod backend dan model service yang siap. Dashboard Grafana menggunakan
konfigurasi yang sama dengan Docker Compose.

Jalankan `make k8s-test` untuk menguji kesehatan Grafana, inferensi, dan
metrik Prometheus. Perintah ini membuka port-forward sementara untuk ketiga
layanan dan menutupnya setelah pengujian.

Untuk membuka dashboard di browser, jalankan dua port-forward berikut di
terminal WSL terpisah:

```bash
kubectl -n ringkasbencana port-forward svc/prometheus 9090:9090
kubectl -n ringkasbencana port-forward svc/grafana 3000:3000
```

Buka http://localhost:9090/targets dan periksa bahwa tiap pod yang siap
berstatus **UP**. Buka http://localhost:3000 dengan login awal Grafana
`admin` / `admin`, lalu pilih **RingkasBencana - Monitoring**.
Jalankan `make k8s-test` dari terminal lain untuk menghasilkan trafik dan
mengecek inferensi serta metrik. Panel p95/p99 memerlukan trafik terbaru.

Untuk melihat trafik per pod, gunakan kueri Prometheus berikut:

```promql
sum by (instance) (increase(ringkasbencana_http_requests_total{job="model-service",status="200"}[2m]))
```

Metrik CPU/RSS di dashboard berasal dari proses aplikasi. HPA memakai
CPU pod dari metrics-server. Data monitoring klaster ini bersifat sementara
dan dapat hilang ketika pod monitoring dibuat ulang.

## Bersih-bersih

    kubectl delete -k monitoring/
    kubectl delete -k k8s/
    kind delete cluster --name ringkasbencana
