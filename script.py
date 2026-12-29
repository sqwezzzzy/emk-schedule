import json
import os
import re
from datetime import datetime
from urllib.parse import urljoin
import requests
import pdfplumber

# Настройки
GROUP_NAME = "ВЕБ-612К"
OUTPUT_FILE = "schedule.json"
LOCAL_PDF = "temp_schedule.pdf"

# Страница с расписанием (можно переопределить через GitHub Secrets: SCHEDULE_PAGE_URL)
PAGE_URL = os.environ.get("SCHEDULE_PAGE_URL", "https://xn--d1abafrgaft.xn--p1ai/pages/raspisanie.php")
# Резервная прямая ссылка на PDF, если парсинг страницы не сработал
FALLBACK_PDF_URL = os.environ.get("SCHEDULE_PDF_URL", "")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
}


def find_latest_pdf_url(page_url: str) -> str | None:
    if not page_url:
        return None
    try:
        resp = requests.get(page_url, headers=HEADERS, timeout=30)
        resp.raise_for_status()
        html = resp.text

        # Ищем ссылки на PDF с датой вида YYYY-MM-DD.pdf или любые .pdf ссылки
        candidates = re.findall(r"""href=["']([^"']*\.pdf[^"']*)["']""", html, flags=re.IGNORECASE)
        if not candidates:
            candidates = re.findall(r"""(?:https?://|/|\./)[^\s"'<>]+\.pdf""", html, flags=re.IGNORECASE)

        if not candidates:
            print("Ссылки на PDF на странице не найдены.")
            return None

        normalized = []
        for raw_url in candidates:
            full_url = urljoin(page_url, raw_url.strip())
            date_match = re.search(r"(\d{4})[-_.](\d{2})[-_.](\d{2})", full_url)
            if date_match:
                date_key = tuple(map(int, date_match.groups()))
            else:
                dmy_match = re.search(r"(\d{2})[._-](\d{2})[._-](\d{4})", full_url)
                if dmy_match:
                    d, m, y = map(int, dmy_match.groups())
                    date_key = (y, m, d)
                else:
                    date_key = (0, 0, 0)
            normalized.append((date_key, full_url))

        normalized.sort(key=lambda item: item[0], reverse=True)
        best_url = normalized[0][1]
        print(f"Найден свежий PDF: {best_url}")
        return best_url
    except Exception as e:
        print(f"Ошибка при парсинге страницы {page_url}: {e}")
        return None


def download_pdf(url: str, dest: str) -> bool:
    if not url:
        print("Не указана ссылка на PDF.")
        return False
    try:
        resp = requests.get(url, headers=HEADERS, timeout=45)
        resp.raise_for_status()
        with open(dest, "wb") as f:
            f.write(resp.content)
        print(f"PDF успешно скачан: {dest} ({len(resp.content)} байт)")
        return True
    except Exception as e:
        print(f"Ошибка при скачивании PDF: {e}")
        return False


def parse_schedule(pdf_path: str, group_name: str, source_url: str = "") -> dict:
    lessons = []
    if not os.path.exists(pdf_path):
        return {
            "group": group_name,
            "source_pdf": source_url,
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "lessons": lessons,
        }

    target_group = re.sub(r"[^А-ЯЁA-Z0-9]", "", group_name.upper())

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            for table in tables:
                if not table:
                    continue

                group_col = None
                for row in table[:6]:
                    for idx, cell in enumerate(row or []):
                        if not cell:
                            continue
                        norm_cell = re.sub(r"[^А-ЯЁA-Z0-9]", "", cell.upper())
                        if target_group and target_group in norm_cell:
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
                    norm_cell = re.sub(r"[^А-ЯЁA-Z0-9]", "", cell_text.upper())
                    if not cell_text or target_group in norm_cell:
                        continue

                    cleaned = re.sub(r"\s+", " ", cell_text).strip()
                    lines = [re.sub(r"\s+", " ", ln).strip() for ln in cell_text.splitlines() if ln.strip()]

                    room_match = re.search(
                        r"(?:каб\.?|ауд\.?)\s*\d+[а-яА-Яa-zA-Z0-9-]*|\d{3}[а-яА-Яa-zA-Z]?",
                        cleaned,
                        flags=re.IGNORECASE,
                    )
                    room = room_match.group(0) if room_match else ""

                    teacher_match = re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.[А-ЯЁ]\.", cleaned)
                    teacher = teacher_match.group(0) if teacher_match else (lines[1] if len(lines) > 1 else "")
                    subject = lines[0] if lines else cleaned

                    time_slot = ""
                    for col_idx in range(min(3, len(row))):
                        val = (row[col_idx] or "").strip()
                        if val:
                            time_slot = re.sub(r"\s+", " ", val)
                            break

                    lessons.append({
                        "page": page_idx,
                        "time": time_slot,
                        "subject": subject,
                        "teacher": teacher,
                        "room": room,
                        "raw": cleaned,
                    })

    return {
        "group": group_name,
        "source_pdf": source_url,
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "lessons": lessons,
    }


def main():
    pdf_url = find_latest_pdf_url(PAGE_URL) or FALLBACK_PDF_URL

    if pdf_url and download_pdf(pdf_url, LOCAL_PDF):
        data = parse_schedule(LOCAL_PDF, GROUP_NAME, source_url=pdf_url)
        if os.path.exists(LOCAL_PDF):
            os.remove(LOCAL_PDF)
    else:
        data = {
            "group": GROUP_NAME,
            "source_pdf": pdf_url or "",
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "note": "Не удалось найти или скачать свежий PDF со страницы расписания",
            "lessons": [],
        }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Готово! Сохранено в {OUTPUT_FILE}, пар найдено: {len(data['lessons'])}")


if __name__ == "__main__":
    main()
