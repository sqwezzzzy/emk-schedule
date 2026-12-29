[29.12.2026 14:36] I hate all people: import json
import os
import re
from datetime import datetime, timedelta
from urllib.parse import quote, urljoin, urlparse, urlunparse
import pdfplumber
import requests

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


def norm_code(text: str) -> str:
    return re.sub(r"[^А-ЯЁA-Z0-9]", "", (text or "").upper())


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
        raw_links = re.findall(r"""href=["']([^"']*\.pdf[^"']*)["']""", resp.text, flags=re.IGNORECASE)
        if not raw_links:
            raw_links = re.findall(r"""(?:https?://|/)[^\s"'<>]+\.pdf""", resp.text, flags=re.IGNORECASE)

        urls, seen = [], set()
        for raw in raw_links:
            full = encode_url(urljoin(page_url, raw.strip()))
            if full not in seen:
                seen.add(full)
                urls.append(full)

        urls.sort(
            key=lambda u: tuple(map(int, re.search(r"(\d{4})[-_.](\d{2})[-_.](\d{2})", u).groups()))
            if re.search(r"(\d{4})[-_.](\d{2})[-_.](\d{2})", u)
            else (0, 0, 0),
            reverse=True,
        )
        return urls
    except Exception as e:
        print(f"Ошибка при запросе страницы: {e}")
        return []


def candidate_date_urls() -> list[str]:
    base = "http://xn--d1abafrgaft.xn--p1ai/pdf/%D0%A1%D1%82%D1%83%D0%B4%D0%B5%D0%BD%D1%82%D1%83/%D0%A0%D0%B0%D1%81%D0%BF%D0%B8%D1%81%D0%B0%D0%BD%D0%B8%D0%B5/"
    now = datetime.now()
    deltas = list(range(0, 8)) + [ -d for d in range(1, 8) ]
    return [f"{base}{(now + timedelta(days=d)).strftime('%Y-%m-%d')}.pdf" for d in deltas]


def download_first_valid_pdf(urls: list[str], dest: str) -> str | None:
    for url in urls:
        try:
            resp = requests.get(encode_url(url), headers=HEADERS, timeout=40)
            if resp.status_code == 200 and resp.content.startswith(b"%PDF"):
                with open(dest, "wb") as f:
                    f.write(resp.content)
                print(f"Скачан PDF: {url}")
                return url
        except Exception:
            continue
    return None


def parse_schedule(pdf_path: str, group_name: str, source_url: str) -> dict:
    target = norm_code(group_name)
    lessons = []
    detected_groups = []
    group_pattern = re.compile(r"\b[А-ЯЁ]{1,4}-\d{1,3}[Кк]?\b")

    with pdfplumber.open(pdf_path) as pdf:
        for page_idx, page in enumerate(pdf.pages, start=1):
            words = page.extract_words(keep_blank_chars=False) or []
            # Группируем слова по строкам (y0)
            lines_by_y = []
            for w in sorted(words, key=lambda x: (round(x["top"], 1), x["x0"])):
                if not lines_by_y or abs(w["top"] - lines_by_y[-1][0]["top"]) > 4:
                    lines_by_y.append([w])
                else:
                    lines_by_y[-1].append(w)

            headers = []
            for line_words in lines_by_y:
                line_text = " ".join(w["text"] for w in line_words)
                for m in group_pattern.finditer(line_text):
[29.12.2026 14:36] I hate all people: code = m.group(0)
                    if code not in detected_groups:
                        detected_groups.append(code)
                    if norm_code(code) == target:
                        x0 = min(w["x0"] for w in line_words if m.group(0) in line_text)
                        # Берём горизонтальный диапазон заголовка на строке
                        matching = [w for w in line_words if norm_code(w["text"]) and norm_code(w["text"]) in target]
                        hx0 = matching[0]["x0"] - 12 if matching else line_words[0]["x0"]
                        hx1 = matching[-1]["x1"] + 35 if matching else line_words[-1]["x1"]
                        headers.append((line_words[0]["top"], hx0, hx1))

            for top_y, hx0, hx1 in headers:
                bottom_y = top_y + 160
                block_words = [
                    w for w in words
                    if top_y + 3 < w["top"] < bottom_y and (hx0 - 5) <= w["x0"] <= (hx1 + 5)
                ]
                # Останавливаемся, если ниже встретился новый заголовок группы в том же столбце
                rows = []
                for w in sorted(block_words, key=lambda x: (round(x["top"], 1), x["x0"])):
                    if not rows or abs(w["top"] - rows[-1][0]["top"]) > 5:
                        rows.append([w])
                    else:
                        rows[-1].append(w)

                for r_words in rows:
                    text = " ".join(w["text"] for w in r_words).strip()
                    if not text or norm_code(text) == target:
                        continue
                    if group_pattern.search(text) and len(text) < 25:
                        break

                    room_m = re.search(r"\b(?:с\.?з\.?|\d{2,3}[а-яА-Яa-zA-Z]?)\b", text, flags=re.IGNORECASE)
                    teacher_m = re.search(r"[А-ЯЁ][а-яё]+\s+[А-ЯЁ]\.[А-ЯЁ]?\.", text)
                    lessons.append({
                        "page": page_idx,
                        "time": "",
                        "subject": text,
                        "teacher": teacher_m.group(0) if teacher_m else "",
                        "room": room_m.group(0) if room_m else "",
                        "raw": text,
                    })

    return {
        "group": group_name,
        "source_pdf": source_url,
        "updated_at": datetime.utcnow().isoformat() + "Z",
        "detected_groups": detected_groups,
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
            "detected_groups": [],
            "note": "Не удалось скачать PDF ни со страницы, ни по датам",
            "lessons": [],
        }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(f"Групп найдено: {len(data['detected_groups'])}, пар для {GROUP_NAME}: {len(data['lessons'])}")


if name == "main":
    main()
