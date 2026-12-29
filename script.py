def parse_schedule(pdf_path: str, group_name: str, source_url: str) -> dict:
    lessons = []
    target = re.sub(r"[^А-ЯЁA-Z0-9]", "", group_name.upper())

    def is_group_header(text: str) -> bool:
        t = text.upper()
        if any(k in t for k in ("ДИСЦИПЛИНА", "ПРЕПОДАВАТЕЛЬ", "АУД.", "СМЕНА")):
            return True
        return bool(re.fullmatch(r"[А-ЯЁA-Z0-9,\s()\-]+", t) and re.search(r"[А-ЯЁ]{1,3}-\d{2,3}", t))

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
                        # Строго только целевая группа (без ВЕБ-61К / ВЕБ-611К)
                        if target not in norm_cell:
                            continue

                        for sub_r in range(r_idx + 1, min(len(table), r_idx + 16)):
                            sub_row = table[sub_r] or []
                            if c_idx >= len(sub_row):
                                break
                            val = (sub_row[c_idx] or "").strip()
                            if not val:
                                continue
                            cleaned = re.sub(r"\s+", " ", val).strip()
                            if is_group_header(cleaned):
                                break

                            lines = [re.sub(r"\s+", " ", ln).strip() for ln in val.splitlines() if ln.strip()]
                            room_match = re.search(r"(?:каб\.?|ауд\.?|с\.?з\.?)\s*\d*[а-яА-Яa-zA-Z0-9-]*|\b\d{2,3}[а-яА-Яa-zA-Z]?\b", cleaned, flags=re.IGNORECASE)
                            room = room_match.group(0).strip() if room_match else ""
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
