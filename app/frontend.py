"""Frontend sederhana: tempel link atau teks berita bencana, tampilkan ringkasan dari backend."""
import os

import httpx
import streamlit as st

from ambil_berita import GagalAmbil, ambil_teks

BACKEND_URL = os.getenv("BACKEND_URL", "http://127.0.0.1:8000")


def ringkas(teks: str, mode: str):
    try:
        with st.spinner("Meringkas..."):
            r = httpx.post(f"{BACKEND_URL}/summarize", json={"text": teks, "mode": mode},
                           timeout=httpx.Timeout(195.0, connect=5.0))
        r.raise_for_status()
        hasil = r.json()
    except httpx.HTTPStatusError as e:
        st.error(f"Backend menolak permintaan (HTTP {e.response.status_code}).")
        return
    except httpx.HTTPError:
        st.error("Backend tidak dapat dihubungi atau terlalu lama menjawab.")
        return
    st.subheader("Ringkasan")
    st.write(hasil["ringkasan"])
    kol = st.columns(3)
    kol[0].metric("Kata awal", hasil["jumlah_kata_awal"])
    kol[1].metric("Kata ringkasan", hasil["jumlah_kata_ringkasan"])
    kol[2].metric("Waktu (ms)", hasil["waktu_inferensi_ms"])
    if hasil.get("chunking_digunakan"):
        st.info("Artikel panjang diringkas per bagian, lalu hasilnya digabung menjadi satu ringkasan.")
    elif hasil["input_terpotong"]:
        st.info("Berita lebih panjang dari batas model, jadi hanya bagian awalnya yang diringkas.")


st.set_page_config(page_title="Ringkas Berita", page_icon="🌊")
st.title("Ringkas Berita")
st.caption("Ringkasan otomatis berita bencana berbahasa Indonesia, model berjalan di sistem sendiri.")

mode = st.radio("Panjang ringkasan", ["sedang", "pendek"], horizontal=True)
tab_link, tab_teks = st.tabs(["Link berita", "Teks"])

with tab_link:
    url = st.text_input("Tempel link berita", placeholder="https://...")
    if st.button("Ringkas dari link", type="primary"):
        if not url.strip():
            st.warning("Link masih kosong.")
        else:
            try:
                with st.spinner("Mengambil berita..."):
                    teks_link = ambil_teks(url)
            except GagalAmbil as e:
                st.error(str(e))
            else:
                with st.expander("Teks yang diambil dari link"):
                    st.write(teks_link)
                ringkas(teks_link, mode)

with tab_teks:
    teks = st.text_area("Tempel teks berita", height=300)
    if st.button("Ringkas dari teks", type="primary"):
        if not teks.strip():
            st.warning("Teks berita masih kosong.")
        else:
            ringkas(teks, mode)
