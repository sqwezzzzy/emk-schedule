import json
import os
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin, urlparse, urlunparse
import requests
import pdfplumber

GROUP_NAME = "ВЕБ-612К"
OUTPUT_FILE = "schedule.json"
LOCAL_PDF = "temp_schedule.pdf"

PAGE_URL = os.environ.get(
    "SCHEDULE_PAGE_URL",
    "http://xn--d1abafrgaft.xn--p1ai/pages/raspisanie.php",
)
FALLBACK_PDF_URL = os.environ.get("SCHEDULE_PDF_URL", "")

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
}


def encode_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = parsed.scheme or "http"
    path = quote(parsed.path, safe="/%")
    query = quote(parsed.query, safe="=&%")
    return urlunparse((scheme, parsed.netloc, path, parsed.params, query, parsed.fragment))


def find_pdf_urls(page_url: str) -> list[str]:
    try:
        resp = requests.get(encode_url(page_url), headers=HEADERS, timeout=30)
        resp.raise_for_status()
        resp.encoding = resp.apparent_encoding or "utf-8"
        html = resp.text

        raw_links = re.findall(r"""href=["']([^"']*\.pdf[^"']*)["']""", html, flags=re.IGNORECASE)
        if not raw_links:
            raw_links = re.findall(r"""(?:https?://|/)[^\s"'<>]+\.pdf""", html, flags=re.IGNORECASE)

        urls = []
        seen = set()
        for raw in raw_links:
            full = encode_url(urljoin(page_url, raw.strip()))
            if full not in seen:
                seen.add(full)
                urls.append(full)

        # Сортируем по дате в имени файла (свежие вперёд)
        def date_key(u: str):
            m = re.search(r"(\d{4})[-_.](\d{2})[-_.](\d{2})", u)
            if m:
                return tuple(map(int, m.groups()))
            return (0, 0, 0)

        urls.sort(key=date_key, reverse=True)
        return urls
    except Exception as e:
        print(f"Ошибка при запросе страницы: {e}")
        return []


def candidate_date_urls() -> list[str]:
    base = "http://xn--d1abafrgaft.xn--p1ai/pdf/%D0%A1%D1%82%D1%83%D0%B4%D0%B5%D0%BD%D1%82%D1%83/%D0%A0%D0%B0%D1%81%D0%BF%D0%B8%D1%81%D0%B0%D0%BD%D0%B8%D0%B5/"
    now = datetime.now()
    urls = []
    for delta in range(0, 8):
        d = (now + timedelta(days=delta)).strftime("%Y-%m-%d")
        urls.append(f"{base}{d}.pdf")
    for delta in range(1, 8):
        d = (now - timedelta(days=delta)).strftime("%Y-%m-%d")
        urls.append(f"{base}{d}.pdf")
    return urls


def download_first_valid_pdf(urls: list[str], dest: str) -> str | None:
    for url in urls:
        try:
            resp = requests.get(encode_url(url), headers=HEADERS, timeout=40)
            if resp.status_code != 200:
                continue
            if not resp.content.startswith(b"%PDF"):
                continue
            with open(dest, "wb") as f:
                f.write(resp.content)
            print(f"Скачан PDF: {url}")
            return url
        except Exception:
            continue
    return None


def parse_schedule(pdf_path: str, group_name: str, source_url: str) -> dict:
    lessons = []
    group_tokens = ["ВЕБ-612К", "ВЕБ-61К", "ВЕБ-611К", group_name.upper()]
    norm_tokens = [re.sub(r"[^А-ЯЁA-Z0-9]", "", t) for t in group_tokens]

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            tables = page.extract_tables() or []
            for table in tables:
                for r_idx, row in enumerate(table):
                    if not row:
                        continue
                    for c_idx, cell in enumerate(row):
                        if not cell:
                            continue
                        norm_cell = re.sub(r"[^А-ЯЁA-Z0-9]", "", cell.upper())
                        if not any(tok and tok in norm_cell for tok in norm_tokens):
                            continue
# Читаем строки блока этой группы ниже заголовка
                        for sub_r in range(r_idx + 1, min(len(table), r_idx + 16)):
                            sub_row = table[sub_r] or []
                            if c_idx >= len(sub_row):
                                break
                            val = (sub_row[c_idx] or "").strip()
                            if not val:
                                continue
                            # Если встретили заголовок следующего блока групп — стоп
                            if re.search(r"\b[А-ЯЁ]{1,3}-\d{2,3}[Кк]?\b", val) and "\n" not in val:
                                break

                            cleaned = re.sub(r"\s+", " ", val).strip()
                            lines = [re.sub(r"\s+", " ", ln).strip() for ln in val.splitlines() if ln.strip()]
                            room_match = re.search(r"\b\d{2,3}[а-яА-Яa-zA-Z]?\b", cleaned)
                            room = room_match.group(0) if room_match else ""
                            teacher_match = re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.[А-ЯЁ]?\.", cleaned)
                            teacher = teacher_match.group(0) if teacher_match else ""
                            subject = lines[0] if lines else cleaned

                            time_slot = ""
                            if c_idx > 0 and sub_row[c_idx - 1]:
                                time_slot = re.sub(r"\s+", " ", sub_row[c_idx - 1]).strip()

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
    urls = find_pdf_urls(PAGE_URL)
    if FALLBACK_PDF_URL:
        urls.insert(0, FALLBACK_PDF_URL)
    for u in candidate_date_urls():
        if u not in urls:
            urls.append(u)

    used_url = download_first_valid_pdf(urls, LOCAL_PDF)
    if used_url and os.path.exists(LOCAL_PDF):
        data = parse_schedule(LOCAL_PDF, GROUP_NAME, used_url)
        os.remove(LOCAL_PDF)
    else:
        data = {
            "group": GROUP_NAME,
            "source_pdf": "",
            "updated_at": datetime.utcnow().isoformat() + "Z",
            "note": "Не удалось скачать PDF ни со страницы, ни по датам",
            "lessons": [],
        }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Сохранено пар: {len(data['lessons'])}")


if __name__ == "__main__":
    main()
