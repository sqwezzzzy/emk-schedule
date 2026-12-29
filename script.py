import json
import os
import re
from datetime import datetime
import requests
import pdfplumber

# Настройки
GROUP_NAME = "ВЕБ-612К"
OUTPUT_FILE = "schedule.json"
# Укажи прямую ссылку на PDF с расписанием или страницу, где лежит ссылка
PDF_URL = os.environ.get("SCHEDULE_PDF_URL", "")
LOCAL_PDF = "temp_schedule.pdf"


def download_pdf(url: str, dest: str) -> bool:
    if not url:
        print("Не указана ссылка PDF_URL. Укажи её в переменной или в GitHub Secrets (SCHEDULE_PDF_URL).")
        return False
    try:
        headers = {"User-Agent": "Mozilla/5.0"}
        resp = requests.get(url, headers=headers, timeout=30)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            f.write(resp.content)
        print(f"PDF успешно скачан: {dest}")
        return True
    except Exception as e:
        print(f"Ошибка при скачивании PDF: {e}")
        return False


def parse_schedule(pdf_path: str, group_name: str) -> dict:
    lessons = []
    if not os.path.exists(pdf_path):
        return {
            "group": group_name,
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "lessons": lessons,
        }

    with pdfplumber.open(pdf_path) as pdf:
        for page in pdf.pages:
            tables = page.extract_tables() or []
            for table in tables:
                if not table:
                    continue
                # Ищем индекс колонки с нужной группой
                group_col = None
                for row in table[:5]:
                    for idx, cell in enumerate(row or []):
                        if cell and group_name.upper() in cell.replace(" ", "").upper():
                            group_col = idx
                            break
                    if group_col is not None:
                        break

                if group_col is None:
                    continue

                for row in table:
                    if not row or len(row) <= group_col:
                        continue
                    cell_text = (row[group_col] or "").strip()
                    if not cell_text or group_name.upper() in cell_text.replace(" ", "").upper():
                        continue
                    cleaned = re.sub(r"\s+", " ", cell_text)
                    time_slot = (row[0] or "").strip() if len(row) > 0 else ""
                    lines = [ln.strip() for ln in cell_text.splitlines() if ln.strip()]
                    room_match = re.search(r"(?:каб\.?|ауд\.?)\s*\d+[а-яА-Яa-zA-Z0-9-]*|\b\d{3}[а-яА-Яa-zA-Z]?\b", cleaned)
                    room = room_match.group(0) if room_match else ""
                    teacher_match = re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.[А-ЯЁ]\.", cleaned)
                    teacher = teacher_match.group(0) if teacher_match else (lines[1] if len(lines) > 1 else "")
                    subject = lines[0] if lines else cleaned

                    lessons.append({
                        "time": re.sub(r"\s+", " ", time_slot),
                        "subject": subject,
                        "teacher": teacher,
                        "room": room,
                    })

    return {
        "group": group_name,
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "lessons": lessons,
    }


def main():
    if download_pdf(PDF_URL, LOCAL_PDF):
        data = parse_schedule(LOCAL_PDF, GROUP_NAME)
        os.remove(LOCAL_PDF)
    else:
        data = {
            "group": GROUP_NAME,
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "note": "Укажи SCHEDULE_PDF_URL в script.py или в Secrets репозитория",
            "lessons": [],
        }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Готово! Сохранено в {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
