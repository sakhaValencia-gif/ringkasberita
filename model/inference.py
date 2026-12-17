import argparse
from pathlib import Path
from time import perf_counter

import torch
from transformers import BertTokenizer, EncoderDecoderModel

MODEL_ID = "cahya/bert2bert-indonesian-summarization"
MODEL_REVISION = "2be9212d2b3fb688c461406853bebf54715d635f"
MAX_INPUT_TOKENS = 512
MAX_NEW_TOKENS = 80


def muat_model():
    tokenizer = BertTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    model = EncoderDecoderModel.from_pretrained(MODEL_ID, revision=MODEL_REVISION)
    model.eval()
    return tokenizer, model


def ringkas(teks, tokenizer, model, *, max_new_tokens=MAX_NEW_TOKENS):
    input_model = tokenizer(teks, return_tensors="pt", truncation=True, max_length=MAX_INPUT_TOKENS)
    hasil = generate_ringkasan(input_model, tokenizer, model, max_new_tokens=max_new_tokens)
    return tokenizer.decode(hasil, skip_special_tokens=True)


def generate_ringkasan(input_model, tokenizer, model, *, max_new_tokens=MAX_NEW_TOKENS):
    with torch.inference_mode():
        hasil = model.generate(
            **input_model,
            decoder_start_token_id=tokenizer.cls_token_id,
            eos_token_id=tokenizer.sep_token_id,
            pad_token_id=tokenizer.pad_token_id,
            max_new_tokens=max_new_tokens,
            num_beams=2,
            do_sample=False,
        )

    return hasil[0]


import torch
from transformers import BatchEncoding


def siapkan_input(token_ids, tokenizer):
    # prepare_for_model dihapus di transformers 5; untuk BERT cukup [CLS] ids [SEP]
    ids = [tokenizer.cls_token_id] + list(token_ids) + [tokenizer.sep_token_id]
    return BatchEncoding({
        "input_ids": torch.tensor([ids]),
        "attention_mask": torch.ones(1, len(ids), dtype=torch.long),
    })


def ringkas_chunking(teks, tokenizer, model, *, max_new_tokens=MAX_NEW_TOKENS):
    kapasitas = MAX_INPUT_TOKENS - tokenizer.num_special_tokens_to_add()
    token_ids = tokenizer.convert_tokens_to_ids(tokenizer.tokenize(teks))
    if len(token_ids) <= kapasitas:
        return ringkas(teks, tokenizer, model, max_new_tokens=max_new_tokens)

    token_khusus = set(tokenizer.all_special_ids)
    # Ringkas semua potongan, lalu ringkas gabungannya hingga menjadi satu hasil.
    while len(token_ids) > kapasitas:
        gabungan = []
        for awal in range(0, len(token_ids), kapasitas):
            potongan = token_ids[awal:awal + kapasitas]
            input_model = siapkan_input(potongan, tokenizer)
            hasil = generate_ringkasan(input_model, tokenizer, model).tolist()
            gabungan.extend(token for token in hasil if token not in token_khusus)
        token_ids = gabungan

    input_model = siapkan_input(token_ids, tokenizer)
    hasil = generate_ringkasan(input_model, tokenizer, model, max_new_tokens=max_new_tokens)
    return tokenizer.decode(hasil, skip_special_tokens=True)


def main():
    parser = argparse.ArgumentParser(description="Ringkas berita dari file teks.")
    parser.add_argument("artikel", type=Path)
    parser.add_argument("--chunking", action="store_true", help="Ringkas seluruh artikel secara bertahap.")
    args = parser.parse_args()

    try:
        teks = args.artikel.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeError) as error:
        parser.exit(1, f"Gagal membaca berita: {error}\n")

    if not teks:
        parser.exit(1, "File berita kosong.\n")

    print("Memuat model di CPU...", flush=True)
    mulai = perf_counter()
    tokenizer, model = muat_model()
    waktu_muat = perf_counter() - mulai

    mulai = perf_counter()
    metode = ringkas_chunking if args.chunking else ringkas
    ringkasan = metode(teks, tokenizer, model)
    waktu_inferensi = perf_counter() - mulai
    print(f"\nRingkasan\n{ringkasan}")
    print(f"\nWaktu memuat model: {waktu_muat:.2f} detik")
    print(f"Waktu inferensi: {waktu_inferensi:.2f} detik")


if __name__ == "__main__":
    main()
