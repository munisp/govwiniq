"""Offline solicitation extraction. Review every page before entering a pursuit."""

import sys, re, subprocess, shutil


def requirements(page, txt):
    for line in txt.splitlines():
        if re.search(
            r"\b(shall|must|required|submit|provide|demonstrate|describe|evaluation|deadline|criteria|factor)\b",
            line,
            re.I,
        ):
            yield f"[p.{page}] {line.strip()}"


def extract(path):
    import fitz

    with fitz.open(path) as doc:
        for i, page in enumerate(doc, 1):
            text = page.get_text(sort=True)
            if len(text.strip()) < 40:
                if not shutil.which("tesseract"):
                    raise RuntimeError(f"Install tesseract to read page {i}")
                text = subprocess.run(
                    ["tesseract", "stdin", "stdout", "-l", "eng"],
                    input=page.get_pixmap(dpi=200).tobytes("png"),
                    stdout=subprocess.PIPE,
                    check=True,
                    timeout=90,
                ).stdout.decode()
            yield from requirements(i, text)


if __name__ == "__main__":
    print("\n".join(extract(sys.argv[1])))
