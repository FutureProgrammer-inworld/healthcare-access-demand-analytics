
from pathlib import Path
import sys

import pandas as pd


# ============================================================
# KONFIGURASI
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "processed"

DISTRICT_FILE = DATA_DIR / "puskesmas_kabupaten_kota.csv"
PROVINCE_FILE = DATA_DIR / "puskesmas_rekap_provinsi.csv"

REPORT_FILE = DATA_DIR / "puskesmas_validation_report.csv"

DISTRICT_COLUMNS = [
    "kode_kabupaten_kota",
    "kabupaten_kota",
    "provinsi",
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
    "halaman_pdf",
]

NUMERIC_COLUMNS = [
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
]

PROVINCE_COLUMNS = [
    "provinsi",
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
]

# Angka nasional berdasarkan ringkasan PDF halaman 4.
EXPECTED_NATIONAL = {
    "non_rawat_inap": 5989,
    "rawat_inap": 4365,
    "total_puskesmas": 10354,
}


# ============================================================
# FUNGSI BANTU
# ============================================================

results = []


def add_result(category, check, status, detail):
    results.append({
        "kategori": category,
        "pemeriksaan": check,
        "status": status,
        "detail": str(detail),
    })


def save_report():
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    pd.DataFrame(results).to_csv(
        REPORT_FILE,
        index=False,
        encoding="utf-8-sig",
    )


def check_columns(df, required, label):
    missing = [
        column for column in required
        if column not in df.columns
    ]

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


def check_numeric(df, columns, label):
    errors = []

    for column in columns:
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

    add_result(
        label,
        "Validitas nilai numerik",
        "FAIL" if errors else "PASS",
        "; ".join(errors) if errors else
        "Seluruh nilai numerik valid dan tidak negatif.",
    )


# ============================================================
# PROSES VALIDASI
# ============================================================

def main():
    print("=" * 60)
    print("VALIDASI DATA PUSKESMAS")
    print("=" * 60)

    # --------------------------------------------------------
    # 1. Periksa file input
    # --------------------------------------------------------

    print("\n[1/7] Memeriksa file input...")

    if not DISTRICT_FILE.exists():
        print(f"[ERROR] File tidak ditemukan: {DISTRICT_FILE}")
        sys.exit(1)

    if not PROVINCE_FILE.exists():
        print(f"[ERROR] File tidak ditemukan: {PROVINCE_FILE}")
        sys.exit(1)

    district = pd.read_csv(
        DISTRICT_FILE,
        dtype={"kode_kabupaten_kota": str},
    )

    province = pd.read_csv(PROVINCE_FILE)

    print(f"Data kabupaten/kota : {len(district):,}")
    print(f"Data provinsi       : {len(province):,}")

    # --------------------------------------------------------
    # 2. Struktur kolom
    # --------------------------------------------------------

    print("\n[2/7] Memeriksa struktur kolom...")

    district_ok = check_columns(
        district,
        DISTRICT_COLUMNS,
        "Kabupaten/kota",
    )

    province_ok = check_columns(
        province,
        PROVINCE_COLUMNS,
        "Provinsi",
    )

    if not district_ok or not province_ok:
        save_report()
        print("[ERROR] Struktur file tidak sesuai.")
        sys.exit(1)

    # --------------------------------------------------------
    # 3. Nilai kosong
    # --------------------------------------------------------

    print("\n[3/7] Memeriksa nilai kosong...")

    for label, df, columns in [
        ("Kabupaten/kota", district, DISTRICT_COLUMNS),
        ("Provinsi", province, PROVINCE_COLUMNS),
    ]:
        missing_count = int(df[columns].isna().sum().sum())

        add_result(
            label,
            "Nilai kosong",
            "FAIL" if missing_count else "PASS",
            f"Jumlah nilai kosong: {missing_count}",
        )

    # --------------------------------------------------------
    # 4. Nilai numerik
    # --------------------------------------------------------

    print("\n[4/7] Memeriksa nilai numerik...")

    for column in NUMERIC_COLUMNS + ["halaman_pdf"]:
        if column in district.columns:
            district[column] = pd.to_numeric(
                district[column],
                errors="coerce",
            )

    for column in NUMERIC_COLUMNS:
        if column in province.columns:
            province[column] = pd.to_numeric(
                province[column],
                errors="coerce",
            )

    # Memeriksa kembali nilai kosong setelah konversi numerik.
    for label, df, columns in [
        ("Kabupaten/kota", district, NUMERIC_COLUMNS + ["halaman_pdf"]),
        ("Provinsi", province, NUMERIC_COLUMNS),
    ]:
        invalid = df[columns].isna().sum()

        if invalid.sum() > 0:
            add_result(
                label,
                "Konversi numerik",
                "FAIL",
                f"Nilai numerik tidak valid: {invalid[invalid > 0].to_dict()}",
            )
        else:
            add_result(
                label,
                "Konversi numerik",
                "PASS",
                "Seluruh kolom numerik dapat dikonversi.",
            )

    # Jika konversi gagal, jangan lanjut ke perhitungan.
    if district[NUMERIC_COLUMNS + ["halaman_pdf"]].isna().any().any() or \
       province[NUMERIC_COLUMNS].isna().any().any():
        save_report()
        print("[ERROR] Terdapat nilai numerik yang tidak valid.")
        sys.exit(1)

    check_numeric(
        district,
        NUMERIC_COLUMNS + ["halaman_pdf"],
        "Kabupaten/kota",
    )

    check_numeric(
        province,
        NUMERIC_COLUMNS,
        "Provinsi",
    )

    # --------------------------------------------------------
    # 5. Duplikasi
    # --------------------------------------------------------

    print("\n[5/7] Memeriksa duplikasi...")

    duplicate_code = district.duplicated(
        subset=["kode_kabupaten_kota"],
        keep=False,
    )

    duplicate_name = district.duplicated(
        subset=["provinsi", "kabupaten_kota"],
        keep=False,
    )

    duplicate_province = province.duplicated(
        subset=["provinsi"],
        keep=False,
    )

    for label, duplicate in [
        ("Duplikasi kode kabupaten/kota", duplicate_code),
        ("Duplikasi nama kabupaten/kota", duplicate_name),
        ("Duplikasi provinsi", duplicate_province),
    ]:
        add_result(
            "Duplikasi",
            label,
            "FAIL" if duplicate.any() else "PASS",
            f"Jumlah baris duplikat: {int(duplicate.sum())}",
        )

    # --------------------------------------------------------
    # 6. Konsistensi perhitungan dan agregasi
    # --------------------------------------------------------

    print("\n[6/7] Memeriksa konsistensi jumlah dan agregasi...")

    calculated_total = (
        district["non_rawat_inap"] + district["rawat_inap"]
    )

    total_mismatch = (
        calculated_total != district["total_puskesmas"]
    )

    add_result(
        "Kabupaten/kota",
        "Non-rawat inap + rawat inap = total",
        "FAIL" if total_mismatch.any() else "PASS",
        f"Jumlah wilayah tidak sesuai: {int(total_mismatch.sum())}",
    )

    # Agregasi data kabupaten/kota menjadi provinsi.
    district_aggregate = (
        district.groupby("provinsi")[NUMERIC_COLUMNS]
        .sum()
        .sort_index()
    )

    province_aggregate = (
        province.set_index("provinsi")[NUMERIC_COLUMNS]
        .sort_index()
    )

    missing_province = sorted(
        set(district_aggregate.index) - set(province_aggregate.index)
    )

    extra_province = sorted(
        set(province_aggregate.index) - set(district_aggregate.index)
    )

    if missing_province or extra_province:
        add_result(
            "Agregasi",
            "Kelengkapan provinsi",
            "FAIL",
            (
                f"Rekap tidak ditemukan: {missing_province}; "
                f"Detail tidak ditemukan: {extra_province}"
            ),
        )
    else:
        differences = []

        for prov in district_aggregate.index:
            for column in NUMERIC_COLUMNS:
                detail_value = district_aggregate.loc[prov, column]
                summary_value = province_aggregate.loc[prov, column]

                if detail_value != summary_value:
                    differences.append(
                        f"{prov} - {column}: "
                        f"detail={detail_value}, rekap={summary_value}"
                    )

        add_result(
            "Agregasi",
            "Kabupaten/kota ke provinsi",
            "FAIL" if differences else "PASS",
            " | ".join(differences[:20]) if differences else
            "Seluruh kabupaten/kota sesuai dengan rekap provinsi.",
        )

    # --------------------------------------------------------
    # 7. Rekap nasional dari PDF
    # --------------------------------------------------------

    print("\n[7/7] Memeriksa rekap nasional PDF...")

    national_total = district[NUMERIC_COLUMNS].sum()

    differences = []

    for column, expected in EXPECTED_NATIONAL.items():
        actual = int(national_total[column])

        if actual != expected:
            differences.append(
                f"{column}: hasil={actual}, PDF={expected}"
            )

    add_result(
        "Nasional",
        "Kesesuaian dengan rekap nasional PDF",
        "FAIL" if differences else "PASS",
        (
            " | ".join(differences)
            if differences
            else "Total kabupaten/kota sesuai dengan ringkasan PDF."
        ),
    )

    # --------------------------------------------------------
    # HASIL AKHIR
    # --------------------------------------------------------

    save_report()

    report = pd.DataFrame(results)

    print("\n" + "=" * 60)
    print("RINGKASAN HASIL VALIDASI PUSKESMAS")
    print("=" * 60)

    print(report.to_string(index=False))

    failed = int((report["status"] == "FAIL").sum())

    print("\n" + "-" * 60)
    print(f"Total pemeriksaan : {len(report)}")
    print(f"PASS              : {(report['status'] == 'PASS').sum()}")
    print(f"FAIL              : {failed}")
    print(f"Laporan           : {REPORT_FILE}")

    if failed:
        print("\n[VALIDASI GAGAL] Periksa laporan sebelum melanjutkan.")
        sys.exit(1)

    print("\n[VALIDASI BERHASIL] Seluruh pemeriksaan lolos.")


if __name__ == "__main__":
    main()
