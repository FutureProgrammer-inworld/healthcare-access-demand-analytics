"""
Ekstraksi rekap jumlah Puskesmas menurut kabupaten/kota dari PDF
Kepmenkes Nomor HK.01.07/MENKES/1206/2026.

Input default:
    data/raw/2026kepmenkes1206.pdf

Halaman PDF:
    5 sampai 42 (inklusif)

Output:
    data/processed/puskesmas_kabupaten_kota.csv
    data/processed/puskesmas_rekap_provinsi.csv
    data/processed/puskesmas_extraction_review.csv

Jalankan dari folder utama Final_proyek:
    python .\\src\\ingestion\\extract_puskesmas_kabkota.py

Catatan:
- Baris kabupaten/kota dikenali dari pola:
  KODE NAMA_WILAYAH NON_RAWAT_INAP RAWAT_INAP JUMLAH
- Baris JUMLAH provinsi tidak dimasukkan sebagai kabupaten/kota.
- Hasil tetap perlu diverifikasi dengan PDF sumber.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

import pdfplumber


FIRST_PAGE_DEFAULT = 5
LAST_PAGE_DEFAULT = 42

DETAIL_COLUMNS = [
    "kode_kabupaten_kota",
    "kabupaten_kota",
    "provinsi",
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
    "halaman_pdf",
]

RECAP_COLUMNS = [
    "provinsi",
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
    "halaman_pdf",
]

REVIEW_COLUMNS = [
    "halaman_pdf",
    "teks_asli",
    "alasan_review",
]

# Kode kabupaten/kota pada tabel contoh terdiri dari empat digit.
ROW_PATTERN = re.compile(
    r"^\s*(\d{4})\s+(.+?)\s+(\d{1,3}(?:[.,]\d{3})*|\d+)"
    r"\s+(\d{1,3}(?:[.,]\d{3})*|\d+)"
    r"\s+(\d{1,3}(?:[.,]\d{3})*|\d+)\s*$"
)

PROVINCE_PATTERN = re.compile(
    r"^\s*PROVINSI\s+(.+?)\s*$",
    flags=re.IGNORECASE,
)


def clean_spaces(value: str) -> str:
    return re.sub(r"\s+", " ", value or "").strip()


def parse_integer(value: str) -> int:
    """Ubah angka PDF menjadi integer; titik/koma pemisah ribuan dihapus."""
    return int(re.sub(r"[.,]", "", value))


def normalize_province(value: str) -> str:
    value = clean_spaces(value)
    value = re.sub(r"^PROVINSI\s+", "", value, flags=re.IGNORECASE)
    return value.upper()


def extract_province_from_page(lines: list[str]) -> str | None:
    """
    Cari baris identitas provinsi. Biasanya PDF menampilkan 'PROVINSI'
    diikuti nama provinsi pada baris yang sama.
    """
    for line in lines:
        match = PROVINCE_PATTERN.match(line)
        if match:
            province = normalize_province(match.group(1))
            # Hindari menangkap label kosong atau judul tabel.
            if province and "JUMLAH PUSKESMAS" not in province:
                return province

    # Fallback: kadang label PROVINSI dan namanya terpisah baris.
    for index, line in enumerate(lines[:-1]):
        if clean_spaces(line).upper() == "PROVINSI":
            candidate = normalize_province(lines[index + 1])
            if candidate and not re.search(r"DATA PUSAT|KAB/KOTA|KODE", candidate):
                return candidate

    return None


def parse_page(page, page_number: int):
    text = page.extract_text(x_tolerance=2, y_tolerance=3) or ""
    lines = [clean_spaces(line) for line in text.splitlines()]
    lines = [line for line in lines if line]

    province = extract_province_from_page(lines)
    detail_rows = []
    recap_rows = []
    review_rows = []

    for line in lines:
        upper_line = line.upper()

        # Jangan proses judul, header kolom, atau baris subtotal sebagai detail.
        if upper_line.startswith("PROVINSI"):
            continue
        if "KAB/KOTA" in upper_line or upper_line == "KODE":
            continue
        if upper_line.startswith("JUMLAH"):
            # Baris subtotal umumnya: JUMLAH 110 18 128
            nums = re.findall(r"\d[\d.,]*", line)
            if len(nums) >= 3 and province:
                try:
                    non_rawat = parse_integer(nums[-3])
                    rawat = parse_integer(nums[-2])
                    total = parse_integer(nums[-1])
                    recap_rows.append({
                        "provinsi": province,
                        "non_rawat_inap": non_rawat,
                        "rawat_inap": rawat,
                        "total_puskesmas": total,
                        "halaman_pdf": page_number,
                    })
                except ValueError:
                    review_rows.append({
                        "halaman_pdf": page_number,
                        "teks_asli": line,
                        "alasan_review": "Baris subtotal ditemukan tetapi angka gagal dibaca",
                    })
            continue

        match = ROW_PATTERN.match(line)
        if match:
            code, area, non_rawat, rawat, total = match.groups()
            area = clean_spaces(area)

            # Pengaman agar label bukan nama wilayah.
            if area.upper() in {"JUMLAH", "KAB/KOTA", "PROVINSI"}:
                continue

            try:
                non_rawat_value = parse_integer(non_rawat)
                rawat_value = parse_integer(rawat)
                total_value = parse_integer(total)
                detail_rows.append({
                    "kode_kabupaten_kota": code,
                    "kabupaten_kota": area.upper(),
                    "provinsi": province or "",
                    "non_rawat_inap": non_rawat_value,
                    "rawat_inap": rawat_value,
                    "total_puskesmas": total_value,
                    "halaman_pdf": page_number,
                })

                if non_rawat_value + rawat_value != total_value:
                    review_rows.append({
                        "halaman_pdf": page_number,
                        "teks_asli": line,
                        "alasan_review": (
                            "Jumlah non-rawat-inap + rawat-inap "
                            "tidak sama dengan total"
                        ),
                    })
                if not province:
                    review_rows.append({
                        "halaman_pdf": page_number,
                        "teks_asli": line,
                        "alasan_review": "Nama provinsi tidak berhasil dikenali pada halaman",
                    })
            except ValueError:
                review_rows.append({
                    "halaman_pdf": page_number,
                    "teks_asli": line,
                    "alasan_review": "Angka pada baris kabupaten/kota gagal dikonversi",
                })

    # Bila tidak ada satu pun baris wilayah pada halaman, tandai untuk diperiksa.
    if not detail_rows:
        review_rows.append({
            "halaman_pdf": page_number,
            "teks_asli": " | ".join(lines[:12]),
            "alasan_review": "Tidak ditemukan baris kabupaten/kota pada halaman ini",
        })

    return detail_rows, recap_rows, review_rows, province


def write_csv(path: Path, rows: list[dict], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as file:
        writer = csv.DictWriter(file, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Ekstrak rekap Puskesmas kabupaten/kota dari PDF halaman 5–42."
    )
    parser.add_argument("--pdf", default="data/raw/2026kepmenkes1206.pdf")
    parser.add_argument(
        "--output",
        default="data/processed/puskesmas_kabupaten_kota.csv",
    )
    parser.add_argument(
        "--recap-output",
        default="data/processed/puskesmas_rekap_provinsi.csv",
    )
    parser.add_argument(
        "--review-output",
        default="data/processed/puskesmas_extraction_review.csv",
    )
    parser.add_argument("--first-page", type=int, default=FIRST_PAGE_DEFAULT)
    parser.add_argument("--last-page", type=int, default=LAST_PAGE_DEFAULT)
    args = parser.parse_args()

    root = Path.cwd()
    pdf_path = (root / args.pdf).resolve()
    output_path = (root / args.output).resolve()
    recap_path = (root / args.recap_output).resolve()
    review_path = (root / args.review_output).resolve()

    if not pdf_path.exists():
        print(f"ERROR: PDF tidak ditemukan: {pdf_path}")
        print("Jalankan perintah dari folder utama proyek.")
        return 2

    if args.first_page < 1 or args.last_page < args.first_page:
        print("ERROR: Rentang halaman tidak valid.")
        return 2

    all_details = []
    all_recaps = []
    all_reviews = []
    page_provinces = []

    print(f"PDF: {pdf_path}")
    print(f"Memproses halaman {args.first_page}–{args.last_page}...")

    with pdfplumber.open(pdf_path) as pdf:
        if args.last_page > len(pdf.pages):
            print(f"ERROR: PDF hanya memiliki {len(pdf.pages)} halaman.")
            return 2

        for page_number in range(args.first_page, args.last_page + 1):
            page = pdf.pages[page_number - 1]
            details, recaps, reviews, province = parse_page(page, page_number)
            all_details.extend(details)
            all_recaps.extend(recaps)
            all_reviews.extend(reviews)
            page_provinces.append((page_number, province, len(details)))

            print(
                f"Halaman {page_number}: provinsi={province or 'TIDAK TERBACA'}, "
                f"baris wilayah={len(details)}, subtotal={len(recaps)}"
            )

    # Pemeriksaan global sederhana.
    codes = [row["kode_kabupaten_kota"] for row in all_details]
    duplicate_codes = sorted(
        code for code, count in Counter(codes).items() if count > 1
    )
    for code in duplicate_codes:
        all_reviews.append({
            "halaman_pdf": "",
            "teks_asli": code,
            "alasan_review": "Kode kabupaten/kota terduplikasi pada hasil ekstraksi",
        })

    province_missing = [
        page for page, province, _ in page_provinces if not province
    ]
    pages_without_detail = [
        page for page, _, count in page_provinces if count == 0
    ]

    write_csv(output_path, all_details, DETAIL_COLUMNS)
    write_csv(recap_path, all_recaps, RECAP_COLUMNS)
    write_csv(review_path, all_reviews, REVIEW_COLUMNS)

    print("\n========== RINGKASAN ==========")
    print(f"Jumlah baris kabupaten/kota : {len(all_details)}")
    print(f"Jumlah kode unik            : {len(set(codes))}")
    print(f"Jumlah kode duplikat        : {len(duplicate_codes)}")
    print(f"Jumlah subtotal provinsi    : {len(all_recaps)}")
    print(f"Halaman tanpa provinsi      : {province_missing}")
    print(f"Halaman tanpa baris wilayah : {pages_without_detail}")
    print(f"Jumlah catatan review       : {len(all_reviews)}")
    print(f"\nCSV detail : {output_path}")
    print(f"CSV rekap  : {recap_path}")
    print(f"CSV review : {review_path}")

    print(
        "\nCATATAN: Script ini memakai ekstraksi teks per baris. "
        "Jika PDF memecah satu baris tabel menjadi beberapa baris teks, "
        "baris tersebut akan masuk daftar review atau tidak terbaca. "
        "Periksa hasil CSV dan review sebelum dipakai untuk analisis."
    )

    if all_reviews or duplicate_codes or province_missing or pages_without_detail:
        print("STATUS: Perlu pemeriksaan sebelum data dinyatakan bersih.")
        return 1

    print("STATUS: Pemeriksaan otomatis awal lolos. Tetap lakukan sampling manual.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
