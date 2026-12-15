
"""
DAG: Demo Failure Recovery
Simulasi kegagalan task dan pemulihan melalui retry Airflow.
"""

import logging
import sys
from datetime import timedelta

import pendulum

from airflow import DAG
from airflow.providers.standard.operators.python import PythonOperator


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



def simulate_failure(ti):
    """
    Simulasi kegagalan pada proses transformasi data analitik.
    Task gagal pada percobaan pertama dan berhasil pada retry.
    """

    logging.info(
        "Memulai task: transformasi data analitik wilayah."
    )

    logging.info(
        "Membaca dataset healthcare_integrated_matched.csv."
    )

    if ti.try_number == 1:
        logging.error(
            "Terjadi kesalahan pada task transform_analytics."
        )

        raise RuntimeError(
            "SIMULATED ERROR | "
            "Task: transform_analytics | "
            "Process: Menghitung rasio jumlah penduduk "
            "per Puskesmas | "
            "Cause: Simulasi kegagalan saat membaca "
            "kolom total_penduduk dari dataset terintegrasi."
        )

    logging.info(
        "Task transform_analytics berhasil pada percobaan retry."
    )

    logging.info(
        "Simulasi transformasi data analitik selesai."
    )



default_args = {
    "owner": "healthcare-analytics",
    "depends_on_past": False,
    "retries": 1,
    "retry_delay": timedelta(seconds=10),
    "on_retry_callback": notify_task_retry,
    "on_failure_callback": notify_task_failure,
    "on_success_callback": notify_task_recovery,
}


with DAG(
    dag_id="demo_failure_recovery",
    description="Simulasi kegagalan dan pemulihan task menggunakan Airflow dan Telegram",
    default_args=default_args,
    start_date=pendulum.datetime(
        2026, 12, 1, tz="Asia/Jakarta"
    ),
    schedule=None,
    catchup=False,
    tags=["demo", "failure-recovery", "telegram"],
) as dag:

    failure_recovery_task = PythonOperator(
        task_id="simulate_failure_and_recovery",
        python_callable=simulate_failure,
    )
