from pathlib import Path

import duckdb
import pandas as pd


# =====================================================
# 1. PATH DAN KONFIGURASI
# =====================================================

PROJECT_ROOT = Path(__file__).resolve().parents[2]

INPUT_FILE = (
    PROJECT_ROOT
    / "data"
    / "transformed"
    / "healthcare_analytics.parquet"
)

WAREHOUSE_DIR = PROJECT_ROOT / "data" / "warehouse"

DB_FILE = WAREHOUSE_DIR / "healthcare_warehouse.duckdb"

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

FACT_COLUMNS = [
    "wilayah_id",
    "tahun_id",
    "total_penduduk",
    *AGE_COLUMNS,
    "non_rawat_inap",
    "rawat_inap",
    "total_puskesmas",
    "penduduk_per_puskesmas",
    "puskesmas_per_100k",
    "persentase_rawat_inap",
    *[f"persen_{col}" for col in AGE_COLUMNS],
]


# =====================================================
# 2. LOAD DATA
# =====================================================

def load_data():
    if not INPUT_FILE.exists():
        raise FileNotFoundError(
            f"File tidak ditemukan: {INPUT_FILE}"
        )

    df = pd.read_parquet(INPUT_FILE)

    if df.empty:
        raise ValueError("Dataset transformasi kosong.")

    if df.duplicated(
        subset=["provinsi", "kabupaten_kota"]
    ).any():
        raise ValueError("Ditemukan duplikasi wilayah.")

    print(f"Data input: {len(df)} baris")

    return df


# =====================================================
# 3. MEMBANGUN DIMENSI
# =====================================================

def create_dimensions(conn, df):
    # Dimensi wilayah
    dim_wilayah = (
        df[["provinsi", "kabupaten_kota",
            "kode_kabupaten_kota"]]
        .drop_duplicates()
        .sort_values(
            ["provinsi", "kabupaten_kota"]
        )
        .reset_index(drop=True)
    )

    dim_wilayah.insert(
        0,
        "wilayah_id",
        range(1, len(dim_wilayah) + 1)
    )

    dim_wilayah["wilayah_id"] = (
        dim_wilayah["wilayah_id"].astype("int32")
    )

    dim_wilayah["kode_kabupaten_kota"] = (
        dim_wilayah["kode_kabupaten_kota"].astype("int64")
    )

    # Dimensi tahun
    years = sorted(df["tahun"].unique())

    dim_tahun = pd.DataFrame({
        "tahun_id": [int(year) for year in years],
        "tahun": [int(year) for year in years],
        "keterangan_periode": [
            f"Data tahun {int(year)}"
            for year in years
        ],
    })

    # Buat tabel dimensi
    conn.execute("""
        CREATE TABLE dim_wilayah (
            wilayah_id INTEGER PRIMARY KEY,
            provinsi VARCHAR NOT NULL,
            kabupaten_kota VARCHAR NOT NULL,
            kode_kabupaten_kota BIGINT,
            UNIQUE (provinsi, kabupaten_kota)
        )
    """)

    conn.execute("""
        CREATE TABLE dim_tahun (
            tahun_id INTEGER PRIMARY KEY,
            tahun INTEGER NOT NULL,
            keterangan_periode VARCHAR
        )
    """)

    conn.register("wilayah_df", dim_wilayah)
    conn.register("tahun_df", dim_tahun)

    conn.execute("""
        INSERT INTO dim_wilayah
        SELECT * FROM wilayah_df
    """)

    conn.execute("""
        INSERT INTO dim_tahun
        SELECT * FROM tahun_df
    """)

    conn.unregister("wilayah_df")
    conn.unregister("tahun_df")

    print("Dimensi wilayah dan tahun berhasil dibuat.")

    return dim_wilayah, dim_tahun


# =====================================================
# 4. MEMBANGUN FACT TABLE
# =====================================================

def create_fact(conn, df, dim_wilayah):
    # Hubungkan data analitik dengan ID wilayah
    fact = df.merge(
        dim_wilayah[
            ["wilayah_id", "provinsi", "kabupaten_kota"]
        ],
        on=["provinsi", "kabupaten_kota"],
        how="left",
        validate="one_to_one"
    )

    if fact["wilayah_id"].isnull().any():
        raise ValueError(
            "Ada wilayah yang tidak memiliki wilayah_id."
        )

    fact["wilayah_id"] = (
        fact["wilayah_id"].astype("int32")
    )

    fact["tahun_id"] = (
        fact["tahun"].astype("int32")
    )

    fact = fact[FACT_COLUMNS].copy()

    # Membuat tipe data konsisten
    integer_columns = [
        "wilayah_id",
        "tahun_id",
        "total_penduduk",
        *AGE_COLUMNS,
        "non_rawat_inap",
        "rawat_inap",
        "total_puskesmas",
    ]

    for col in integer_columns:
        fact[col] = fact[col].astype("int64")

    conn.execute("""
        CREATE TABLE fact_kesehatan_wilayah (
            wilayah_id INTEGER NOT NULL,
            tahun_id INTEGER NOT NULL,

            total_penduduk BIGINT NOT NULL,

            umur_0_4 BIGINT,
            umur_5_9 BIGINT,
            umur_10_14 BIGINT,
            umur_15_19 BIGINT,
            umur_20_24 BIGINT,
            umur_25_29 BIGINT,
            umur_30_34 BIGINT,
            umur_35_39 BIGINT,
            umur_40_44 BIGINT,
            umur_45_49 BIGINT,
            umur_50_54 BIGINT,
            umur_55_59 BIGINT,
            umur_60_64 BIGINT,
            umur_65_69 BIGINT,
            umur_70_74 BIGINT,
            umur_75_plus BIGINT,

            non_rawat_inap BIGINT NOT NULL,
            rawat_inap BIGINT NOT NULL,
            total_puskesmas BIGINT NOT NULL,

            penduduk_per_puskesmas DOUBLE,
            puskesmas_per_100k DOUBLE,
            persentase_rawat_inap DOUBLE,

            persen_umur_0_4 DOUBLE,
            persen_umur_5_9 DOUBLE,
            persen_umur_10_14 DOUBLE,
            persen_umur_15_19 DOUBLE,
            persen_umur_20_24 DOUBLE,
            persen_umur_25_29 DOUBLE,
            persen_umur_30_34 DOUBLE,
            persen_umur_35_39 DOUBLE,
            persen_umur_40_44 DOUBLE,
            persen_umur_45_49 DOUBLE,
            persen_umur_50_54 DOUBLE,
            persen_umur_55_59 DOUBLE,
            persen_umur_60_64 DOUBLE,
            persen_umur_65_69 DOUBLE,
            persen_umur_70_74 DOUBLE,
            persen_umur_75_plus DOUBLE,

            PRIMARY KEY (wilayah_id, tahun_id),

            FOREIGN KEY (wilayah_id)
                REFERENCES dim_wilayah(wilayah_id),

            FOREIGN KEY (tahun_id)
                REFERENCES dim_tahun(tahun_id)
        )
    """)

    conn.register("fact_df", fact)

    columns_sql = ", ".join(FACT_COLUMNS)

    conn.execute(f"""
        INSERT INTO fact_kesehatan_wilayah
        ({columns_sql})
        SELECT {columns_sql}
        FROM fact_df
    """)

    conn.unregister("fact_df")

    print("Fact table berhasil dibuat.")


# =====================================================
# 5. VALIDASI DATA WAREHOUSE
# =====================================================

def validate_warehouse(conn, expected_rows):
    checks = []

    def add_check(name, actual, expected):
        checks.append({
            "pemeriksaan": name,
            "hasil": actual,
            "status": (
                "PASS" if actual == expected else "FAIL"
            )
        })

    dim_count = conn.execute("""
        SELECT COUNT(*) FROM dim_wilayah
    """).fetchone()[0]

    fact_count = conn.execute("""
        SELECT COUNT(*) FROM fact_kesehatan_wilayah
    """).fetchone()[0]

    year_count = conn.execute("""
        SELECT COUNT(*) FROM dim_tahun
    """).fetchone()[0]

    orphan_count = conn.execute("""
        SELECT COUNT(*)
        FROM fact_kesehatan_wilayah f
        LEFT JOIN dim_wilayah w
            ON f.wilayah_id = w.wilayah_id
        LEFT JOIN dim_tahun t
            ON f.tahun_id = t.tahun_id
        WHERE w.wilayah_id IS NULL
           OR t.tahun_id IS NULL
    """).fetchone()[0]

    duplicate_count = conn.execute("""
        SELECT COUNT(*)
        FROM (
            SELECT wilayah_id, tahun_id
            FROM fact_kesehatan_wilayah
            GROUP BY wilayah_id, tahun_id
            HAVING COUNT(*) > 1
        )
    """).fetchone()[0]

    add_check(
        "Jumlah dimensi wilayah",
        dim_count,
        expected_rows
    )

    add_check(
        "Jumlah fact table",
        fact_count,
        expected_rows
    )

    add_check(
        "Jumlah dimensi tahun",
        year_count,
        conn.execute("""
            SELECT COUNT(DISTINCT tahun)
            FROM read_parquet(?)
        """, [str(INPUT_FILE)]).fetchone()[0]
    )

    add_check(
        "Relasi dimensi tidak valid",
        orphan_count,
        0
    )

    add_check(
        "Duplikasi grain fact",
        duplicate_count,
        0
    )

    report = pd.DataFrame(checks)

    print("\nHASIL VALIDASI DATA WAREHOUSE")
    print(report.to_string(index=False))

    if (report["status"] == "FAIL").any():
        raise ValueError(
            "Validasi Data Warehouse gagal."
        )

    return report


# =====================================================
# 6. MAIN
# =====================================================

def main():
    print("=== BUILD HEALTHCARE DATA WAREHOUSE ===")

    WAREHOUSE_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    df = load_data()

    conn = duckdb.connect(str(DB_FILE))

    try:
        conn.execute("BEGIN TRANSACTION")

        # Hapus tabel lama dengan urutan aman.
        # Ini membuat proses rebuild idempotent.
        conn.execute("""
            DROP TABLE IF EXISTS fact_kesehatan_wilayah
        """)

        conn.execute("""
            DROP TABLE IF EXISTS dim_wilayah
        """)

        conn.execute("""
            DROP TABLE IF EXISTS dim_tahun
        """)

        dim_wilayah, dim_tahun = create_dimensions(
            conn, df
        )

        create_fact(conn, df, dim_wilayah)

        report = validate_warehouse(
            conn, len(df)
        )

        conn.execute("COMMIT")

        report.to_csv(
            WAREHOUSE_DIR / "warehouse_validation_report.csv",
            index=False
        )

        print("\nTABEL DALAM DATA WAREHOUSE:")

        tables = conn.execute("""
            SHOW TABLES
        """).fetchdf()

        print(tables.to_string(index=False))

        print("\nDATABASE:")
        print(DB_FILE)

        print("\nDATA WAREHOUSE BERHASIL DIBANGUN.")

    except Exception:
        conn.execute("ROLLBACK")
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    main()
