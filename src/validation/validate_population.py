
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# KONFIGURASI
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data" / "processed"

DISTRICT_FILE = DATA_DIR / "penduduk_kabupaten_kota.csv"
PROVINCE_FILE = DATA_DIR / "penduduk_rekap_provinsi.csv"
NATIONAL_FILE = DATA_DIR / "penduduk_rekap_nasional.csv"

REPORT_FILE = DATA_DIR / "population_validation_report.csv"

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

NUMERIC_COLUMNS = ["total_penduduk"] + AGE_COLUMNS
DISTRICT_COLUMNS = ["provinsi", "kabupaten_kota"] + NUMERIC_COLUMNS
PROVINCE_COLUMNS = ["provinsi"] + NUMERIC_COLUMNS


# ============================================================
# FUNGSI VALIDASI
# ============================================================

results = []


def add_result(category, check, status, detail):
    results.append({
        "kategori": category,
        "pemeriksaan": check,
        "status": status,
        "detail": str(detail),
    })


def check_required_columns(df, required, label):
    missing = [column for column in required if column not in df.columns]

    if missing:
        add_result(
            label,
            "Kelengkapan kolom",
            "FAIL",
            f"Kolom tidak ditemukan: {missing}",
        )
        return False

    add_result(
        label,
        "Kelengkapan kolom",
        "PASS",
        "Semua kolom wajib tersedia.",
    )
    return True


def check_numeric_data(df, columns, label):
    errors = []

    for column in columns:
        if column not in df.columns:
            continue

        if df[column].isna().any():
            errors.append(f"{column}: terdapat nilai kosong")
            continue

        if not pd.api.types.is_numeric_dtype(df[column]):
            errors.append(f"{column}: bukan tipe numerik")
            continue

        if (df[column] < 0).any():
            errors.append(f"{column}: terdapat nilai negatif")

        if (df[column] % 1 != 0).any():
            errors.append(f"{column}: terdapat nilai bukan bilangan bulat")

    if errors:
        add_result(
            label,
            "Validitas nilai numerik",
            "FAIL",
            "; ".join(errors),
        )
    else:
        add_result(
            label,
            "Validitas nilai numerik",
            "PASS",
            "Seluruh nilai numerik valid dan tidak negatif.",
        )


def compare_aggregates(
    detail_df,
    summary_df,
    group_column,
    summary_key,
    numeric_columns,
    label,
):
    """
    Membandingkan penjumlahan data detail dengan data rekap.
    Contoh: kabupaten/kota dibandingkan dengan provinsi.
    """

    detail_aggregate = (
        detail_df.groupby(group_column)[numeric_columns]
        .sum()
        .sort_index()
    )

    summary_aggregate = (
        summary_df.set_index(summary_key)[numeric_columns]
        .sort_index()
    )

    missing_summary = sorted(
        set(detail_aggregate.index) - set(summary_aggregate.index)
    )

    missing_detail = sorted(
        set(summary_aggregate.index) - set(detail_aggregate.index)
    )

    if missing_summary or missing_detail:
        add_result(
            label,
            "Kelengkapan wilayah pembanding",
            "FAIL",
            (
                f"Rekap tidak ditemukan: {missing_summary}; "
                f"Detail tidak ditemukan: {missing_detail}"
            ),
        )
        return

    differences = []

    for region in detail_aggregate.index:
        for column in numeric_columns:
            detail_value = detail_aggregate.loc[region, column]
            summary_value = summary_aggregate.loc[region, column]

            if detail_value != summary_value:
                differences.append(
                    f"{region} - {column}: "
                    f"detail={detail_value}, rekap={summary_value}"
                )

    if differences:
        add_result(
            label,
            "Kesesuaian nilai agregasi",
            "FAIL",
            " | ".join(differences[:20]),
        )
    else:
        add_result(
            label,
            "Kesesuaian nilai agregasi",
            "PASS",
            "Seluruh nilai detail sesuai dengan data rekap.",
        )


# ============================================================
# PROSES VALIDASI
# ============================================================

def main():
    print("=" * 60)
    print("VALIDASI DATA PENDUDUK INDONESIA 2026")
    print("=" * 60)

    required_files = [
        DISTRICT_FILE,
        PROVINCE_FILE,
        NATIONAL_FILE,
    ]

    for file in required_files:
        if not file.exists():
            print(f"[ERROR] File tidak ditemukan: {file}")
            sys.exit(1)

    print("\n[1/7] Membaca data hasil cleaning...")

    district = pd.read_csv(DISTRICT_FILE)
    province = pd.read_csv(PROVINCE_FILE)
    national = pd.read_csv(NATIONAL_FILE)

    print(f"Kabupaten/kota : {len(district):,}")
    print(f"Provinsi       : {len(province):,}")
    print(f"Nasional       : {len(national):,}")

    print("\n[2/7] Memeriksa struktur kolom...")

    district_ok = check_required_columns(
        district, DISTRICT_COLUMNS, "Kabupaten/kota"
    )

    province_ok = check_required_columns(
        province, PROVINCE_COLUMNS, "Provinsi"
    )

    national_ok = check_required_columns(
        national, NUMERIC_COLUMNS, "Nasional"
    )

    if not (district_ok and province_ok and national_ok):
        print("[ERROR] Struktur kolom tidak lengkap.")
        save_report()
        sys.exit(1)

    print("\n[3/7] Memeriksa nilai kosong...")

    for label, df, columns in [
        ("Kabupaten/kota", district, DISTRICT_COLUMNS),
        ("Provinsi", province, PROVINCE_COLUMNS),
        ("Nasional", national, NUMERIC_COLUMNS),
    ]:
        missing_count = int(df[columns].isna().sum().sum())

        add_result(
            label,
            "Nilai kosong",
            "PASS" if missing_count == 0 else "FAIL",
            f"Jumlah nilai kosong: {missing_count}",
        )

    print("\n[4/7] Memeriksa nilai numerik...")

    check_numeric_data(district, NUMERIC_COLUMNS, "Kabupaten/kota")
    check_numeric_data(province, NUMERIC_COLUMNS, "Provinsi")
    check_numeric_data(national, NUMERIC_COLUMNS, "Nasional")

    print("\n[5/7] Memeriksa duplikasi wilayah...")

    duplicate_district = district.duplicated(
        subset=["provinsi", "kabupaten_kota"],
        keep=False,
    )

    duplicate_province = province.duplicated(
        subset=["provinsi"],
        keep=False,
    )

    add_result(
        "Kabupaten/kota",
        "Duplikasi wilayah",
        "FAIL" if duplicate_district.any() else "PASS",
        f"Jumlah baris duplikat: {int(duplicate_district.sum())}",
    )

    add_result(
        "Provinsi",
        "Duplikasi wilayah",
        "FAIL" if duplicate_province.any() else "PASS",
        f"Jumlah baris duplikat: {int(duplicate_province.sum())}",
    )

    print("\n[6/7] Memeriksa jumlah kelompok umur...")

    age_sum = district[AGE_COLUMNS].sum(axis=1)
    age_mismatch = age_sum != district["total_penduduk"]

    add_result(
        "Kabupaten/kota",
        "Total penduduk vs kelompok umur",
        "FAIL" if age_mismatch.any() else "PASS",
        f"Jumlah wilayah tidak sesuai: {int(age_mismatch.sum())}",
    )

    print("\n[7/7] Membandingkan agregasi wilayah...")

    compare_aggregates(
        district,
        province,
        "provinsi",
        "provinsi",
        NUMERIC_COLUMNS,
        "Kabupaten/kota ke provinsi",
    )

    if len(national) != 1:
        add_result(
            "Nasional",
            "Jumlah baris rekap nasional",
            "FAIL",
            f"Seharusnya 1 baris, ditemukan {len(national)}.",
        )
    else:
        add_result(
            "Nasional",
            "Jumlah baris rekap nasional",
            "PASS",
            "Ditemukan tepat satu baris rekap nasional.",
        )

        province_total = province[NUMERIC_COLUMNS].sum()
        national_total = national.iloc[0][NUMERIC_COLUMNS]

        differences = []

        for column in NUMERIC_COLUMNS:
            if province_total[column] != national_total[column]:
                differences.append(
                    f"{column}: provinsi={province_total[column]}, "
                    f"nasional={national_total[column]}"
                )

        add_result(
            "Provinsi ke nasional",
            "Kesesuaian agregasi nasional",
            "WARNING" if differences else "PASS",
            (
                "Ditemukan perbedaan pada data sumber. "
                "Tidak dilakukan koreksi otomatis. "
                + " | ".join(differences[:20])
                if differences
                else "Jumlah seluruh provinsi sesuai dengan rekap nasional."
            ),
        )

    save_report()

    report = pd.DataFrame(results)

    print("\n" + "=" * 60)
    print("RINGKASAN HASIL VALIDASI")
    print("=" * 60)

    print(report.to_string(index=False))

    failed = (report["status"] == "FAIL").sum()
    warnings = (report["status"] == "WARNING").sum()

    print("\n" + "-" * 60)
    print(f"Total pemeriksaan : {len(report)}")
    print(f"PASS              : {(report['status'] == 'PASS').sum()}")
    print(f"WARNING           : {warnings}")
    print(f"FAIL              : {failed}")
    print(f"Laporan           : {REPORT_FILE}")

    if failed:
        print("\n[VALIDASI GAGAL] Periksa laporan sebelum melanjutkan.")
        sys.exit(1)

    print("\n[VALIDASI BERHASIL] Tidak ditemukan kegagalan pemeriksaan.")
    if warnings:
        print("[PERHATIAN] Terdapat ketidaksesuaian data sumber yang perlu didokumentasikan.")


def save_report():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(results).to_csv(
        REPORT_FILE,
        index=False,
        encoding="utf-8-sig",
    )


if __name__ == "__main__":
    main()
