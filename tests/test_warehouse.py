
import pandas as pd
import duckdb
import pytest

from src.warehouse import build_warehouse as warehouse


def create_sample_data():
    """Membuat dua data wilayah simulasi untuk pengujian."""

    data = {
        "provinsi": ["JAWA BARAT", "JAWA TIMUR"],
        "kabupaten_kota": ["BOGOR", "SURABAYA"],
        "kode_kabupaten_kota": [3201, 3578],
        "tahun": [2026, 2026],
        "total_penduduk": [100000, 200000],
        "non_rawat_inap": [10, 8],
        "rawat_inap": [5, 2],
        "total_puskesmas": [15, 10],
        "penduduk_per_puskesmas": [6666.67, 20000.00],
        "puskesmas_per_100k": [15.0, 5.0],
        "persentase_rawat_inap": [33.33, 20.0],
    }

    for column in warehouse.AGE_COLUMNS:
        data[column] = [1000, 2000]
        data[f"persen_{column}"] = [1.0, 1.0]

    return pd.DataFrame(data)


@pytest.fixture
def warehouse_connection():
    """Membuat database DuckDB sementara."""

    conn = duckdb.connect(":memory:")

    yield conn

    conn.close()


def test_create_dimensions(warehouse_connection):
    df = create_sample_data()

    dim_wilayah, dim_tahun = warehouse.create_dimensions(
        warehouse_connection,
        df
    )

    assert len(dim_wilayah) == 2
    assert len(dim_tahun) == 1

    assert dim_wilayah["wilayah_id"].is_unique
    assert dim_tahun.iloc[0]["tahun"] == 2026

    wilayah_count = warehouse_connection.execute(
        "SELECT COUNT(*) FROM dim_wilayah"
    ).fetchone()[0]

    assert wilayah_count == 2


def test_create_fact(warehouse_connection):
    df = create_sample_data()

    dim_wilayah, _ = warehouse.create_dimensions(
        warehouse_connection,
        df
    )

    warehouse.create_fact(
        warehouse_connection,
        df,
        dim_wilayah
    )

    fact_count = warehouse_connection.execute(
        "SELECT COUNT(*) FROM fact_kesehatan_wilayah"
    ).fetchone()[0]

    assert fact_count == 2

    result = warehouse_connection.execute("""
        SELECT total_penduduk, total_puskesmas
        FROM fact_kesehatan_wilayah
        ORDER BY total_penduduk
    """).fetchall()

    assert result == [(100000, 15), (200000, 10)]


def test_create_fact_rejects_missing_region_id(
    warehouse_connection
):
    df = create_sample_data()

    # Dimensi hanya berisi wilayah Bogor.
    dim_wilayah = pd.DataFrame({
        "wilayah_id": [1],
        "provinsi": ["JAWA BARAT"],
        "kabupaten_kota": ["BOGOR"],
        "kode_kabupaten_kota": [3201],
    })

    with pytest.raises(
        ValueError,
        match="tidak memiliki wilayah_id"
    ):
        warehouse.create_fact(
            warehouse_connection,
            df,
            dim_wilayah
        )


def test_validate_warehouse_passes(
    warehouse_connection,
    monkeypatch,
    tmp_path
):
    df = create_sample_data()

    # Siapkan file Parquet sementara karena fungsi validasi
    # membaca jumlah tahun dari INPUT_FILE.
    parquet_file = tmp_path / "sample.parquet"
    df.to_parquet(parquet_file, index=False)

    monkeypatch.setattr(
        warehouse,
        "INPUT_FILE",
        parquet_file
    )

    dim_wilayah, _ = warehouse.create_dimensions(
        warehouse_connection,
        df
    )

    warehouse.create_fact(
        warehouse_connection,
        df,
        dim_wilayah
    )

    report = warehouse.validate_warehouse(
        warehouse_connection,
        expected_rows=2
    )

    assert len(report) == 5
    assert (report["status"] == "PASS").all()


def test_load_data_rejects_empty_dataset(
    monkeypatch,
    tmp_path
):
    parquet_file = tmp_path / "empty.parquet"

    pd.DataFrame().to_parquet(
        parquet_file,
        index=False
    )

    monkeypatch.setattr(
        warehouse,
        "INPUT_FILE",
        parquet_file
    )

    with pytest.raises(
        ValueError,
        match="Dataset transformasi kosong"
    ):
        warehouse.load_data()
