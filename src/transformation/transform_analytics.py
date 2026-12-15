from pathlib import Path

import pandas as pd


# =====================================================
# 1. KONFIGURASI PATH
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "integration"
    / "healthcare_integrated_matched.csv"
)

OUTPUT_DIR = PROJECT_ROOT / "data" / "transformed"

OUTPUT_CSV = OUTPUT_DIR / "healthcare_analytics.csv"
OUTPUT_PARQUET = OUTPUT_DIR / "healthcare_analytics.parquet"
OUTPUT_REVIEW = OUTPUT_DIR / "transformation_review.csv"

YEAR = 2026


# =====================================================
# 2. DAFTAR KOLOM
# =====================================================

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

REQUIRED_COLUMNS = [
    "provinsi_penduduk",
    "kabupaten_kota_penduduk",
    "total_penduduk",
    "kode_kabupaten_kota",
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
] + AGE_COLUMNS


# =====================================================
# 3. LOAD DATA
# =====================================================

def load_data():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"File input tidak ditemukan: {INPUT_FILE}"
        )

    df = pd.read_csv(INPUT_FILE)

    missing_columns = [
        col for col in REQUIRED_COLUMNS
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Kolom wajib tidak ditemukan: {missing_columns}"
        )

    print(f"Data berhasil dibaca: {len(df)} baris")

    return df


# =====================================================
# 4. CLEANING DAN STANDARDISASI
# =====================================================

def clean_data(df):
    df = df.copy()

    # Standardisasi nama wilayah
    df["provinsi"] = (
        df["provinsi_penduduk"]
        .astype("string")
        .str.strip()
        .str.upper()
    )

    df["kabupaten_kota"] = (
        df["kabupaten_kota_penduduk"]
        .astype("string")
        .str.strip()
    )

    # Konversi kolom numerik
    numeric_columns = [
        "total_penduduk",
        "kode_kabupaten_kota",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas",
    ] + AGE_COLUMNS

    for col in numeric_columns:
        df[col] = pd.to_numeric(
            df[col],
            errors="coerce"
        )

    # Memeriksa nilai kosong
    if df[REQUIRED_COLUMNS].isnull().any().any():
        raise ValueError(
            "Ditemukan nilai kosong atau nilai numerik "
            "yang tidak dapat dikonversi."
        )

    # Memeriksa nilai negatif
    if (df[numeric_columns] < 0).any().any():
        raise ValueError(
            "Ditemukan nilai numerik negatif."
        )

    # Memeriksa duplikasi wilayah
    if df.duplicated(
        subset=["provinsi", "kabupaten_kota"]
    ).any():
        raise ValueError(
            "Ditemukan duplikasi wilayah."
        )

    # Memeriksa konsistensi jumlah Puskesmas
    check_total = (
        df["non_rawat_inap"] + df["rawat_inap"]
    )

    if not check_total.equals(df["total_puskesmas"]):
        raise ValueError(
            "Jumlah Puskesmas tidak sesuai dengan "
            "penjumlahan rawat inap dan non-rawat inap."
        )

    if (df["total_puskesmas"] <= 0).any():
        raise ValueError(
            "Ditemukan wilayah tanpa Puskesmas "
            "pada dataset matched."
        )

    if (df["total_penduduk"] <= 0).any():
        raise ValueError(
            "Ditemukan total penduduk nol atau negatif."
        )

    return df


# =====================================================
# 5. TRANSFORMASI INDIKATOR ANALITIK
# =====================================================

def create_analytics(df):
    result = pd.DataFrame()

    # Identitas wilayah
    result["kode_kabupaten_kota"] = (
        df["kode_kabupaten_kota"].astype("int64")
    )

    result["provinsi"] = df["provinsi"]
    result["kabupaten_kota"] = df["kabupaten_kota"]

    # Tahun pengamatan
    result["tahun"] = YEAR

    # Data penduduk
    result["total_penduduk"] = (
        df["total_penduduk"].astype("int64")
    )

    # Data kelompok umur
    for col in AGE_COLUMNS:
        result[col] = df[col].astype("int64")

    # Data Puskesmas
    result["non_rawat_inap"] = (
        df["non_rawat_inap"].astype("int64")
    )

    result["rawat_inap"] = (
        df["rawat_inap"].astype("int64")
    )

    result["total_puskesmas"] = (
        df["total_puskesmas"].astype("int64")
    )

    # Indikator: penduduk per Puskesmas
    result["penduduk_per_puskesmas"] = (
        result["total_penduduk"]
        / result["total_puskesmas"]
    ).round(2)

    # Indikator: Puskesmas per 100.000 penduduk
    result["puskesmas_per_100k"] = (
        result["total_puskesmas"]
        / result["total_penduduk"]
        * 100000
    ).round(4)

    # Persentase Puskesmas rawat inap
    result["persentase_rawat_inap"] = (
        result["rawat_inap"]
        / result["total_puskesmas"]
        * 100
    ).round(2)

    # Persentase penduduk per kelompok umur
    for col in AGE_COLUMNS:
        percentage_col = f"persen_{col}"

        result[percentage_col] = (
            result[col]
            / result["total_penduduk"]
            * 100
        ).round(2)

    return result


# =====================================================
# 6. SIMPAN HASIL DAN LAPORAN
# =====================================================

def save_outputs(df):
    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    df.to_csv(
        OUTPUT_CSV,
        index=False
    )

    df.to_parquet(
        OUTPUT_PARQUET,
        index=False,
        engine="pyarrow"
    )

    review = pd.DataFrame([
        {
            "pemeriksaan": "Jumlah data hasil transformasi",
            "hasil": len(df),
            "status": "PASS"
        },
        {
            "pemeriksaan": "Duplikasi wilayah",
            "hasil": int(
                df.duplicated(
                    ["provinsi", "kabupaten_kota"]
                ).sum()
            ),
            "status": "PASS"
        },
        {
            "pemeriksaan": "Nilai kosong",
            "hasil": int(df.isnull().sum().sum()),
            "status": "PASS"
        },
        {
            "pemeriksaan": "Jumlah tahun pengamatan",
            "hasil": df["tahun"].nunique(),
            "status": "PASS"
        },
    ])

    review.to_csv(
        OUTPUT_REVIEW,
        index=False
    )

    print("\nHASIL TRANSFORMASI BERHASIL")
    print(f"CSV     : {OUTPUT_CSV}")
    print(f"Parquet : {OUTPUT_PARQUET}")
    print(f"Review  : {OUTPUT_REVIEW}")
    print(f"Jumlah baris: {len(df)}")


# =====================================================
# 7. MAIN
# =====================================================

def main():
    print("=== HEALTHCARE ANALYTICS TRANSFORMATION ===")

    raw_df = load_data()

    clean_df = clean_data(raw_df)

    analytics_df = create_analytics(clean_df)

    save_outputs(analytics_df)

    print("\nCONTOH HASIL:")
    print(
        analytics_df[
            [
                "provinsi",
                "kabupaten_kota",
                "total_penduduk",
                "total_puskesmas",
                "penduduk_per_puskesmas",
                "puskesmas_per_100k",
            ]
        ].head(5).to_string(index=False)
    )

    print("\nTRANSFORMASI SELESAI.")


if __name__ == "__main__":
    main()
