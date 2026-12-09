import re
from net_diag_agent.config import PROJECT_ROOT

RUNBOOKS_DIR = PROJECT_ROOT / "docs" / "runbooks"


def _tokenize(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9áéíóúâêôãõç_-]{3,}", text.lower())
    return set(words)


def retrieve_runbook_context(query: str, max_sections: int = 3) -> tuple[str, list[str]]:
    """Busca seções relevantes nos runbooks Markdown e retorna o texto consolidado e as fontes."""
    if not RUNBOOKS_DIR.exists():
        return "", []

    query_tokens = _tokenize(query)
    scored_chunks: list[tuple[int, str, str]] = []

    for md_file in sorted(RUNBOOKS_DIR.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        sections = re.split(r"(?=^##\s+)", content, flags=re.MULTILINE)

        for section in sections:
            cleaned = section.strip()
            if not cleaned:
                continue
            section_tokens = _tokenize(cleaned)
            overlap = len(query_tokens & section_tokens)
            score = overlap + (1 if "n1" in section_tokens or "n2" in section_tokens else 0)
            if score > 0:
                scored_chunks.append((score, md_file.name, cleaned))

    scored_chunks.sort(key=lambda item: item[0], reverse=True)
    top = scored_chunks[:max_sections]

    if not top:
        return "", []

    sources = list(dict.fromkeys(item[1] for item in top))
    formatted = "\n\n---\n\n".join(f"[Fonte: {src}]\n{text}" for _, src, text in top)
    return formatted, sources