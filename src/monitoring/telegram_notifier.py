
import logging
import os

import requests


def send_telegram_message(message: str) -> bool:
    """
    Mengirim pesan notifikasi ke chat Telegram pribadi.
    Token dan Chat ID dibaca dari environment variable.
    """

    token = os.getenv("TELEGRAM_BOT_TOKEN")
    chat_id = os.getenv("TELEGRAM_CHAT_ID")

    if not token or not chat_id:
        logging.warning(
            "Telegram belum dikonfigurasi. Notifikasi dilewati."
        )
        return False

    url = f"https://api.telegram.org/bot{token}/sendMessage"

    try:
        response = requests.post(
            url,
            data={
                "chat_id": chat_id,
                "text": message[:4000],
            },
            timeout=10,
        )

        response.raise_for_status()

        result = response.json()

        if not result.get("ok"):
            logging.error(
                "Telegram menolak notifikasi: %s",
                result.get("description"),
            )
            return False

        logging.info("Notifikasi Telegram berhasil dikirim.")
        return True

    except requests.RequestException:
        logging.exception(
            "Gagal mengirim notifikasi Telegram."
        )
        return False
