"""Uji beban ke backend: N klien paralel mengirim POST /summarize selama D detik."""
import argparse
import json
import threading
import time
import urllib.error
import urllib.request
from collections import Counter

TEKS = (
    "Banjir bandang melanda sejumlah desa di Kabupaten Contoh setelah hujan deras mengguyur wilayah itu sejak Senin malam. "
    "Air sungai meluap dan merendam ratusan rumah dengan ketinggian hingga satu meter. "
    "Badan penanggulangan bencana daerah mencatat sedikitnya dua ribu warga mengungsi ke balai desa dan sekolah terdekat. "
    "Petugas gabungan mengevakuasi warga lansia dan anak-anak menggunakan perahu karet. "
    "Jalan penghubung antarkecamatan terputus akibat longsor sehingga distribusi bantuan makanan dan selimut tersendat. "
    "Kepala daerah meminta warga tetap waspada karena hujan masih berpotensi turun beberapa hari ke depan. "
    "Pemerintah menyiapkan dapur umum dan posko kesehatan di lokasi pengungsian. "
    "Tim SAR masih mencari dua warga yang dilaporkan hilang terseret arus."
)


def persentil(data, p):
    data = sorted(data)
    return data[min(len(data) - 1, int(len(data) * p / 100))]


assert persentil([1, 2, 3, 4, 5], 95) == 5


def klien(url, mode, akhir, hasil):
    badan = json.dumps({"text": TEKS, "mode": mode}).encode()
    while time.time() < akhir:
        mulai = time.time()
        try:
            req = urllib.request.Request(url, badan, {"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                status, isi = r.status, json.load(r)
        except urllib.error.HTTPError as e:
            status, isi = e.code, {}
        except Exception:
            status, isi = "error", {}
        hasil.append((status, time.time() - mulai, isi.get("waktu_inferensi_ms")))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://backend:8000/summarize")
    ap.add_argument("--klien", type=int, default=4)
    ap.add_argument("--durasi", type=int, default=240)
    ap.add_argument("--mode", default="sedang")
    a = ap.parse_args()

    hasil = []
    akhir = time.time() + a.durasi
    utas = [threading.Thread(target=klien, args=(a.url, a.mode, akhir, hasil)) for _ in range(a.klien)]
    for t in utas:
        t.start()
    for t in utas:
        t.join()

    print("jumlah request:", len(hasil), "| per status:", dict(Counter(h[0] for h in hasil)))
    ok = [h for h in hasil if h[0] == 200]
    if ok:
        lat = [h[1] for h in ok]
        print(f"latensi sukses (detik): rata-rata {sum(lat) / len(lat):.1f} | p95 {persentil(lat, 95):.1f} | p99 {persentil(lat, 99):.1f} | maks {max(lat):.1f}")
        inf = [h[2] for h in ok if h[2] is not None]
        if inf:
            print(f"waktu inferensi di server (ms): rata-rata {sum(inf) / len(inf):.0f}")
