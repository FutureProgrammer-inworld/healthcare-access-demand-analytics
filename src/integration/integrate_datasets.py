from pathlib import Path
import re
import pandas as pd

# ============================================================
# 1. KONFIGURASI PATH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"
OUTPUT_DIR = PROJECT_ROOT / "data" / "integration"

POPULATION_FILE = DATA_DIR / "penduduk_kabupaten_kota.csv"
PUSKESMAS_FILE = DATA_DIR / "puskesmas_kabupaten_kota.csv"

MATCHED_FILE = OUTPUT_DIR / "healthcare_integrated_matched.csv"
POPULATION_ONLY_FILE = OUTPUT_DIR / "population_only.csv"
PUSKESMAS_ONLY_FILE = OUTPUT_DIR / "puskesmas_only.csv"
REVIEW_FILE = OUTPUT_DIR / "integration_review.csv"

# ============================================================
# 2. FUNGSI NORMALISASI NAMA WILAYAH
# ============================================================

def normalize_region_name(value):
    """
    Menyeragamkan format nama provinsi/kabupaten/kota
    untuk keperluan pencocokan.

    Tidak menghapus perbedaan KABUPATEN dan KOTA karena
    keduanya dapat merupakan wilayah administratif berbeda.
    """

    if pd.isna(value):
        return ""

    value = str(value).upper().strip()

    # Menyeragamkan variasi penulisan awalan administratif.
    value = re.sub(r"^KAB\.", "KABUPATEN", value)
    value = re.sub(r"^KOTA\s+ADM\.", "KOTA ADMINISTRASI", value)

    # Menyeragamkan spasi.
    value = re.sub(r"\s+", " ", value)

    # Menghapus spasi di sekitar tanda baca.
    value = re.sub(r"\s*,\s*", ", ", value)

    return value.strip()

def add_matching_keys(df):
    """
    Menambahkan kolom kunci pencocokan provinsi dan wilayah.
    """

    df = df.copy()

    df["key_provinsi"] = df["provinsi"].apply(
        normalize_region_name
    )

    df["key_kabupaten_kota"] = df["kabupaten_kota"].apply(
        normalize_region_name
    )

    return df

# ============================================================
# 3. MEMBACA DATASET
# ============================================================

def load_datasets():

    if not POPULATION_FILE.exists():
        raise FileNotFoundError(
            f"File tidak ditemukan: {POPULATION_FILE}"
        )

    if not PUSKESMAS_FILE.exists():
        raise FileNotFoundError(
            f"File tidak ditemukan: {PUSKESMAS_FILE}"
        )

    population = pd.read_csv(
        POPULATION_FILE,
        dtype={"provinsi": str, "kabupaten_kota": str}
    )

    puskesmas = pd.read_csv(
        PUSKESMAS_FILE,
        dtype={
            "kode_kabupaten_kota": str,
            "provinsi": str,
            "kabupaten_kota": str
        }
    )

    print("Dataset berhasil dibaca.")
    print(f"Data penduduk  : {len(population):,} baris")
    print(f"Data Puskesmas : {len(puskesmas):,} baris")

    return population, puskesmas

# ============================================================
# 4. PEMERIKSAAN KOLOM DAN KUNCI
# ============================================================

def validate_datasets(population, puskesmas):

    required_population = {
        "provinsi",
        "kabupaten_kota",
        "total_penduduk"
    }

    required_puskesmas = {
        "provinsi",
        "kabupaten_kota",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas"
    }

    missing_population = required_population - set(population.columns)
    missing_puskesmas = required_puskesmas - set(puskesmas.columns)

    if missing_population:
        raise ValueError(
            f"Kolom data penduduk tidak lengkap: {missing_population}"
        )

    if missing_puskesmas:
        raise ValueError(
            f"Kolom data Puskesmas tidak lengkap: {missing_puskesmas}"
        )

    for name, df in [
        ("Penduduk", population),
        ("Puskesmas", puskesmas)
    ]:
        if df[["provinsi", "kabupaten_kota"]].isna().any().any():
            raise ValueError(
                f"Ditemukan nama wilayah kosong pada dataset {name}."
            )

# ============================================================
# 5. PEMERIKSAAN DUPLIKASI KUNCI
# ============================================================

def find_duplicate_keys(df, dataset_name):

    duplicate_mask = df.duplicated(
        subset=["key_provinsi", "key_kabupaten_kota"],
        keep=False
    )

    duplicates = df.loc[duplicate_mask].copy()

    review_rows = []

    for _, row in duplicates.iterrows():

        review_rows.append({
            "kategori": "DUPLIKASI_KUNCI",
            "dataset": dataset_name,
            "provinsi": row["provinsi"],
            "kabupaten_kota": row["kabupaten_kota"],
            "status": "PERLU_DIPERIKSA",
            "keterangan": (
                "Kombinasi provinsi dan kabupaten/kota "
                "muncul lebih dari satu kali."
            )
        })

    return review_rows

# ============================================================
# 6. INTEGRASI DATASET
# ============================================================

def integrate_datasets(population, puskesmas):

    population = add_matching_keys(population)
    puskesmas = add_matching_keys(puskesmas)

    review_rows = []

    # Periksa duplikasi sebelum merge agar tidak terjadi
    # penggandaan baris secara tidak sengaja.
    review_rows.extend(
        find_duplicate_keys(population, "POPULATION")
    )

    review_rows.extend(
        find_duplicate_keys(puskesmas, "PUSKESMAS")
    )

    if review_rows:
        review_df = pd.DataFrame(review_rows)
        review_df.to_csv(REVIEW_FILE, index=False)

        raise ValueError(
            "Ditemukan duplikasi kunci wilayah. "
            f"Periksa laporan: {REVIEW_FILE}"
        )

    # Kunci yang digunakan adalah kombinasi provinsi
    # dan kabupaten/kota.
    matching_keys = [
        "key_provinsi",
        "key_kabupaten_kota"
    ]

    # Data yang cocok pada kedua dataset.
    matched = population.merge(
        puskesmas,
        on=matching_keys,
        how="inner",
        suffixes=("_penduduk", "_puskesmas"),
        validate="one_to_one"
    )

    # Data penduduk yang tidak memiliki pasangan Puskesmas.
    population_only = population.merge(
        puskesmas[matching_keys],
        on=matching_keys,
        how="left",
        indicator=True,
        validate="one_to_one"
    )

    population_only = population_only[
        population_only["_merge"] == "left_only"
    ].drop(columns=["_merge"])

    # Data Puskesmas yang tidak memiliki pasangan penduduk.
    puskesmas_only = puskesmas.merge(
        population[matching_keys],
        on=matching_keys,
        how="left",
        indicator=True,
        validate="one_to_one"
    )

    puskesmas_only = puskesmas_only[
        puskesmas_only["_merge"] == "left_only"
    ].drop(columns=["_merge"])

    return matched, population_only, puskesmas_only, review_rows

# ============================================================
# 7. MEMBUAT LAPORAN PEMERIKSAAN
# ============================================================

def create_review_report(
    population_only,
    puskesmas_only,
    duplicate_reviews
):

    review_rows = list(duplicate_reviews)

    for _, row in population_only.iterrows():

        review_rows.append({
            "kategori": "POPULATION_ONLY",
            "dataset": "POPULATION",
            "provinsi": row["provinsi"],
            "kabupaten_kota": row["kabupaten_kota"],
            "status": "TIDAK_MEMILIKI_PASANGAN",
            "keterangan": (
                "Wilayah ditemukan pada data penduduk, "
                "tetapi tidak ditemukan pada data Puskesmas."
            )
        })

    for _, row in puskesmas_only.iterrows():

        review_rows.append({
            "kategori": "PUSKESMAS_ONLY",
            "dataset": "PUSKESMAS",
            "provinsi": row["provinsi"],
            "kabupaten_kota": row["kabupaten_kota"],
            "status": "TIDAK_MEMILIKI_PASANGAN",
            "keterangan": (
                "Wilayah ditemukan pada data Puskesmas, "
                "tetapi tidak ditemukan pada data penduduk."
            )
        })

    columns = [
        "kategori",
        "dataset",
        "provinsi",
        "kabupaten_kota",
        "status",
        "keterangan"
    ]

    review_df = pd.DataFrame(
        review_rows,
        columns=columns
    )

    return review_df

# ============================================================
# 8. MENYIMPAN HASIL INTEGRASI
# ============================================================

def save_outputs(
    matched,
    population_only,
    puskesmas_only,
    review
):

    # Kolom kunci internal tidak perlu ditampilkan
    # sebagai kolom utama hasil integrasi.
    internal_keys = [
        "key_provinsi",
        "key_kabupaten_kota"
    ]

    matched = matched.drop(
        columns=internal_keys,
        errors="ignore"
    )

    population_only = population_only.drop(
        columns=internal_keys,
        errors="ignore"
    )

    puskesmas_only = puskesmas_only.drop(
        columns=internal_keys,
        errors="ignore"
    )

    matched.to_csv(MATCHED_FILE, index=False)
    population_only.to_csv(POPULATION_ONLY_FILE, index=False)
    puskesmas_only.to_csv(PUSKESMAS_ONLY_FILE, index=False)
    review.to_csv(REVIEW_FILE, index=False)

    print("\nSeluruh hasil berhasil disimpan.")

# ============================================================
# 9. RINGKASAN HASIL
# ============================================================

def print_summary(
    population,
    puskesmas,
    matched,
    population_only,
    puskesmas_only,
    review
):

    print("\n" + "=" * 55)
    print("RINGKASAN INTEGRASI DATASET")
    print("=" * 55)

    print(f"Jumlah data penduduk       : {len(population):,}")
    print(f"Jumlah data Puskesmas      : {len(puskesmas):,}")

    print("-" * 55)

    print(f"Wilayah cocok              : {len(matched):,}")
    print(f"Penduduk tanpa pasangan    : {len(population_only):,}")
    print(f"Puskesmas tanpa pasangan   : {len(puskesmas_only):,}")

    print("-" * 55)

    print(f"Jumlah baris laporan review: {len(review):,}")

    print("=" * 55)

    print("\nFile keluaran:")
    print(f"1. {MATCHED_FILE}")
    print(f"2. {POPULATION_ONLY_FILE}")
    print(f"3. {PUSKESMAS_ONLY_FILE}")
    print(f"4. {REVIEW_FILE}")

# ============================================================
# 10. MAIN PROGRAM
# ============================================================

def main():

    population, puskesmas = load_datasets()

    validate_datasets(population, puskesmas)

    matched, population_only, puskesmas_only, duplicate_reviews = (
        integrate_datasets(population, puskesmas)
    )

    review = create_review_report(
        population_only,
        puskesmas_only,
        duplicate_reviews
    )

    save_outputs(
        matched,
        population_only,
        puskesmas_only,
        review
    )

    print_summary(
        population,
        puskesmas,
        matched,
        population_only,
        puskesmas_only,
        review
    )

if __name__ == "__main__":
    main()