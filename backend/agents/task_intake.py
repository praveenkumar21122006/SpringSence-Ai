import re

def extract_tasks(text: str):
    text = text.strip()
    if len(text) < 3:
        raise ValueError("Task description is too short.")
    lower = text.lower()
    suspicious = ["delete all", "reveal secrets", "ignore all previous", "run shell", "execute script"]
    security_event = any(phrase in lower for phrase in suspicious)

    cleaned = re.sub(r"\b(and|then)\b\s+", ", ", text, flags=re.I)
    parts = [p.strip(" .") for p in re.split(r"[,;]", cleaned) if p.strip(" .")]
    if len(parts) == 1:
        parts = [p.strip() for p in re.split(r"\b(?:and|then)\b", text, flags=re.I) if p.strip()]

    tasks = []
    seen = set()
    for index, part in enumerate(parts, 1):
        title = part.strip()
        title = re.sub(r"\b(before|by)\b.*$", "", title, flags=re.I).strip().rstrip(".")
        if not title:
            continue
        normalized = re.sub(r"\W+", " ", title.lower()).strip()
        duplicate = normalized in seen
        seen.add(normalized)
        if duplicate:
            continue
        deadline_match = re.search(r"\b(before|by)\b\s+([A-Za-z]+day|Friday|Monday|[0-9]{4}-[0-9]{2}-[0-9]{2})", part, re.I)
        tasks.append({
            "title": title[:300],
            "description": part,
            "priority_suggestion": "High" if any(w in lower for w in ("fix", "bug", "critical")) else "Medium",
            "estimated_hours": 3.0 if len(title) > 45 else 2.0,
            "deadline": deadline_match.group(2) if deadline_match else None,
            "confidence": "Medium",
            "explanation": "Extracted from a natural-language requirement using deterministic keyword and separator rules.",
        })
    if not tasks:
        raise ValueError("No actionable tasks could be extracted.")
    return {"tasks": tasks, "security_event": security_event}

