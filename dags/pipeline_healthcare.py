"""
DAG: Healthcare Access & Demand Analytics Indonesia

Alur:
1. Ingestion Puskesmas kabupaten/kota
2. Cleaning data penduduk
3. Validasi kedua sumber data
4. Integrasi dataset
5. Validasi hasil integrasi
6. Transformasi indikator analitik
7. Build DuckDB Star Schema
"""

import logging
import sys
from datetime import timedelta

import pendulum

from airflow import DAG
from airflow.providers.standard.operators.bash import BashOperator




# Menambahkan direktori proyek ke Python module search path.
PROJECT_DIR = "/opt/airflow"

if PROJECT_DIR not in sys.path:
    sys.path.insert(0, PROJECT_DIR)

from src.monitoring.telegram_notifier import send_telegram_message


import traceback


def get_error_details(context):
    """Mengambil detail error dan lokasi traceback."""

    exception = context.get("exception")

    if exception is None:
        return {
            "error": "Penyebab error tidak tersedia.",
            "location": "Traceback tidak tersedia.",
        }

    tb = traceback.extract_tb(exception.__traceback__)

    if tb:
        last_frame = tb[-1]

        location = (
            f"File: {last_frame.filename}\n"
            f"Line: {last_frame.lineno}\n"
            f"Function: {last_frame.name}"
        )
    else:
        location = "Lokasi traceback tidak tersedia."

    return {
        "error": f"{type(exception).__name__}: {exception}",
        "location": location,
    }


# ============================================================
# KONFIGURASI
# ============================================================

PROJECT_DIR = "/opt/airflow"



def notify_task_retry(context):
    ti = context.get("task_instance")
    details = get_error_details(context)

    if not ti:
        return

    message = (
        "⚠️ HEALTHCARE PIPELINE - TASK RETRY\n\n"
        f"DAG: {ti.dag_id}\n"
        f"Task: {ti.task_id}\n"
        f"Percobaan: {ti.try_number}\n\n"
        "ERROR DETAILS:\n"
        f"{details['error']}\n\n"
        "ERROR LOCATION:\n"
        f"{details['location']}\n\n"
        "Airflow akan mencoba menjalankan task kembali."
    )

    logging.warning(message)
    send_telegram_message(message)




def notify_task_failure(context):
    ti = context.get("task_instance")
    details = get_error_details(context)

    if not ti:
        return

    message = (
        "🚨 HEALTHCARE PIPELINE - TASK FAILED\n\n"
        f"DAG: {ti.dag_id}\n"
        f"Task: {ti.task_id}\n"
        f"Percobaan: {ti.try_number}\n\n"
        "ERROR DETAILS:\n"
        f"{details['error']}\n\n"
        "ERROR LOCATION:\n"
        f"{details['location']}\n\n"
        "Task gagal setelah seluruh percobaan retry."
    )

    logging.error(message)
    send_telegram_message(message)



def notify_task_recovery(context):
    """Mengirim notifikasi jika task berhasil setelah retry."""

    ti = context.get("task_instance")

    if not ti or ti.try_number <= 1:
        return

    message = (
        "✅ HEALTHCARE PIPELINE - TASK RECOVERED\n\n"
        f"DAG: {ti.dag_id}\n"
        f"Task: {ti.task_id}\n"
        f"Berhasil pada percobaan ke-{ti.try_number}.\n"
        "Task berhasil setelah mengalami retry."
    )

    logging.info(message)
    send_telegram_message(message)



default_args = {
    "owner": "healthcare-analytics",
    "depends_on_past": False,
    "retries": 2,
    "retry_delay": timedelta(minutes=5),
    "on_failure_callback": notify_task_failure,
    "on_retry_callback": notify_task_retry,
    "on_success_callback": notify_task_recovery,
}


# ============================================================
# DEFINISI DAG
# ============================================================

with DAG(
    dag_id="pipeline_healthcare",
    description="ETL pipeline Healthcare Access & Demand Analytics Indonesia",
    default_args=default_args,
    start_date=pendulum.datetime(2026, 12, 1, tz="Asia/Jakarta"),
    schedule="@monthly",
    catchup=False,
    max_active_runs=1,
    tags=["healthcare", "etl", "duckdb", "final-project"],
) as dag:

    # --------------------------------------------------------
    # TASK 1: INGESTION PUSKESMAS
    # --------------------------------------------------------

    extract_puskesmas = BashOperator(
        task_id="extract_puskesmas_kabkota",
        bash_command=(
            "python -u src/ingestion/extract_puskesmas_kabkota.py "
            "--pdf data/raw/2026kepmenkes1206.pdf "
            "--output data/processed/puskesmas_kabupaten_kota.csv "
            "--recap-output data/processed/puskesmas_rekap_provinsi.csv "
            "--review-output data/processed/puskesmas_extraction_review.csv "
            "--first-page 5 "
            "--last-page 42"
        ),
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 2: CLEANING DATA PENDUDUK
    # --------------------------------------------------------

    clean_population = BashOperator(
        task_id="clean_population",
        bash_command="python -u src/clean_population.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 3A: VALIDASI DATA PUSKESMAS
    # --------------------------------------------------------

    validate_puskesmas = BashOperator(
        task_id="validate_puskesmas",
        bash_command="python -u src/validation/validate_puskesmas.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 3B: VALIDASI DATA PENDUDUK
    # --------------------------------------------------------

    validate_population = BashOperator(
        task_id="validate_population",
        bash_command="python -u src/validation/validate_population.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 4: INTEGRASI DATA
    # --------------------------------------------------------

    integrate_data = BashOperator(
        task_id="integrate_datasets",
        bash_command="python -u src/integration/integrate_datasets.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 5: VALIDASI HASIL INTEGRASI
    # --------------------------------------------------------

    validate_integration = BashOperator(
        task_id="validate_integration",
        bash_command="python -u src/validation/validate_integration.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 6: TRANSFORMASI DATA ANALITIK
    # --------------------------------------------------------

    transform_analytics = BashOperator(
        task_id="transform_analytics",
        bash_command="python -u src/transformation/transform_analytics.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 7: BUILD DATA WAREHOUSE
    # --------------------------------------------------------

    build_warehouse = BashOperator(
        task_id="build_duckdb_warehouse",
        bash_command="python -u src/warehouse/build_warehouse.py",
        cwd=PROJECT_DIR,
    )

    # --------------------------------------------------------
    # TASK 8 : ANALYTICS & VISUALISASI 
    # --------------------------------------------------------

    generate_analytical_insights = BashOperator(
        task_id="generate_analytical_insights",
        bash_command=(
            "python -m src.analytics.analyze_healthcare"
        ),
        cwd=PROJECT_DIR,
    )

    # ========================================================
    # DEPENDENCIES / ALUR PIPELINE
    # ========================================================

    # Kedua sumber data diproses secara independen.
    extract_puskesmas >> validate_puskesmas
    clean_population >> validate_population

    # Integrasi menunggu kedua validasi sumber berhasil.
    [validate_puskesmas, validate_population] >> integrate_data

    # Tahapan berikutnya berjalan berurutan.
    integrate_data >> validate_integration
    validate_integration >> transform_analytics
    transform_analytics >> build_warehouse
    build_warehouse >> generate_analytical_insights