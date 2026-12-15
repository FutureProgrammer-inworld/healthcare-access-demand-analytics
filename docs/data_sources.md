# Dokumentasi Sumber Data

## 1. Ringkasan

Proyek menggunakan dua file sumber utama untuk tahun 2026:
1. Dokumen PDF berisi rekap jumlah Puskesmas.
2. File CSV berisi jumlah penduduk menurut kabupaten/kota dan kelompok umur.

Analisis dilakukan pada grain kabupaten/kota. Nama instansi penerbit, judul publikasi resmi, tanggal rilis, dan URL unduhan harus dicatat sesuai halaman sampul atau metadata file sumber asli; dokumentasi ini tidak menebak metadata yang belum diverifikasi.

## 2. Data Puskesmas

| Atribut | Keterangan |
|---|---|
| Nama deskriptif | Rekap jumlah Puskesmas menurut kabupaten/kota |
| Tahun data | 2026 |
| Format sumber | PDF |
| Bagian yang digunakan | Halaman 5–42 |
| Tingkat agregasi | Kabupaten/kota dan rekap provinsi |
| Metode | Ekstraksi tabel dari PDF |

Halaman 5–42 digunakan karena berisi rekap kabupaten/kota. Tabel fasilitas individual pada halaman selanjutnya tidak menjadi input analisis karena grain proyek adalah kabupaten/kota.

### Kolom hasil ekstraksi

| Kolom | Keterangan |
|---|---|
| `kode_kabupaten_kota` | Kode wilayah kabupaten/kota |
| `kabupaten_kota` | Nama kabupaten/kota |
| `provinsi` | Nama provinsi |
| `non_rawat_inap` | Jumlah Puskesmas non-rawat inap |
| `rawat_inap` | Jumlah Puskesmas rawat inap |
| `total_puskesmas` | Total Puskesmas |
| `halaman_pdf` | Referensi halaman PDF |

### Hasil ekstraksi yang tercatat

- 514 baris rekap kabupaten/kota.
- 38 baris rekap provinsi.
- 5.989 Puskesmas non-rawat inap pada rekap nasional.
- 4.365 Puskesmas rawat inap pada rekap nasional.
- 10.354 total Puskesmas pada rekap nasional.

Output:
- `data/processed/puskesmas_kabupaten_kota.csv`
- `data/processed/puskesmas_rekap_provinsi.csv`
- `data/processed/puskesmas_extraction_review.csv`

## 3. Data kependudukan

| Atribut | Keterangan |
|---|---|
| Nama file sumber | `_Jumlah Penduduk menurut Kabupaten_Kota dan Kelompok Umur, 2026.csv` |
| Tahun data | 2026 |
| Format | CSV |
| Tingkat agregasi | Kabupaten/kota, provinsi, nasional |
| Struktur | Total penduduk dan 16 kelompok umur |

File sumber memiliki 583 baris, dengan empat baris awal sebagai bagian header/informasi sebelum data utama. Setelah dibaca dan dibersihkan, data memiliki 18 kolom: identitas wilayah, jumlah penduduk total, dan 16 kelompok umur dari 0–4 tahun sampai 75 tahun ke atas.

### Hasil cleaning

| Output | Jumlah baris |
|---|---:|
| `penduduk_kabupaten_kota.csv` | 540 |
| `penduduk_rekap_provinsi.csv` | 38 |
| `penduduk_rekap_nasional.csv` | 1 |
| `population_cleaning_review.csv` | 0 isu tercatat |

Pada sumber terdapat perbedaan antara nilai rekap nasional (287.198.383) dan penjumlahan rekap 38 provinsi (291.413.807), dengan selisih 4.215.424. Perbedaan ini dipertahankan sebagai warning; pipeline tidak memaksakan angka agar sama.

## 4. Integrasi

Kedua dataset dipadankan menggunakan kombinasi `provinsi` dan `kabupaten_kota` setelah normalisasi format nama. Awalan seperti `KABUPATEN` dan `KOTA` tidak dihapus secara membabi buta karena dapat mengakibatkan wilayah berbeda dianggap sama.

| Keterangan | Jumlah |
|---|---:|
| Baris Puskesmas | 514 |
| Baris penduduk | 540 |
| Matched | 472 |
| Population-only | 68 |
| Puskesmas-only | 42 |

Output:
- `data/integration/healthcare_integrated_matched.csv`
- `data/integration/population_only.csv`
- `data/integration/puskesmas_only.csv`
- `data/integration/integration_review.csv`
- `data/integration/integration_validation_report.csv`

Wilayah yang tidak memiliki pasangan disimpan terpisah. Nilai yang tidak ditemukan tidak diisi nol karena tidak adanya pasangan bukan bukti bahwa jumlah penduduk atau fasilitas bernilai nol.

## 5. Dataset analitik hasil transformasi

Dataset akhir:
- `data/transformed/healthcare_analytics.csv`
- `data/transformed/healthcare_analytics.parquet`

Dataset berisi 472 wilayah hasil integrasi. Grain-nya satu baris per kabupaten/kota pada tahun 2026.

Indikator antara lain:
- `penduduk_per_puskesmas`
- `puskesmas_per_100k`
- proporsi Puskesmas rawat inap
- persentase penduduk per kelompok umur

## 6. Kualitas dan keterbatasan

1. Hanya 472 wilayah hasil pemadanan yang digunakan dalam analisis.
2. Perbedaan penamaan wilayah antarsumber menyebabkan sebagian baris tidak berhasil dipadankan.
3. Perbedaan rekap nasional dan penjumlahan provinsi pada sumber penduduk dicatat sebagai warning, bukan diperbaiki dengan angka asumsi.
4. Rasio fasilitas per penduduk tidak mengukur jarak, waktu tempuh, kapasitas, kualitas pelayanan, distribusi fasilitas di dalam wilayah, atau ketersediaan tenaga kesehatan.
5. Kategori segmentasi rendah/sedang/tinggi merupakan pembagian kuantil pada data analitik, bukan kategori atau standar resmi.
6. Semua hasil menggambarkan data tahun 2026.

## 7. Metadata bibliografi yang perlu dilengkapi

Lengkapi bagian ini setelah memeriksa file sumber asli:

| Metadata | PDF Puskesmas | CSV Penduduk |
|---|---|---|
| Instansi penerbit | Isi sesuai dokumen | Isi sesuai dokumen |
| Judul publikasi resmi | Isi sesuai sampul | Isi sesuai metadata |
| Tahun publikasi | Periksa dokumen | Periksa file |
| Tanggal akses/unduh | Isi tanggal aktual | Isi tanggal aktual |
| URL sumber | Isi URL resmi | Isi URL resmi |

Jangan mengisi nama penerbit atau URL berdasarkan perkiraan. Gunakan informasi pada file sumber atau halaman unduhan resmi.

## 8. Reproduksibilitas

File sumber dan hasil olahan tidak disertakan di repository. Untuk menjalankan pipeline, pengguna perlu menempatkan file asli di `data/raw/` dengan nama dan struktur yang sesuai dengan script ingestion dan cleaning proyek.
