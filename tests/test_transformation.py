
import pandas as pd
import pytest

from src.transformation import transform_analytics as transformation


def create_sample_data():
    data = {
        "provinsi_penduduk": ["Jawa Barat"],
        "kabupaten_kota_penduduk": ["Bogor"],
        "total_penduduk": [100000],
        "kode_kabupaten_kota": [3201],
        "non_rawat_inap": [10],
        "rawat_inap": [5],
        "total_puskesmas": [15],
    }

    # Buat data simulasi untuk seluruh kelompok umur.
    for column in transformation.AGE_COLUMNS:
        data[column] = [1000]

    return pd.DataFrame(data)


def test_clean_data_accepts_valid_data():
    df = create_sample_data()

    result = transformation.clean_data(df)

    assert len(result) == 1
    assert result.iloc[0]["provinsi"] == "JAWA BARAT"
    assert result.iloc[0]["total_puskesmas"] == 15


def test_clean_data_rejects_negative_values():
    df = create_sample_data()
    df.loc[0, "total_penduduk"] = -100

    with pytest.raises(ValueError, match="nilai numerik negatif"):
        transformation.clean_data(df)


def test_clean_data_rejects_inconsistent_puskesmas_total():
    df = create_sample_data()
    df.loc[0, "total_puskesmas"] = 20

    with pytest.raises(ValueError, match="Jumlah Puskesmas tidak sesuai"):
        transformation.clean_data(df)


def test_clean_data_rejects_duplicate_regions():
    df = pd.concat(
        [create_sample_data(), create_sample_data()],
        ignore_index=True,
    )

    with pytest.raises(ValueError, match="duplikasi wilayah"):
        transformation.clean_data(df)


def test_create_analytics_calculates_indicators():
    df = create_sample_data()

    cleaned = transformation.clean_data(df)
    result = transformation.create_analytics(cleaned)

    row = result.iloc[0]

    assert row["tahun"] == 2026
    assert row["total_penduduk"] == 100000
    assert row["total_puskesmas"] == 15

    # 100.000 penduduk / 15 Puskesmas
    assert row["penduduk_per_puskesmas"] == 6666.67

    # 15 / 100.000 x 100.000
    assert row["puskesmas_per_100k"] == 15.0

    # 5 / 15 x 100
    assert row["persentase_rawat_inap"] == 33.33

    # 1.000 / 100.000 x 100
    assert row["persen_umur_0_4"] == 1.0
