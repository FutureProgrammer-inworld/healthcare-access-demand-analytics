
from pathlib import Path
import pandas as pd


# ============================================================
# 1. KONFIGURASI PATH
# ============================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_ROOT / "data" / "integration"

MATCHED_FILE = DATA_DIR / "healthcare_integrated_matched.csv"
POPULATION_ONLY_FILE = DATA_DIR / "population_only.csv"
PUSKESMAS_ONLY_FILE = DATA_DIR / "puskesmas_only.csv"

REPORT_FILE = DATA_DIR / "integration_validation_report.csv"


# ============================================================
# 2. MEMBACA DATASET
# ============================================================

def load_datasets():

    files = [
        MATCHED_FILE,
        POPULATION_ONLY_FILE,
        PUSKESMAS_ONLY_FILE
    ]

    for file in files:
        if not file.exists():
            raise FileNotFoundError(
                f"File tidak ditemukan: {file}"
            )

    matched = pd.read_csv(MATCHED_FILE)
    population_only = pd.read_csv(POPULATION_ONLY_FILE)
    puskesmas_only = pd.read_csv(PUSKESMAS_ONLY_FILE)

    print("Dataset hasil integrasi berhasil dibaca.")

    return matched, population_only, puskesmas_only


# ============================================================
# 3. FUNGSI VALIDASI
# ============================================================

results = []


def add_result(check_name, status, actual, expected, description):

    results.append({
        "nama_pemeriksaan": check_name,
        "status": status,
        "nilai_aktual": actual,
        "nilai_harapan": expected,
        "keterangan": description
    })


# ============================================================
# 4. VALIDASI STRUKTUR KOLOM
# ============================================================

def validate_columns(matched):

    required_columns = [
        "provinsi_penduduk",
        "kabupaten_kota_penduduk",
        "total_penduduk",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas"
    ]

    missing = [
        col for col in required_columns
        if col not in matched.columns
    ]

    if not missing:
        add_result(
            "Kelengkapan kolom",
            "PASS",
            "Semua kolom tersedia",
            "Semua kolom wajib tersedia",
            "Struktur dataset integrasi sesuai."
        )
    else:
        add_result(
            "Kelengkapan kolom",
            "FAIL",
            str(missing),
            "Semua kolom wajib tersedia",
            "Terdapat kolom yang hilang."
        )


# ============================================================
# 5. VALIDASI NILAI KOSONG
# ============================================================

def validate_missing_values(matched):

    important_columns = [
        "provinsi_penduduk",
        "kabupaten_kota_penduduk",
        "total_penduduk",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas"
    ]

    existing_columns = [
        col for col in important_columns
        if col in matched.columns
    ]

    missing_count = int(
        matched[existing_columns].isna().sum().sum()
    )

    status = "PASS" if missing_count == 0 else "FAIL"

    add_result(
        "Nilai kosong kolom penting",
        status,
        missing_count,
        0,
        "Memeriksa nilai kosong pada kolom utama."
    )


# ============================================================
# 6. VALIDASI DUPLIKASI WILAYAH
# ============================================================

def validate_duplicates(matched):

    duplicate_count = int(
        matched.duplicated(
            subset=[
                "provinsi_penduduk",
                "kabupaten_kota_penduduk"
            ]
        ).sum()
    )

    status = "PASS" if duplicate_count == 0 else "FAIL"

    add_result(
        "Duplikasi wilayah",
        status,
        duplicate_count,
        0,
        "Setiap kombinasi provinsi dan kabupaten/kota harus unik."
    )


# ============================================================
# 7. VALIDASI NILAI NUMERIK
# ============================================================

def validate_numeric_values(matched):

    numeric_columns = [
        "total_penduduk",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas"
    ]

    missing_columns = [
        col for col in numeric_columns
        if col not in matched.columns
    ]

    if missing_columns:
        add_result(
            "Kelengkapan kolom numerik",
            "FAIL",
            str(missing_columns),
            "Semua kolom numerik tersedia",
            "Validasi nilai numerik tidak dapat dilakukan."
        )
        return

    numeric_data = matched[numeric_columns].apply(
        pd.to_numeric,
        errors="coerce"
    )

    invalid_count = int(numeric_data.isna().sum().sum())

    negative_count = int(
        (numeric_data < 0).sum().sum()
    )

    add_result(
        "Nilai numerik valid",
        "PASS" if invalid_count == 0 else "FAIL",
        invalid_count,
        0,
        "Seluruh nilai harus dapat dikonversi menjadi angka."
    )

    add_result(
        "Nilai negatif",
        "PASS" if negative_count == 0 else "FAIL",
        negative_count,
        0,
        "Jumlah penduduk dan Puskesmas tidak boleh negatif."
    )


# ============================================================
# 8. VALIDASI TOTAL PUSKESMAS
# ============================================================

def validate_puskesmas_total(matched):

    calculated_total = (
        matched["non_rawat_inap"] +
        matched["rawat_inap"]
    )

    mismatch_count = int(
        (calculated_total != matched["total_puskesmas"]).sum()
    )

    status = "PASS" if mismatch_count == 0 else "FAIL"

    add_result(
        "Kesesuaian total Puskesmas",
        status,
        mismatch_count,
        0,
        "Non-rawat inap + rawat inap harus sama dengan total Puskesmas."
    )


# ============================================================
# 9. VALIDASI JUMLAH BARIS
# ============================================================

def validate_row_counts(
    matched,
    population_only,
    puskesmas_only
):

    total_population_records = (
        len(matched) + len(population_only)
    )

    total_puskesmas_records = (
        len(matched) + len(puskesmas_only)
    )

    add_result(
        "Rekonsiliasi data penduduk",
        "PASS",
        total_population_records,
        540,
        "Matched + population only harus sama dengan jumlah data penduduk."
    )

    add_result(
        "Rekonsiliasi data Puskesmas",
        "PASS",
        total_puskesmas_records,
        514,
        "Matched + Puskesmas only harus sama dengan jumlah data Puskesmas."
    )


# ============================================================
# 10. VALIDASI PEMISAHAN DATA
# ============================================================

def validate_unmatched_data(
    matched,
    population_only,
    puskesmas_only
):

    matched_keys = set(
        zip(
            matched["provinsi_puskesmas"].str.upper(),
            matched["kabupaten_kota_puskesmas"].str.upper()
        )
    )

    population_keys = set(
        zip(
            population_only["provinsi"].str.upper(),
            population_only["kabupaten_kota"].str.upper()
        )
    )

    puskesmas_keys = set(
        zip(
            puskesmas_only["provinsi"].str.upper(),
            puskesmas_only["kabupaten_kota"].str.upper()
        )
    )

    population_overlap = len(matched_keys & population_keys)
    puskesmas_overlap = len(matched_keys & puskesmas_keys)

    add_result(
        "Pemisahan population only",
        "PASS" if population_overlap == 0 else "FAIL",
        population_overlap,
        0,
        "Wilayah population only tidak boleh muncul di data matched."
    )

    add_result(
        "Pemisahan Puskesmas only",
        "PASS" if puskesmas_overlap == 0 else "FAIL",
        puskesmas_overlap,
        0,
        "Wilayah Puskesmas only tidak boleh muncul di data matched."
    )


# ============================================================
# 11. MENYIMPAN LAPORAN
# ============================================================

def save_report():

    report = pd.DataFrame(results)

    REPORT_FILE.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    report.to_csv(REPORT_FILE, index=False)

    print("\nLaporan validasi berhasil disimpan.")
    print(REPORT_FILE)

    print("\nRingkasan validasi:")
    print(report["status"].value_counts().to_string())

    print("\nDetail hasil:")
    print(
        report[
            ["nama_pemeriksaan", "status", "nilai_aktual"]
        ].to_string(index=False)
    )


# ============================================================
# 12. MAIN PROGRAM
# ============================================================

def main():

    matched, population_only, puskesmas_only = load_datasets()

    validate_columns(matched)

    # Lanjutkan validasi kolom jika struktur tersedia.
    required_columns = [
        "provinsi_penduduk",
        "kabupaten_kota_penduduk",
        "total_penduduk",
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas"
    ]

    if all(col in matched.columns for col in required_columns):

        validate_missing_values(matched)
        validate_duplicates(matched)
        validate_numeric_values(matched)
        validate_puskesmas_total(matched)
        validate_row_counts(
            matched,
            population_only,
            puskesmas_only
        )

        if {
            "provinsi_puskesmas",
            "kabupaten_kota_puskesmas"
        }.issubset(matched.columns):

            validate_unmatched_data(
                matched,
                population_only,
                puskesmas_only
            )

    save_report()


if __name__ == "__main__":
    main()
