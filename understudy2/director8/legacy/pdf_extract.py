"""Optional installed PDF parser; no OCR, network, scripts or attachment extraction."""
import json,sys
from pathlib import Path
def extract(path):
    path=Path(path)
    try:
        import pymupdf as fitz
    except ImportError:
        try:
            from pypdf import PdfReader
        except ImportError as e:raise RuntimeError("Install nothing automatically. Select an existing Python with PyMuPDF or pypdf.") from e
        reader=PdfReader(path)
        if reader.is_encrypted:raise ValueError("Encrypted PDF not supported")
        if len(reader.pages)>500:raise ValueError("PDF page limit 500")
        result=[(i+1,p.extract_text() or "") for i,p in enumerate(reader.pages)]
    else:
        with fitz.open(path) as doc:
            if doc.needs_pass:raise ValueError("Encrypted PDF not supported")
            if len(doc)>500:raise ValueError("PDF page limit 500")
            result=[(i+1,p.get_text()) for i,p in enumerate(doc)]
    if sum(len(t) for _,t in result)>2_000_000:raise ValueError("Extracted text exceeds 2M characters")
    return result
if __name__=="__main__":
    sys.stdout.write(json.dumps(extract(sys.argv[1]),ensure_ascii=True))
