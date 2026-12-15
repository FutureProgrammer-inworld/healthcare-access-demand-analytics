
from pathlib import Path
import re
import sys

import pandas as pd


# ============================================================
# KONFIGURASI
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[1]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "raw"
    / "_Jumlah Penduduk menurut Kabupaten_Kota dan Kelompok Umur, 2026.csv"
)

OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"

OUTPUT_DISTRICT = OUTPUT_DIR / "penduduk_kabupaten_kota.csv"
OUTPUT_PROVINCE = OUTPUT_DIR / "penduduk_rekap_provinsi.csv"
OUTPUT_NATIONAL = OUTPUT_DIR / "penduduk_rekap_nasional.csv"
OUTPUT_REVIEW = OUTPUT_DIR / "population_cleaning_review.csv"


AGE_COLUMNS = [
    "umur_0_4",
    "umur_5_9",
    "umur_10_14",
    "umur_15_19",
    "umur_20_24",
    "umur_25_29",
    "umur_30_34",
    "umur_35_39",
    "umur_40_44",
    "umur_45_49",
    "umur_50_54",
    "umur_55_59",
    "umur_60_64",
    "umur_65_69",
    "umur_70_74",
    "umur_75_plus",
]

COLUMNS = ["wilayah", "total_penduduk"] + AGE_COLUMNS


# ============================================================
# FUNGSI BANTU
# ============================================================

def is_province_name(value: str) -> bool:
    """
    Mengenali baris provinsi berdasarkan format nama
    yang ditulis menggunakan huruf kapital seluruhnya.
    """
    value = str(value).strip()

    if not value:
        return False

    # Baris provinsi pada file sumber menggunakan huruf kapital.
    # Baris Indonesia ditangani secara terpisah.
    return (
        value != "INDONESIA"
        and any(char.isalpha() for char in value)
        and value == value.upper()
    )


def normalize_name(value: str) -> str:
    """Membersihkan spasi berlebih pada nama wilayah."""
    return re.sub(r"\s+", " ", str(value)).strip()


# ============================================================
# PROSES UTAMA
# ============================================================

def main():
    print("=" * 60)
    print("CLEANING DATA PENDUDUK INDONESIA 2026")
    print("=" * 60)

    if not INPUT_FILE.exists():
        print(f"[ERROR] File input tidak ditemukan:\n{INPUT_FILE}")
        sys.exit(1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    print("\n[1/6] Membaca file CSV mentah...")

    raw = pd.read_csv(
        INPUT_FILE,
        skiprows=4,
        header=None,
        dtype=str,
        encoding="utf-8-sig",
        keep_default_na=False,
    )

    if raw.shape[1] != len(COLUMNS):
        print(
            "[ERROR] Jumlah kolom tidak sesuai.\n"
            f"Kolom ditemukan: {raw.shape[1]}\n"
            f"Kolom yang diharapkan: {len(COLUMNS)}"
        )
        sys.exit(1)

    raw.columns = COLUMNS
    raw["wilayah"] = raw["wilayah"].map(normalize_name)

    print(f"Jumlah baris sumber: {len(raw):,}")
    print(f"Jumlah kolom sumber: {len(raw.columns)}")

    print("\n[2/6] Mengubah kolom numerik...")

    numeric_columns = ["total_penduduk"] + AGE_COLUMNS

    for column in numeric_columns:
        raw[column] = pd.to_numeric(
            raw[column].str.replace(",", "", regex=False).str.strip(),
            errors="coerce",
        )

    review_records = []

    # Baris yang tidak memiliki nama wilayah atau angka tidak lengkap
    invalid_rows = raw[
        (raw["wilayah"] == "")
        | raw[numeric_columns].isna().any(axis=1)
    ]

    for index, row in invalid_rows.iterrows():
        review_records.append({
            "baris_sumber": int(index) + 5,
            "wilayah": row["wilayah"],
            "masalah": "Nama wilayah kosong atau nilai numerik tidak valid",
        })

    # Hanya lanjut dengan baris yang memiliki nama dan angka lengkap.
    valid = raw[
        (raw["wilayah"] != "")
        & raw[numeric_columns].notna().all(axis=1)
    ].copy()

    for column in numeric_columns:
        valid[column] = valid[column].astype("int64")

    print(f"Baris valid: {len(valid):,}")
    print(f"Baris perlu ditinjau: {len(invalid_rows):,}")

    print("\n[3/6] Memisahkan data provinsi dan nasional...")

    national_mask = valid["wilayah"].str.upper().eq("INDONESIA")
    province_mask = valid["wilayah"].map(is_province_name)

    national = valid[national_mask].copy()
    provinces = valid[province_mask & ~national_mask].copy()
    districts = valid[~province_mask & ~national_mask].copy()

    if len(national) != 1:
        print(
            "[ERROR] Seharusnya ditemukan tepat satu baris INDONESIA, "
            f"tetapi ditemukan {len(national)}."
        )
        sys.exit(1)

    if provinces.empty:
        print("[ERROR] Tidak ditemukan baris rekap provinsi.")
        sys.exit(1)

    if districts.empty:
        print("[ERROR] Tidak ditemukan baris kabupaten/kota.")
        sys.exit(1)

    print(f"Rekap provinsi: {len(provinces):,}")
    print(f"Rekap kabupaten/kota: {len(districts):,}")
    print(f"Rekap nasional: {len(national):,}")

    print("\n[4/6] Mengisi nama provinsi untuk setiap kabupaten/kota...")

    province_lookup = []
    current_province = None

    # Membaca baris sesuai urutan sumber agar setiap kabupaten/kota
    # mendapatkan provinsi yang menaunginya.
    for _, row in valid.iterrows():
        region = row["wilayah"]

        if region.upper() == "INDONESIA":
            continue

        if is_province_name(region):
            current_province = region
            continue

        if current_province is None:
            review_records.append({
                "baris_sumber": None,
                "wilayah": region,
                "masalah": "Kabupaten/kota tidak memiliki provinsi induk",
            })
            continue

        province_lookup.append({
            "provinsi": current_province,
            "kabupaten_kota": region,
            **{column: row[column] for column in numeric_columns},
        })

    district_clean = pd.DataFrame(province_lookup)

    if district_clean.empty:
        print("[ERROR] Tidak ada data kabupaten/kota yang berhasil diproses.")
        sys.exit(1)

    print(f"Data kabupaten/kota terstruktur: {len(district_clean):,}")

    print("\n[5/6] Memeriksa konsistensi kelompok umur...")

    district_clean["jumlah_kelompok_umur"] = (
        district_clean[AGE_COLUMNS].sum(axis=1)
    )

    district_clean["selisih_total_dan_umur"] = (
        district_clean["total_penduduk"]
        - district_clean["jumlah_kelompok_umur"]
    )

    mismatch = district_clean[
        district_clean["selisih_total_dan_umur"] != 0
    ]

    for _, row in mismatch.iterrows():
        review_records.append({
            "baris_sumber": None,
            "wilayah": row["kabupaten_kota"],
            "masalah": (
                "Total penduduk berbeda dengan jumlah kelompok umur: "
                f"selisih {row['selisih_total_dan_umur']}"
            ),
        })

    # Kolom bantu tidak disertakan dalam data utama.
    district_clean = district_clean.drop(
        columns=["jumlah_kelompok_umur", "selisih_total_dan_umur"]
    )

    province_clean = provinces.rename(
        columns={"wilayah": "provinsi"}
    ).copy()

    national_clean = national.rename(
        columns={"wilayah": "wilayah"}
    ).copy()

    # Memeriksa nilai negatif
    for column in numeric_columns:
        negative = district_clean[district_clean[column] < 0]

        for _, row in negative.iterrows():
            review_records.append({
                "baris_sumber": None,
                "wilayah": row["kabupaten_kota"],
                "masalah": f"Nilai negatif pada kolom {column}",
            })

    print("\n[6/6] Menyimpan hasil cleaning...")

    district_clean.to_csv(
        OUTPUT_DISTRICT,
        index=False,
        encoding="utf-8-sig",
    )

    province_clean.to_csv(
        OUTPUT_PROVINCE,
        index=False,
        encoding="utf-8-sig",
    )

    national_clean.to_csv(
        OUTPUT_NATIONAL,
        index=False,
        encoding="utf-8-sig",
    )

    review_df = pd.DataFrame(
        review_records,
        columns=["baris_sumber", "wilayah", "masalah"],
    )

    review_df.to_csv(
        OUTPUT_REVIEW,
        index=False,
        encoding="utf-8-sig",
    )

    print("\n" + "=" * 60)
    print("HASIL CLEANING")
    print("=" * 60)
    print(f"Kabupaten/kota : {len(district_clean):,} baris")
    print(f"Provinsi       : {len(province_clean):,} baris")
    print(f"Nasional       : {len(national_clean):,} baris")
    print(f"Perlu ditinjau : {len(review_df):,} temuan")

    print("\nFile output:")
    print(f"- {OUTPUT_DISTRICT}")
    print(f"- {OUTPUT_PROVINCE}")
    print(f"- {OUTPUT_NATIONAL}")
    print(f"- {OUTPUT_REVIEW}")

    print("\nSelesai.")


if __name__ == "__main__":
    main()
