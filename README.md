# Healthcare Access & Demand Analytics Indonesia

**End-to-end data pipeline untuk menganalisis ketersediaan Puskesmas dibandingkan dengan jumlah penduduk pada tingkat kabupaten/kota, menggunakan data tahun 2026.**

## Ringkasan

Proyek ini mengintegrasikan dua sumber data statis: rekap jumlah Puskesmas dari PDF dan data jumlah penduduk menurut kabupaten/kota serta kelompok umur dari CSV. Pipeline mencakup ekstraksi, cleaning, validasi kualitas data, integrasi, transformasi, pembangunan data warehouse, dan analisis.

Pipeline diorkestrasi dengan Apache Airflow, dijalankan melalui Docker Compose, dan menyimpan data analitik dalam DuckDB dengan pendekatan Star Schema.

## Arsitektur

![Arsitektur Healthcare Access & Demand Analytics](docs/foto/architecture.png)

Lihat dokumentasi rinci:
- [Arsitektur sistem](docs/architecture.md)
- [Dokumentasi sumber data](docs/data_sources.md)

## Tujuan

1. Mengintegrasikan data fasilitas Puskesmas dan kependudukan.
2. Menerapkan data cleaning, validasi, dan peninjauan data yang tidak berhasil dipadankan.
3. Membangun analytical warehouse menggunakan DuckDB dan Star Schema.
4. Mengorkestrasi proses dengan Apache Airflow.
5. Menghasilkan ringkasan, perbandingan antarprovinsi, segmentasi wilayah, dan visualisasi.
6. Menerapkan automated testing dan continuous integration.

## Teknologi

| Area | Teknologi |
|---|---|
| Bahasa | Python 3.11 |
| Data processing | Pandas, NumPy |
| Analytical warehouse | DuckDB |
| File data | CSV, Parquet |
| Orchestration | Apache Airflow 3.4.0 |
| Metadata Airflow | PostgreSQL |
| Containerization | Docker, Docker Compose |
| Analisis | SciPy |
| Visualisasi | Matplotlib, Seaborn |
| Testing | Pytest |
| Linting | Ruff |
| CI | GitHub Actions |
| Notifikasi | Telegram Bot |

## Alur pipeline

DAG utama: `pipeline_healthcare`

1. `extract_puskesmas_kabkota` — ekstraksi rekap Puskesmas dari PDF.
2. `clean_population` — pembersihan data penduduk dari CSV.
3. `validate_puskesmas` — validasi data Puskesmas.
4. `validate_population` — validasi data penduduk.
5. `integrate_datasets` — integrasi berdasarkan provinsi dan kabupaten/kota.
6. `validate_integration` — validasi hasil integrasi.
7. `transform_analytics` — pembentukan indikator dan output CSV/Parquet.
8. `build_duckdb_warehouse` — pembangunan Star Schema di DuckDB.
9. `generate_analytical_insights` — analisis dan pembuatan visualisasi.

Sumber data bersifat statis, sehingga pipeline menggunakan **full refresh**. Pipeline ini tidak mengklaim incremental loading atau API ingestion.

## Hasil integrasi

| Keterangan | Jumlah |
|---|---:|
| Wilayah pada data Puskesmas | 514 |
| Wilayah pada data penduduk hasil cleaning | 540 |
| Wilayah berhasil dipadankan | 472 |
| Hanya pada data penduduk | 68 |
| Hanya pada data Puskesmas | 42 |

Dataset analitik memiliki grain satu baris per kabupaten/kota yang berhasil dipadankan pada tahun 2026. Karena itu, 472 wilayah tersebut tidak boleh dianggap mewakili seluruh wilayah Indonesia.

## Indikator dan batas interpretasi

Indikator mencakup jumlah penduduk per Puskesmas, jumlah Puskesmas per 100.000 penduduk, dan proporsi Puskesmas rawat inap. Segmentasi wilayah menggunakan pembagian kuantil pada dataset analitik, bukan standar resmi pelayanan kesehatan.

Rasio fasilitas terhadap penduduk merupakan indikator kuantitatif ketersediaan. Rasio tersebut tidak secara langsung mengukur jarak, waktu tempuh, kapasitas, mutu layanan, persebaran fasilitas di dalam wilayah, atau kecukupan tenaga kesehatan.

## Menjalankan proyek

### Prasyarat
- Git
- Docker Desktop dengan Docker Compose
- File sumber data yang sesuai

### Clone repository
```bash
git clone https://github.com/FutureProgrammer-inworld/healthcare-access-demand-analytics.git
cd healthcare-access-demand-analytics
```

### Siapkan data
Letakkan file sumber pada `data/raw/` sesuai nama dan struktur yang dibaca oleh script proyek. File data mentah dan hasil olahan tidak disertakan di repository.

### Konfigurasi notifikasi
Jika notifikasi Telegram akan digunakan, buat `.env` di direktori utama dan isi variabel sesuai yang dibaca oleh `src/monitoring/telegram_notifier.py`. Jangan commit `.env` atau token rahasia.

### Jalankan layanan
```bash
docker compose up -d --build
```

Buka Airflow pada `http://localhost:8082`, lalu jalankan DAG `pipeline_healthcare`.

### Jalankan pengujian lokal
Aktifkan virtual environment dan install dependensi dari `requirements.txt`, lalu:
```bash
python -m pytest -v
```

## CI dan deployment

GitHub Actions menjalankan lint dan unit tests pada push atau pull request ke branch `main` atau `master`. CI otomatis ini tidak sama dengan deployment otomatis ke laptop lokal. Untuk memperbarui deployment Docker Compose pada host:
```bash
git pull origin main
docker compose up -d --build
```

## Struktur direktori utama

```text
.
├── .github/workflows/
├── dags/
├── data/
│   ├── raw/
│   ├── processed/
│   ├── integration/
│   ├── transformed/
│   ├── warehouse/
│   └── analytics/
├── docs/
│   ├── architecture.md
│   ├── data_sources.md
│   └── images/architecture.png
├── reports/analytics/
├── src/
├── tests/
├── Dockerfile
├── docker-compose.yml
└── requirements.txt
```

## Catatan reproduksibilitas

Nama file, struktur kolom, dan format sumber harus sesuai dengan yang dibaca oleh script ingestion dan cleaning. Sumber data dan output olahan tidak disimpan di repository; pengguna perlu menyediakan file sumber secara lokal sebelum menjalankan pipeline.
