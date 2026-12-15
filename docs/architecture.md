# Arsitektur Sistem

## 1. Gambaran umum

Sistem membangun pipeline data untuk mengintegrasikan rekap Puskesmas dan data kependudukan tahun 2026 pada tingkat kabupaten/kota. Pipeline diorkestrasi oleh Apache Airflow dan dijalankan dalam lingkungan Docker Compose. DuckDB digunakan sebagai analytical warehouse.

![Diagram arsitektur pipeline](foto/architecture.png)

## 2. Alur data

1. **Data sources** — PDF rekap Puskesmas 2026 dan CSV jumlah penduduk menurut kabupaten/kota dan kelompok umur.
2. **Ingestion** — ekstraksi tabel PDF dan cleaning awal CSV penduduk. Hasil awal disimpan sebagai CSV.
3. **Data quality** — pemeriksaan struktur, tipe data, kelengkapan, aturan nilai, dan konsistensi.
4. **Integration** — pencocokan data berdasarkan kombinasi provinsi dan kabupaten/kota yang dinormalisasi. Data matched dan unmatched disimpan terpisah.
5. **Transformation** — pembentukan indikator analitik. Hasil disimpan dalam CSV dan Parquet.
6. **Analytical storage** — Parquet hasil transformasi dimuat ke DuckDB.
7. **Analytics** — menghasilkan segmentasi wilayah, ringkasan provinsi, ringkasan analitik, dan visualisasi.

## 3. Orkestrasi Airflow

DAG utama berada di `dags/pipeline_healthcare.py` dengan ID `pipeline_healthcare`. DAG memiliki sembilan task:

| No. | Task ID | Tanggung jawab |
|---:|---|---|
| 1 | `extract_puskesmas_kabkota` | Ekstraksi PDF Puskesmas |
| 2 | `clean_population` | Cleaning CSV penduduk |
| 3 | `validate_puskesmas` | Validasi data Puskesmas |
| 4 | `validate_population` | Validasi data penduduk |
| 5 | `integrate_datasets` | Integrasi kedua dataset |
| 6 | `validate_integration` | Validasi hasil integrasi |
| 7 | `transform_analytics` | Transformasi indikator |
| 8 | `build_duckdb_warehouse` | Pembangunan DuckDB warehouse |
| 9 | `generate_analytical_insights` | Analisis dan visualisasi |

Dependensi:
- Ekstraksi Puskesmas dilanjutkan validasi Puskesmas.
- Cleaning penduduk dilanjutkan validasi penduduk.
- Kedua hasil validasi menjadi prasyarat integrasi.
- Integrasi dilanjutkan validasi integrasi, transformasi, pembangunan warehouse, dan analisis.

```mermaid
flowchart TD
    A[extract_puskesmas_kabkota] --> C[validate_puskesmas]
    B[clean_population] --> D[validate_population]
    C --> E[integrate_datasets]
    D --> E
    E --> F[validate_integration]
    F --> G[transform_analytics]
    G --> H[build_duckdb_warehouse]
    H --> I[generate_analytical_insights]
```

Konfigurasi utama DAG:
- Schedule: `@monthly`
- `catchup=False`
- `max_active_runs=1`
- Timezone: `Asia/Jakarta`
- Retry: 2 kali dengan jeda 5 menit
- Eksekusi dapat dipicu manual melalui Airflow UI.

## 4. Data warehouse

Database: `data/warehouse/healthcare_warehouse.duckdb`

Star Schema terdiri dari:
- `dim_wilayah`: atribut identitas wilayah.
- `dim_tahun`: atribut tahun pengamatan.
- `fact_kesehatan_wilayah`: metrik kependudukan dan Puskesmas.

Grain fact table adalah satu baris untuk setiap kabupaten/kota pada satu tahun pengamatan. Fact table terhubung ke dimensi wilayah dan tahun melalui foreign key.

```mermaid
erDiagram
    DIM_WILAYAH ||--o{ FACT_KESEHATAN_WILAYAH : wilayah_id
    DIM_TAHUN ||--o{ FACT_KESEHATAN_WILAYAH : tahun_id
    DIM_WILAYAH {
        int wilayah_id PK
        string kode_wilayah
        string kabupaten_kota
        string provinsi
    }
    DIM_TAHUN {
        int tahun_id PK
        int tahun
    }
    FACT_KESEHATAN_WILAYAH {
        int wilayah_id FK
        int tahun_id FK
        int jumlah_penduduk
        int total_puskesmas
        float penduduk_per_puskesmas
        float puskesmas_per_100k
    }
```

## 5. Infrastruktur

- **Docker Compose** menjalankan layanan proyek dalam container.
- **Apache Airflow** mengatur DAG, penjadwalan, dependensi, retry, dan eksekusi task.
- **PostgreSQL** menyimpan metadata Airflow, bukan analytical warehouse proyek.
- **DuckDB** menyimpan data analitik dalam Star Schema.
- **Telegram Bot** mengirim notifikasi retry, failure, dan recovery sesuai callback yang dikonfigurasi.

Direktori lokal dipasang ke container, termasuk `dags`, `logs`, `src`, `data`, `sql`, dan `reports`.

## 6. Data quality dan failure handling

Validasi dilakukan pada data Puskesmas, data penduduk, hasil integrasi, dan hasil transformasi/warehouse. Data yang tidak berhasil dipadankan dicatat sebagai output terpisah untuk ditinjau; nilai yang tidak tersedia tidak otomatis diubah menjadi nol.

Airflow dikonfigurasi untuk melakukan dua kali retry dengan jeda lima menit. Callback Telegram digunakan untuk notifikasi retry dan kegagalan, serta notifikasi recovery sesuai kondisi callback. DAG `demo_failure_recovery.py` digunakan untuk demonstrasi skenario kegagalan dan pemulihan secara terpisah dari DAG utama.

## 7. Testing dan CI

Pytest digunakan untuk menguji DAG, integrasi, transformasi, dan warehouse. GitHub Actions menjalankan:
1. Checkout repository.
2. Setup Python 3.11.
3. Install dependensi.
4. Ruff lint check.
5. Pytest.

CI berjalan pada push dan pull request ke branch `main` atau `master`.

## 8. Strategi loading dan deployment

Sumber data proyek berupa file statis, bukan API atau stream. Oleh karena itu pipeline menggunakan **full refresh**, bukan incremental loading atau watermark. Pembangunan warehouse dilakukan dengan pola drop/recreate dalam transaksi agar hasil dapat dibangun ulang dari dataset transformasi.

GitHub Actions menjalankan CI. Deployment pada Docker host dilakukan dengan menarik perubahan repository dan menjalankan Docker Compose:
```bash
git pull origin main
docker compose up -d --build
```
Ini merupakan prosedur deployment pada host, bukan klaim bahwa GitHub-hosted runner otomatis mendeploy ke laptop pengembang.

## 9. Batasan

- Analisis dibatasi pada 472 wilayah yang berhasil dipadankan.
- Rasio fasilitas terhadap penduduk tidak mengukur jarak, waktu tempuh, kapasitas, kualitas layanan, atau kecukupan tenaga kesehatan.
- Segmentasi kuantil adalah segmentasi relatif terhadap dataset analitik, bukan standar resmi.
- Pipeline menggunakan file statis dan full refresh.
