#!/usr/bin/env python3
"""readme-check.py - check README.md against the SBRC artifact committee (CTA) template.

The CTA 2026 instructions (https://doc-artefatos.github.io/sbrc2026/subinstrucoes.html) require every
section below, as level-1 headings, in this order, after a title. Experimentos must hold one
"## Reivindicações #X" subsection per claim. Also checks that every relative link in README.md points
to a file that exists.

    python3 tools/readme-check.py [README.md]      exit 0: OK; exit 1: something is missing
"""
import re
import sys
from pathlib import Path

REQUIRED = ["Estrutura do readme.md", "Selos Considerados", "Informações básicas", "Dependências",
            "Preocupações com segurança", "Instalação", "Teste mínimo", "Experimentos", "LICENSE"]
CLAIMS = ["Reivindicações #1", "Reivindicações #2"]   # claims L and I of the v1 paper


def main():
    path = Path(sys.argv[1] if len(sys.argv) > 1 else "README.md")
    text = path.read_text(encoding="utf-8")
    # headings outside fenced code blocks
    lines, fenced = [], False
    for ln in text.splitlines():
        if ln.startswith("```"):
            fenced = not fenced
        elif not fenced:
            lines.append(ln)
    h1 = [ln[2:].strip() for ln in lines if ln.startswith("# ")]
    h2 = [ln[3:].strip() for ln in lines if ln.startswith("## ")]
    errors = []
    if not h1 or h1[0] in REQUIRED:
        errors.append("the first level-1 heading must be the project title")
    found = [h for h in h1 if h in REQUIRED]
    for name in REQUIRED:
        if name not in h1:
            errors.append(f"missing section: '# {name}'")
    if not errors and found != REQUIRED:
        errors.append(f"sections out of order: {found}")
    if "Experimentos" in h1:
        start = lines.index("# Experimentos")
        nxt = [i for i, ln in enumerate(lines) if ln.startswith("# ") and i > start]
        block = lines[start:nxt[0] if nxt else None]
        sub = [ln[3:].strip() for ln in block if ln.startswith("## ")]
        for c in CLAIMS:
            if not any(s.startswith(c) for s in sub):
                errors.append(f"Experimentos lacks '## {c} ...'")
    for target in re.findall(r"\]\(([^)#\s]+)(?:#[^)]*)?\)", text):
        if not re.match(r"[a-z]+://", target) and not (path.parent / target).exists():
            errors.append(f"broken relative link: {target}")
    for e in errors:
        print(f"FAIL  {e}")
    if errors:
        return 1
    print(f"OK  {path}: title + {len(REQUIRED)} CTA sections in order, {len(CLAIMS)} claims, "
          f"{len(h2)} subsections, all relative links resolve")
    return 0


if __name__ == "__main__":
    sys.exit(main())
