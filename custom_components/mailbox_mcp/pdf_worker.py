"""Isolated, bounded PDF text extraction (invoked by mail.py)."""
import io
import json
import resource
import sys

resource.setrlimit(resource.RLIMIT_AS, (512 * 1024**2, 512 * 1024**2))
resource.setrlimit(resource.RLIMIT_CPU, (8, 8))
from pypdf import PdfReader


def extract(raw):
    reader = PdfReader(io.BytesIO(raw))
    if reader.is_encrypted:
        return {"status": "encrypted"}
    output = ""
    truncated = False
    for index, page in enumerate(reader.pages):
        if index >= 50:
            truncated = True
            break
        output += (page.extract_text() or "") + "\n"
        if len(output) > 100000:
            truncated = True
            break
    return {"status": "ok" if output.strip() else "no_text",
            "text": output[:100000], "truncated": truncated}


if __name__ == "__main__":
    try:
        print(json.dumps(extract(sys.stdin.buffer.read(5 * 1024**2 + 1))))
    except Exception:
        print(json.dumps({"status": "extraction_failed"}))
