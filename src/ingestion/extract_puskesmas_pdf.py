"""
Ekstraksi data Puskesmas individu dari PDF Kepmenkes 1206/2026.

Sumber:
  data/raw/2026kepmenkes1206.pdf

Halaman:
  43 sampai 400 (nomor halaman PDF, inklusif)

Output:
  data/processed/puskesmas_individu.csv
  data/processed/puskesmas_extraction_review.csv

Jalankan dari folder utama proyek:
  python .\src\ingestion\extract_puskesmas_pdf.py

Dependensi:
  pip install pdfplumber
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

import pdfplumber


# Batas kolom horizontal (koordinat x PDF) berdasarkan pemeriksaan halaman 43.
# Batas dibuat tidak saling tumpang tindih agar teks tidak masuk ke dua kolom.
COLUMN_RANGES = {
    "nomor_urut": (75, 108),
    "kode_puskesmas": (108, 158),
    "nama_puskesmas": (158, 245),
    "alamat": (245, 520),
    "kecamatan": (520, 630),
    "kabupaten_kota": (630, 730),
    "provinsi": (730, 800),
    "kemampuan_pelayanan": (800, 860),
    "karakteristik_wilayah_kerja": (860, 950),
}

OUTPUT_COLUMNS = [
    "nomor_urut",
    "kode_puskesmas",
    "nama_puskesmas",
    "alamat",
    "kecamatan",
    "kabupaten_kota",
    "provinsi",
    "kemampuan_pelayanan",
    "karakteristik_wilayah_kerja",
    "halaman_pdf",
]

EXPECTED_RECORDS = 10354
FIRST_PDF_PAGE = 43
LAST_PDF_PAGE = 400


def clean_text(value: str) -> str:
    """Rapikan spasi tanpa mengubah ejaan atau kapitalisasi sumber."""
    value = re.sub(r"\s+", " ", value or "")
    return value.strip(" \t\r\n,;")


def get_words(page: Any) -> list[dict[str, Any]]:
    """Ambil kata beserta koordinatnya dari satu halaman PDF."""
    return page.extract_words(
        x_tolerance=2,
        y_tolerance=3,
        keep_blank_chars=False,
        use_text_flow=False,
    ) or []


def find_row_anchors(words: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Cari nomor urut pada kolom paling kiri.
    Nomor urut dipakai sebagai penanda awal setiap baris fasilitas.
    """
    anchors = []
    for word in words:
        text = clean_text(word.get("text", ""))
        x0 = float(word.get("x0", 0))
        if 75 <= x0 < 108 and re.fullmatch(r"\d{1,5}", text):
            anchors.append(
                {
                    "number": int(text),
                    "top": float(word["top"]),
                    "bottom": float(word["bottom"]),
                }
            )

    # Urutkan dari atas ke bawah, lalu hilangkan anchor duplikat pada posisi sama.
    anchors.sort(key=lambda item: (item["top"], item["number"]))
    unique = []
    seen = set()
    for anchor in anchors:
        key = (anchor["number"], round(anchor["top"], 1))
        if key not in seen:
            unique.append(anchor)
            seen.add(key)
    return unique


def words_for_row(
    words: list[dict[str, Any]],
    upper: float,
    lower: float,
) -> list[dict[str, Any]]:
    """Ambil kata yang titik tengah vertikalnya berada pada rentang baris."""
    selected = []
    for word in words:
        midpoint = (float(word["top"]) + float(word["bottom"])) / 2
        if upper <= midpoint < lower:
            selected.append(word)
    return selected


def extract_column(row_words: list[dict[str, Any]], column: str) -> str:
    """Gabungkan kata dalam rentang x suatu kolom, berurutan dari kiri ke kanan."""
    x_min, x_max = COLUMN_RANGES[column]
    selected = [
        word
        for word in row_words
        if x_min <= float(word["x0"]) < x_max
    ]
    selected.sort(key=lambda item: (float(item["top"]), float(item["x0"])))

    # Pengaman untuk header tabel yang kadang terbaca sebagai teks baris.
    header_words = {
        "NO", "KODE", "NAMA", "PUSKESMAS", "ALAMAT", "KECAMATAN",
        "KABUPATEN", "KOTA", "PROVINSI", "KEMAMPUAN", "PELAYANAN",
        "KARAKTERISTIK", "WILAYAH", "KERJA",
    }
    filtered = [
        word for word in selected
        if clean_text(word["text"]).upper() not in header_words
    ]
    return clean_text(" ".join(word["text"] for word in filtered))


def extract_page(page: Any, pdf_page_number: int) -> list[dict[str, Any]]:
    words = get_words(page)
    anchors = find_row_anchors(words)
    if not anchors:
        return []

    page_height = float(page.height)
    records = []

    for index, anchor in enumerate(anchors):
        # Batas tengah antar nomor urut menjaga teks multi-baris tetap
        # terhubung ke fasilitas yang benar.
        upper = (
            (anchors[index - 1]["top"] + anchor["top"]) / 2
            if index > 0
            else max(0.0, anchor["top"] - 5.0)
        )
        lower = (
            (anchor["top"] + anchors[index + 1]["top"]) / 2
            if index + 1 < len(anchors)
            else page_height
        )

        row_words = words_for_row(words, upper, lower)
        record = {
            "nomor_urut": str(anchor["number"]),
            "halaman_pdf": str(pdf_page_number),
        }
        for column in COLUMN_RANGES:
            if column == "nomor_urut":
                continue
            record[column] = extract_column(row_words, column)

        records.append(record)

    return records


def validate_records(records: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Pisahkan baris yang perlu ditinjau dan hitung ringkasan kualitas."""
    review = []
    required = [
        "kode_puskesmas",
        "nama_puskesmas",
        "kecamatan",
        "kabupaten_kota",
        "provinsi",
        "kemampuan_pelayanan",
        "karakteristik_wilayah_kerja",
    ]

    for row in records:
        reasons = []
        if not re.fullmatch(r"\d{10}", row.get("kode_puskesmas", "")):
            reasons.append("kode_puskesmas bukan 10 digit atau tidak terbaca")

        for field in required:
            if not row.get(field, "").strip():
                reasons.append(f"{field} kosong")

        if row.get("kemampuan_pelayanan", "").strip().lower() not in {
            "rawat inap",
            "non rawat inap",
        }:
            reasons.append("nilai kemampuan_pelayanan perlu diperiksa")

        if row.get("karakteristik_wilayah_kerja", "").strip().lower() not in {
            "perdesaan",
            "perkotaan",
            "terpencil",
            "sangat terpencil",
        }:
            reasons.append("nilai karakteristik_wilayah_kerja perlu diperiksa")

        if reasons:
            review.append(
                {
                    "nomor_urut": row.get("nomor_urut", ""),
                    "halaman_pdf": row.get("halaman_pdf", ""),
                    "kode_puskesmas": row.get("kode_puskesmas", ""),
                    "nama_puskesmas": row.get("nama_puskesmas", ""),
                    "alasan_review": "; ".join(reasons),
                }
            )

    codes = [row.get("kode_puskesmas", "") for row in records if row.get("kode_puskesmas", "")]
    numbers = [int(row["nomor_urut"]) for row in records if row.get("nomor_urut", "").isdigit()]
    duplicate_codes = [code for code, count in Counter(codes).items() if count > 1]

    summary = {
        "jumlah_baris_terekstrak": len(records),
        "jumlah_kode_terisi": len(codes),
        "jumlah_kode_unik": len(set(codes)),
        "jumlah_kode_duplikat": len(duplicate_codes),
        "jumlah_baris_perlu_review": len(review),
        "nomor_urut_min": min(numbers) if numbers else None,
        "nomor_urut_max": max(numbers) if numbers else None,
        "jumlah_sesuai_target_10354": len(records) == EXPECTED_RECORDS,
        "contoh_kode_duplikat": duplicate_codes[:10],
    }
    return records, review, summary


def write_csv(path: Path, rows: list[dict[str, Any]], fieldnames: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ekstrak daftar Puskesmas individu dari halaman 43–400 PDF."
    )
    parser.add_argument(
        "--pdf",
        default="data/raw/2026kepmenkes1206.pdf",
        help="Lokasi PDF relatif terhadap folder utama proyek.",
    )
    parser.add_argument(
        "--output",
        default="data/processed/puskesmas_individu.csv",
        help="Lokasi CSV hasil ekstraksi.",
    )
    parser.add_argument(
        "--review-output",
        default="data/processed/puskesmas_extraction_review.csv",
        help="Lokasi CSV baris yang perlu diperiksa manual.",
    )
    parser.add_argument("--first-page", type=int, default=FIRST_PDF_PAGE)
    parser.add_argument("--last-page", type=int, default=LAST_PDF_PAGE)
    args = parser.parse_args()

    project_root = Path.cwd()
    pdf_path = (project_root / args.pdf).resolve()
    output_path = (project_root / args.output).resolve()
    review_path = (project_root / args.review_output).resolve()

    if not pdf_path.exists():
        print(f"ERROR: File PDF tidak ditemukan: {pdf_path}")
        print("Jalankan perintah dari folder utama proyek atau gunakan --pdf.")
        return 2

    if args.first_page < 1 or args.last_page < args.first_page:
        print("ERROR: Rentang halaman tidak valid.")
        return 2

    print(f"PDF       : {pdf_path}")
    print(f"Halaman   : {args.first_page}–{args.last_page}")
    print("Memulai ekstraksi. Proses dapat memerlukan beberapa menit...")

    records: list[dict[str, Any]] = []
    with pdfplumber.open(pdf_path) as pdf:
        if args.last_page > len(pdf.pages):
            print(
                f"ERROR: PDF hanya memiliki {len(pdf.pages)} halaman, "
                f"sedangkan halaman akhir yang diminta {args.last_page}."
            )
            return 2

        for page_number in range(args.first_page, args.last_page + 1):
            page = pdf.pages[page_number - 1]  # indeks Python dimulai dari 0
            page_records = extract_page(page, page_number)
            records.extend(page_records)

            if (
                page_number == args.first_page
                or page_number == args.last_page
                or page_number % 25 == 0
            ):
                print(
                    f"Halaman {page_number}/{args.last_page}: "
                    f"{len(page_records)} baris; total sementara {len(records)}"
                )

    records, review, summary = validate_records(records)

    write_csv(output_path, records, OUTPUT_COLUMNS)
    write_csv(
        review_path,
        review,
        [
            "nomor_urut",
            "halaman_pdf",
            "kode_puskesmas",
            "nama_puskesmas",
            "alasan_review",
        ],
    )

    print("\n=== RINGKASAN EKSTRAKSI ===")
    for key, value in summary.items():
        print(f"{key}: {value}")
    print(f"\nCSV hasil   : {output_path}")
    print(f"CSV review  : {review_path}")

    if len(records) != EXPECTED_RECORDS:
        print(
            "\nPERINGATAN: Jumlah hasil tidak sama dengan target 10.354. "
            "Jangan gunakan hasil ini sebagai data final sebelum diperiksa."
        )
        return 1

    if review:
        print(
            "\nPERINGATAN: Ada baris yang perlu diperiksa. "
            "Buka puskesmas_extraction_review.csv sebelum melanjutkan."
        )
        return 1

    if summary["jumlah_kode_duplikat"] > 0:
        print("\nPERINGATAN: Ditemukan kode Puskesmas duplikat.")
        return 1

    print(
        "\nEkstraksi memenuhi pemeriksaan awal jumlah baris, "
        "kelengkapan kolom, dan keunikan kode."
    )
    print(
        "Tetap lakukan pemeriksaan sampel terhadap PDF sumber sebelum "
        "menetapkan CSV sebagai data bersih."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
