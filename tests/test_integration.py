
import pandas as pd
import pytest

from src.integration import integrate_datasets as integration


def test_normalize_region_name():
    assert integration.normalize_region_name("  kab. bogor  ") == "KABUPATEN BOGOR"
    assert integration.normalize_region_name("Kota Adm. Jakarta Pusat") == "KOTA ADMINISTRASI JAKARTA PUSAT"
    assert integration.normalize_region_name(None) == ""


def test_add_matching_keys():
    df = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor"],
    })

    result = integration.add_matching_keys(df)

    assert result.loc[0, "key_provinsi"] == "JAWA BARAT"
    assert result.loc[0, "key_kabupaten_kota"] == "KABUPATEN BOGOR"

    # Memastikan DataFrame awal tidak berubah.
    assert "key_provinsi" not in df.columns


def test_validate_datasets_accepts_valid_data():
    population = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor"],
        "total_penduduk": [100000],
    })

    puskesmas = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kabupaten Bogor"],
        "non_rawat_inap": [10],
        "rawat_inap": [5],
        "total_puskesmas": [15],
    })

    # Tidak error berarti struktur dasar valid.
    integration.validate_datasets(population, puskesmas)


def test_validate_datasets_rejects_missing_column():
    population = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor"],
    })

    puskesmas = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor"],
        "non_rawat_inap": [10],
        "rawat_inap": [5],
        "total_puskesmas": [15],
    })

    with pytest.raises(ValueError, match="Kolom data penduduk tidak lengkap"):
        integration.validate_datasets(population, puskesmas)


def test_integrate_datasets_matches_regions(monkeypatch, tmp_path):
    monkeypatch.setattr(
        integration,
        "REVIEW_FILE",
        tmp_path / "integration_review.csv",
    )

    population = pd.DataFrame({
        "provinsi": ["Jawa Barat", "Jawa Timur"],
        "kabupaten_kota": ["Kab. Bogor", "Kota Surabaya"],
        "total_penduduk": [100000, 200000],
    })

    puskesmas = pd.DataFrame({
        "provinsi": ["JAWA BARAT", "JAWA TENGAH"],
        "kabupaten_kota": ["Kabupaten Bogor", "Kota Semarang"],
        "non_rawat_inap": [10, 8],
        "rawat_inap": [5, 2],
        "total_puskesmas": [15, 10],
    })

    matched, population_only, puskesmas_only, review = (
        integration.integrate_datasets(population, puskesmas)
    )

    assert len(matched) == 1
    assert matched.iloc[0]["total_penduduk"] == 100000

    assert len(population_only) == 1
    assert population_only.iloc[0]["kabupaten_kota"] == "Kota Surabaya"

    assert len(puskesmas_only) == 1
    assert puskesmas_only.iloc[0]["kabupaten_kota"] == "Kota Semarang"

    assert review == []


def test_integrate_datasets_rejects_duplicate_keys(monkeypatch, tmp_path):
    review_file = tmp_path / "integration_review.csv"

    monkeypatch.setattr(
        integration,
        "REVIEW_FILE",
        review_file,
    )

    population = pd.DataFrame({
        "provinsi": ["Jawa Barat", "Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor", "Kabupaten Bogor"],
        "total_penduduk": [100000, 100000],
    })

    puskesmas = pd.DataFrame({
        "provinsi": ["Jawa Barat"],
        "kabupaten_kota": ["Kab. Bogor"],
        "non_rawat_inap": [10],
        "rawat_inap": [5],
        "total_puskesmas": [15],
    })

    with pytest.raises(ValueError, match="Ditemukan duplikasi kunci wilayah"):
        integration.integrate_datasets(population, puskesmas)

    assert review_file.exists()
