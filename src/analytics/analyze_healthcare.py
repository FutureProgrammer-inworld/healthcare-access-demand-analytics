
"""
Analisis Healthcare Access & Demand Analytics Indonesia.

Sumber:
    data/warehouse/healthcare_warehouse.duckdb

Keluaran:
    data/analytics/
    reports/analytics/
    reports/analytics/figures/
"""

from pathlib import Path

import duckdb
import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


# ==================================================
# KONFIGURASI
# ==================================================

PROJECT_DIR = Path(__file__).resolve().parents[2]

DB_PATH = (
    PROJECT_DIR
    / "data"
    / "warehouse"
    / "healthcare_warehouse.duckdb"
)

OUTPUT_DATA = PROJECT_DIR / "data" / "analytics"
OUTPUT_REPORT = PROJECT_DIR / "reports" / "analytics"
OUTPUT_FIGURES = OUTPUT_REPORT / "figures"

YEAR = 2026

OUTPUT_DATA.mkdir(parents=True, exist_ok=True)
OUTPUT_FIGURES.mkdir(parents=True, exist_ok=True)


# ==================================================
# 1. MEMBACA DATA WAREHOUSE
# ==================================================

def load_analytics_data():
    """Mengambil data dari Star Schema DuckDB."""

    if not DB_PATH.exists():
        raise FileNotFoundError(
            f"Database tidak ditemukan: {DB_PATH}"
        )

    query = """
        SELECT
            w.wilayah_id,
            w.provinsi,
            w.kabupaten_kota,
            t.tahun,
            f.total_penduduk,
            f.non_rawat_inap,
            f.rawat_inap,
            f.total_puskesmas,
            f.penduduk_per_puskesmas,
            f.puskesmas_per_100k,
            f.persentase_rawat_inap
        FROM fact_kesehatan_wilayah f
        JOIN dim_wilayah w
            ON f.wilayah_id = w.wilayah_id
        JOIN dim_tahun t
            ON f.tahun_id = t.tahun_id
        WHERE t.tahun = ?
        ORDER BY w.provinsi, w.kabupaten_kota
    """

    with duckdb.connect(
        str(DB_PATH),
        read_only=True,
    ) as con:
        df = con.execute(query, [YEAR]).fetchdf()

    if df.empty:
        raise ValueError(
            f"Tidak ada data warehouse untuk tahun {YEAR}."
        )

    return df


# ==================================================
# 2. VALIDASI DATA ANALITIK
# ==================================================

def validate_analytics_data(df):
    """Memastikan data layak digunakan untuk analisis."""

    required_columns = [
        "wilayah_id",
        "provinsi",
        "kabupaten_kota",
        "tahun",
        "total_penduduk",
        "total_puskesmas",
        "puskesmas_per_100k",
        "penduduk_per_puskesmas",
    ]

    missing_columns = [
        col for col in required_columns
        if col not in df.columns
    ]

    if missing_columns:
        raise ValueError(
            f"Kolom wajib tidak ditemukan: {missing_columns}"
        )

    if df[required_columns].isnull().any().any():
        raise ValueError(
            "Ditemukan missing value pada kolom wajib analitik."
        )

    if df["wilayah_id"].duplicated().any():
        raise ValueError(
            "Ditemukan wilayah duplikat pada data analitik."
        )

    if (df["total_penduduk"] <= 0).any():
        raise ValueError(
            "Jumlah penduduk harus lebih dari nol."
        )

    if (df["total_puskesmas"] <= 0).any():
        raise ValueError(
            "Jumlah Puskesmas harus lebih dari nol."
        )

    numeric_columns = [
        "total_penduduk",
        "total_puskesmas",
        "puskesmas_per_100k",
        "penduduk_per_puskesmas",
    ]

    for col in numeric_columns:
        if not np.isfinite(df[col]).all():
            raise ValueError(
                f"Ditemukan nilai tidak valid pada {col}."
            )

    # Pemeriksaan ulang indikator rasio.
    expected_rate = (
        df["total_puskesmas"]
        / df["total_penduduk"]
        * 100000
    )

    # Toleransi memperhitungkan pembulatan 4 angka desimal
    # pada hasil transformasi sebelum masuk warehouse.
    if not np.allclose(
        df["puskesmas_per_100k"],
        expected_rate,
        rtol=1e-5,
        atol=5e-5,
    ):
        raise ValueError(
            "Indikator Puskesmas per 100.000 penduduk "
            "tidak konsisten."
        )

    print(
        f"VALIDASI ANALITIK BERHASIL: {len(df)} wilayah."
    )


# ==================================================
# 3. SEGMENTASI KETERSEDIAAN RELATIF
# ==================================================

def create_region_segments(df):
    """
    Membagi wilayah menjadi tiga segmen berdasarkan
    distribusi Puskesmas per 100.000 penduduk.

    Batas berasal dari kuantil 1/3 dan 2/3.
    Batas ini bukan standar resmi pelayanan kesehatan.
    """

    result = df.copy()

    lower_threshold = result[
        "puskesmas_per_100k"
    ].quantile(1 / 3)

    upper_threshold = result[
        "puskesmas_per_100k"
    ].quantile(2 / 3)

    if lower_threshold >= upper_threshold:
        raise ValueError(
            "Batas kuantil tidak dapat membentuk "
            "tiga segmen yang berbeda."
        )

    result["segmen_ketersediaan"] = np.select(
        [
            result["puskesmas_per_100k"] <= lower_threshold,
            result["puskesmas_per_100k"] <= upper_threshold,
        ],
        [
            "Ketersediaan Relatif Rendah",
            "Ketersediaan Relatif Sedang",
        ],
        default="Ketersediaan Relatif Tinggi",
    )

    result["batas_kuantil_33"] = lower_threshold
    result["batas_kuantil_67"] = upper_threshold

    return result, lower_threshold, upper_threshold


# ==================================================
# 4. RINGKASAN PER PROVINSI
# ==================================================

def create_province_summary(df):
    """
    Menghitung jumlah fasilitas dan rasio ketersediaan
    relatif pada tingkat provinsi.

    Rasio provinsi dihitung dari total fasilitas dibagi
    total penduduk, bukan rata-rata rasio kabupaten/kota.
    """

    summary = (
        df.groupby("provinsi", as_index=False)
        .agg(
            jumlah_kabupaten_kota=(
                "kabupaten_kota", "count"
            ),
            total_penduduk=(
                "total_penduduk", "sum"
            ),
            total_puskesmas=(
                "total_puskesmas", "sum"
            ),
        )
    )

    summary["puskesmas_per_100k"] = (
        summary["total_puskesmas"]
        / summary["total_penduduk"]
        * 100000
    )

    summary["penduduk_per_puskesmas"] = (
        summary["total_penduduk"]
        / summary["total_puskesmas"]
    )

    summary["peringkat_jumlah_puskesmas"] = (
        summary["total_puskesmas"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

    summary["peringkat_rasio_puskesmas"] = (
        summary["puskesmas_per_100k"]
        .rank(method="min", ascending=False)
        .astype(int)
    )

    return summary.sort_values(
        "puskesmas_per_100k",
        ascending=False,
    )


# ==================================================
# 5. RINGKASAN TEMUAN ANALITIK
# ==================================================

def create_analytics_summary(
    df,
    province_summary,
    lower_threshold,
    upper_threshold,
):
    """Membuat laporan interpretasi hasil analitik."""

    segment_order = [
        "Ketersediaan Relatif Rendah",
        "Ketersediaan Relatif Sedang",
        "Ketersediaan Relatif Tinggi",
    ]

    segment_counts = (
        df["segmen_ketersediaan"]
        .value_counts()
        .reindex(segment_order, fill_value=0)
    )

    # Wilayah dengan rasio tertinggi dan terendah.
    highest_region = df.loc[
        df["puskesmas_per_100k"].idxmax()
    ]

    lowest_region = df.loc[
        df["puskesmas_per_100k"].idxmin()
    ]

    # Provinsi berdasarkan jumlah fasilitas.
    highest_facility = province_summary.loc[
        province_summary["total_puskesmas"].idxmax()
    ]

    # Provinsi berdasarkan rasio.
    highest_rate = province_summary.loc[
        province_summary["puskesmas_per_100k"].idxmax()
    ]

    lowest_rate = province_summary.loc[
        province_summary["puskesmas_per_100k"].idxmin()
    ]

    # Contoh perbandingan Jawa Timur dan Papua Barat Daya.
    comparison_names = [
        "JAWA TIMUR",
        "PAPUA BARAT DAYA",
    ]

    comparison = province_summary[
        province_summary["provinsi"].str.upper().isin(
            comparison_names
        )
    ]

    lines = [
        "HEALTHCARE ACCESS & DEMAND ANALYTICS INDONESIA",
        f"Tahun analisis: {YEAR}",
        "=" * 65,
        "",
        "A. TUJUAN ANALISIS",
        "Analisis bertujuan menggambarkan jumlah Puskesmas "
        "dan ketersediaan relatif fasilitas kesehatan "
        "dibandingkan jumlah penduduk pada tingkat "
        "kabupaten/kota dan provinsi.",
        "",
        "B. CAKUPAN DATA",
        f"Jumlah kabupaten/kota dianalisis: {len(df):,}",
        f"Jumlah provinsi terwakili: {df['provinsi'].nunique():,}",
        f"Total penduduk pada wilayah terintegrasi: "
        f"{df['total_penduduk'].sum():,.0f}",
        f"Total Puskesmas pada wilayah terintegrasi: "
        f"{df['total_puskesmas'].sum():,.0f}",
        "",
        "Catatan cakupan:",
        "Analisis menggunakan wilayah yang berhasil "
        "dicocokkan dari dataset penduduk dan Puskesmas.",
        "Hasil agregasi provinsi karena itu merepresentasikan "
        "wilayah yang masuk dalam data terintegrasi, "
        "bukan otomatis seluruh wilayah pada sumber awal.",
        "",
        "C. DEFINISI INDIKATOR",
        "1. Jumlah Puskesmas: total fasilitas Puskesmas "
        "pada wilayah yang dianalisis.",
        "2. Puskesmas per 100.000 penduduk:",
        "(Total Puskesmas / Total Penduduk) x 100.000.",
        "3. Penduduk per Puskesmas:",
        "Total Penduduk / Total Puskesmas.",
        "",
        "Jumlah Puskesmas dan rasio per 100.000 penduduk "
        "merupakan dua indikator yang berbeda.",
        "Provinsi dengan jumlah fasilitas lebih banyak "
        "belum tentu memiliki rasio lebih tinggi karena "
        "jumlah penduduknya juga dapat lebih besar.",
        "",
        "D. STATISTIK DESKRIPTIF TINGKAT KABUPATEN/KOTA",
        f"Rata-rata rasio: "
        f"{df['puskesmas_per_100k'].mean():.4f}",
        f"Median rasio: "
        f"{df['puskesmas_per_100k'].median():.4f}",
        f"Rasio minimum: "
        f"{df['puskesmas_per_100k'].min():.4f}",
        f"Rasio maksimum: "
        f"{df['puskesmas_per_100k'].max():.4f}",
        "",
        "Wilayah dengan rasio tertinggi:",
        f"{highest_region['kabupaten_kota']}, "
        f"{highest_region['provinsi']}",
        f"{highest_region['puskesmas_per_100k']:.4f} "
        "Puskesmas per 100.000 penduduk.",
        "",
        "Wilayah dengan rasio terendah:",
        f"{lowest_region['kabupaten_kota']}, "
        f"{lowest_region['provinsi']}",
        f"{lowest_region['puskesmas_per_100k']:.4f} "
        "Puskesmas per 100.000 penduduk.",
        "",
        "E. PERBANDINGAN ANTARPROVINSI",
        "",
        "Provinsi dengan jumlah Puskesmas terbanyak:",
        f"{highest_facility['provinsi']}: "
        f"{highest_facility['total_puskesmas']:,.0f} Puskesmas.",
        f"Penduduk: {highest_facility['total_penduduk']:,.0f}.",
        f"Rasio: {highest_facility['puskesmas_per_100k']:.4f} "
        "per 100.000 penduduk.",
        "",
        "Provinsi dengan rasio tertinggi:",
        f"{highest_rate['provinsi']}: "
        f"{highest_rate['total_puskesmas']:,.0f} Puskesmas.",
        f"Penduduk: {highest_rate['total_penduduk']:,.0f}.",
        f"Rasio: {highest_rate['puskesmas_per_100k']:.4f} "
        "per 100.000 penduduk.",
        "",
        "Provinsi dengan rasio terendah:",
        f"{lowest_rate['provinsi']}: "
        f"{lowest_rate['puskesmas_per_100k']:.4f} "
        "per 100.000 penduduk.",
        "",
        "Perbandingan Jawa Timur dan Papua Barat Daya:",
    ]

    if len(comparison) == 2:
        for _, row in comparison.iterrows():
            lines.append(
                f"- {row['provinsi']}: "
                f"{row['total_puskesmas']:,.0f} Puskesmas; "
                f"{row['total_penduduk']:,.0f} penduduk; "
                f"rasio {row['puskesmas_per_100k']:.4f} "
                "per 100.000 penduduk."
            )

        jatim = comparison[
            comparison["provinsi"].str.upper() == "JAWA TIMUR"
        ].iloc[0]

        papua_barat_daya = comparison[
            comparison["provinsi"].str.upper() == "PAPUA BARAT DAYA"
        ].iloc[0]

        lines.extend([
            "",
            "Interpretasi perbandingan:",
            f"Jawa Timur memiliki "
            f"{jatim['total_puskesmas']:,.0f} Puskesmas, "
            "lebih banyak dibandingkan Papua Barat Daya.",
            "Namun, jumlah penduduk Jawa Timur juga jauh "
            "lebih besar sehingga rasio Puskesmas per "
            "100.000 penduduknya lebih rendah.",
            f"Papua Barat Daya memiliki rasio "
            f"{papua_barat_daya['puskesmas_per_100k']:.4f}, "
            f"sedangkan Jawa Timur "
            f"{jatim['puskesmas_per_100k']:.4f}.",
            "Hal ini menunjukkan bahwa peringkat berdasarkan "
            "jumlah fasilitas berbeda dari peringkat "
            "berdasarkan rasio terhadap penduduk.",
        ])
    else:
        lines.append(
            "Perbandingan tidak dapat ditampilkan karena "
            "salah satu provinsi tidak ditemukan dalam data."
        )

    lines.extend([
        "",
        "F. HASIL SEGMENTASI KABUPATEN/KOTA",
        "Metode: pembagian berdasarkan kuantil 1/3 dan 2/3.",
        f"Batas kuantil pertama: {lower_threshold:.4f}",
        f"Batas kuantil kedua: {upper_threshold:.4f}",
    ])

    for segment in segment_order:
        count = int(segment_counts[segment])
        percentage = count / len(df) * 100

        lines.append(
            f"{segment}: {count} wilayah "
            f"({percentage:.2f}%)."
        )

    lines.extend([
        "",
        "Interpretasi segmentasi:",
        "Kategori rendah, sedang, dan tinggi menunjukkan "
        "posisi relatif suatu wilayah terhadap distribusi "
        "rasio pada dataset yang dianalisis.",
        "Kategori ini bukan standar resmi kecukupan "
        "Puskesmas atau standar pelayanan kesehatan.",
        "",
        "G. KETERBATASAN ANALISIS",
        "1. Analisis hanya mencakup wilayah yang berhasil "
        "diintegrasikan dari kedua sumber data.",
        "2. Perbedaan cakupan wilayah dapat memengaruhi "
        "hasil agregasi provinsi.",
        "3. Rasio tidak mengukur jarak atau waktu tempuh "
        "masyarakat menuju Puskesmas.",
        "4. Rasio tidak memperhitungkan kapasitas, jumlah "
        "tenaga kesehatan, beban pasien, maupun kualitas "
        "pelayanan setiap fasilitas.",
        "5. Data penduduk dan Puskesmas menggambarkan "
        "jumlah agregat wilayah, bukan distribusi spasial "
        "penduduk dan fasilitas di dalam wilayah.",
        "6. Batas segmentasi berdasarkan kuantil dataset, "
        "bukan ambang batas kebijakan.",
        "",
        "KESIMPULAN",
        "Jumlah Puskesmas perlu dibaca bersama jumlah "
        "penduduk agar perbandingan antarwilayah lebih "
        "proporsional.",
        "Rasio Puskesmas per 100.000 penduduk memberikan "
        "gambaran ketersediaan relatif, tetapi tidak dapat "
        "digunakan sendirian untuk menyimpulkan akses "
        "pelayanan kesehatan secara geografis maupun "
        "kualitas layanan.",
    ])

    output_path = OUTPUT_REPORT / "analytics_summary.txt"

    output_path.write_text(
        "\n".join(lines),
        encoding="utf-8",
    )

    print(f"Ringkasan tersimpan: {output_path}")


# ==================================================
# 6. FUNGSI BANTU VISUALISASI
# ==================================================

def save_figure(filename):
    """Menyimpan grafik dan menutup figure."""

    plt.tight_layout()
    plt.savefig(
        OUTPUT_FIGURES / filename,
        dpi=160,
        bbox_inches="tight",
    )
    plt.close()


# ==================================================
# 7. VISUALISASI
# ==================================================

def create_visualizations(df, province_summary):
    """Menghasilkan visualisasi deskriptif dan perbandingan."""

    # ------------------------------------------------
    # Grafik 1: Jumlah Puskesmas terbanyak
    # ------------------------------------------------

    top_facilities = (
        province_summary
        .nlargest(10, "total_puskesmas")
        .sort_values("total_puskesmas")
    )

    plt.figure(figsize=(11, 7))

    bars = plt.barh(
        top_facilities["provinsi"],
        top_facilities["total_puskesmas"],
        edgecolor="black",
    )

    plt.bar_label(bars, fmt="%.0f", padding=4)
    plt.title(
        "10 Provinsi dengan Jumlah Puskesmas Terbanyak"
    )
    plt.xlabel("Jumlah Puskesmas")
    plt.ylabel("Provinsi")
    save_figure("province_facility_count.png")

    # ------------------------------------------------
    # Grafik 2: Rasio Puskesmas per 100.000 penduduk
    # ------------------------------------------------

    top_rate = (
        province_summary
        .nlargest(10, "puskesmas_per_100k")
        .sort_values("puskesmas_per_100k")
    )

    plt.figure(figsize=(11, 7))

    bars = plt.barh(
        top_rate["provinsi"],
        top_rate["puskesmas_per_100k"],
        edgecolor="black",
    )

    plt.bar_label(bars, fmt="%.2f", padding=4)
    plt.title(
        "10 Provinsi dengan Rasio Puskesmas Tertinggi"
    )
    plt.xlabel("Puskesmas per 100.000 penduduk")
    plt.ylabel("Provinsi")
    save_figure("province_availability_rate.png")

    # ------------------------------------------------
    # Grafik 3: Hubungan penduduk dan fasilitas
    # ------------------------------------------------

    plt.figure(figsize=(10, 7))

    plt.scatter(
        province_summary["total_penduduk"],
        province_summary["total_puskesmas"],
        alpha=0.75,
    )

    # Label beberapa provinsi dengan jumlah fasilitas
    # dan rasio tertinggi agar grafik tetap terbaca.
    label_rows = pd.concat([
        province_summary.nlargest(5, "total_puskesmas"),
        province_summary.nlargest(5, "puskesmas_per_100k"),
    ]).drop_duplicates(subset=["provinsi"])

    for _, row in label_rows.iterrows():
        plt.annotate(
            row["provinsi"],
            (
                row["total_penduduk"],
                row["total_puskesmas"],
            ),
            fontsize=7,
            xytext=(4, 4),
            textcoords="offset points",
        )

    plt.title(
        "Hubungan Jumlah Penduduk dan Jumlah Puskesmas"
    )
    plt.xlabel("Jumlah penduduk")
    plt.ylabel("Jumlah Puskesmas")
    plt.xscale("log")
    plt.yscale("log")
    save_figure("population_vs_facilities.png")

    # ------------------------------------------------
    # Grafik 4: Distribusi rasio tingkat kabupaten/kota
    # ------------------------------------------------

    plt.figure(figsize=(10, 6))

    plt.hist(
        df["puskesmas_per_100k"],
        bins=25,
        edgecolor="black",
    )

    plt.axvline(
        df["puskesmas_per_100k"].median(),
        linestyle="--",
        label="Median",
    )

    plt.title(
        "Distribusi Rasio Puskesmas per 100.000 Penduduk"
    )
    plt.xlabel("Puskesmas per 100.000 penduduk")
    plt.ylabel("Jumlah kabupaten/kota")
    plt.legend()
    save_figure("distribution_availability.png")

    # ------------------------------------------------
    # Grafik 5: Jumlah wilayah per segmen
    # ------------------------------------------------

    segment_order = [
        "Ketersediaan Relatif Rendah",
        "Ketersediaan Relatif Sedang",
        "Ketersediaan Relatif Tinggi",
    ]

    counts = (
        df["segmen_ketersediaan"]
        .value_counts()
        .reindex(segment_order, fill_value=0)
    )

    plt.figure(figsize=(10, 6))

    bars = plt.bar(
        counts.index,
        counts.values,
        edgecolor="black",
    )

    plt.bar_label(bars, fmt="%.0f", padding=4)
    plt.title(
        "Jumlah Kabupaten/Kota Berdasarkan Segmen Ketersediaan"
    )
    plt.xlabel("Segmen ketersediaan relatif")
    plt.ylabel("Jumlah kabupaten/kota")
    plt.xticks(rotation=12, ha="right")
    save_figure("regional_segments.png")

    # ------------------------------------------------
    # Grafik 6: Perbandingan Jawa Timur dan Papua Barat Daya
    # ------------------------------------------------

    comparison_names = [
        "JAWA TIMUR",
        "PAPUA BARAT DAYA",
    ]

    comparison = province_summary[
        province_summary["provinsi"].str.upper().isin(
            comparison_names
        )
    ].copy()

    if len(comparison) == 2:
        comparison["label"] = comparison["provinsi"]

        fig, axes = plt.subplots(
            1,
            2,
            figsize=(12, 5),
        )

        axes[0].bar(
            comparison["label"],
            comparison["total_puskesmas"],
            edgecolor="black",
        )
        axes[0].set_title("Jumlah Puskesmas")
        axes[0].set_ylabel("Jumlah fasilitas")
        axes[0].tick_params(axis="x", rotation=15)

        axes[1].bar(
            comparison["label"],
            comparison["puskesmas_per_100k"],
            edgecolor="black",
        )
        axes[1].set_title("Rasio per 100.000 Penduduk")
        axes[1].set_ylabel("Puskesmas per 100.000 penduduk")
        axes[1].tick_params(axis="x", rotation=15)

        fig.suptitle(
            "Perbedaan Jumlah dan Ketersediaan Relatif Puskesmas"
        )
        fig.tight_layout()

        fig.savefig(
            OUTPUT_FIGURES / "jatim_papua_comparison.png",
            dpi=160,
            bbox_inches="tight",
        )
        plt.close(fig)

    print("Enam kelompok visualisasi analitik selesai dibuat.")


# ==================================================
# 8. MENJALANKAN SELURUH PROSES ANALITIK
# ==================================================

def main():
    print("=" * 60)
    print("MEMULAI ANALISIS HEALTHCARE")
    print("=" * 60)

    df = load_analytics_data()

    print(f"Data berhasil dibaca: {len(df)} wilayah.")

    validate_analytics_data(df)

    segmented, lower, upper = create_region_segments(df)

    province_summary = create_province_summary(df)

    # Menyimpan data hasil analitik.
    segmented.to_csv(
        OUTPUT_DATA / "region_segments.csv",
        index=False,
    )

    province_summary.to_csv(
        OUTPUT_DATA / "province_summary.csv",
        index=False,
    )

    # Membuat laporan dan visualisasi.
    create_analytics_summary(
        segmented,
        province_summary,
        lower,
        upper,
    )

    create_visualizations(
        segmented,
        province_summary,
    )

    print("=" * 60)
    print("ANALISIS HEALTHCARE BERHASIL")
    print("=" * 60)

    print(f"Wilayah dianalisis: {len(segmented)}")
    print(f"Provinsi terwakili: {segmented['provinsi'].nunique()}")
    print(f"Output data: {OUTPUT_DATA}")
    print(f"Output laporan: {OUTPUT_REPORT}")
    print(f"Output grafik: {OUTPUT_FIGURES}")


if __name__ == "__main__":
    main()
