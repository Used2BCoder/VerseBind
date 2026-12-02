#!/usr/bin/env python3
"""1.5.1 (Dec 1): the user documents' Word and PDF copies, with narrow margins.

Usage: python3 build_docs.py docs/"START HERE - VerseBind 1.5.md" [more .md files]
       (build.py uses make() for Terminal commands)

For each Markdown file: Word copy with pandoc (the styles of the previous Word copy when there is one, as before),
then the page set to US Letter with narrow margins (0.5 inch on every side, like Word's "Narrow"), then the PDF made
from the Word copy with LibreOffice. Every document gets all three (md, docx, pdf), START HERE included (it had no
Word copy up to 1.5.0).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

NARROW = 720          # twips: 0.5 inch
SECT = ('<w:sectPr><w:pgSz w:w="12240" w:h="15840"/><w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" '
        'w:header="360" w:footer="360" w:gutter="0"/></w:sectPr>' % (NARROW, NARROW, NARROW, NARROW))


def narrow_margins(docx):
    """Set every section of a Word file to Letter with narrow margins (rewrites the file)."""
    tmp = docx + ".tmp"
    with zipfile.ZipFile(docx) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "word/document.xml":
                xml = data.decode("utf-8")
                pgmar = '<w:pgMar w:top="%d" w:right="%d" w:bottom="%d" w:left="%d" w:header="360" ' \
                        'w:footer="360" w:gutter="0"/>' % (NARROW, NARROW, NARROW, NARROW)
                xml = re.sub(r"<w:sectPr\s*/>", SECT, xml)          # pandoc writes an empty one
                if "<w:sectPr" in xml:
                    xml = re.sub(r"<w:pgMar [^>]*/>", pgmar, xml)
                    if "<w:pgMar" not in xml:
                        xml = re.sub(r"(<w:sectPr[^>]*>)", r"\1" + pgmar, xml)
                else:
                    xml = xml.replace("</w:body>", SECT + "</w:body>")
                data = xml.encode("utf-8")
            zout.writestr(item, data)
    os.replace(tmp, docx)


def make(md, reference=None):
    """md -> docx (narrow margins) -> pdf, next to the md. Returns (docx, pdf or None)."""
    folder = os.path.dirname(os.path.abspath(md))
    stem = os.path.splitext(os.path.basename(md))[0]
    docx = os.path.join(folder, stem + ".docx")
    pdf = os.path.join(folder, stem + ".pdf")
    if reference is None and os.path.exists(docx):
        reference = docx + ".ref"
        shutil.copy(docx, reference)
    cmd = ["pandoc", md, "-o", docx]
    if reference and os.path.exists(reference):
        cmd += ["--reference-doc", reference]
    subprocess.run(cmd, check=True)
    if reference and reference.endswith(".ref"):
        os.remove(reference)
    narrow_margins(docx)
    if not shutil.which("soffice"):
        return docx, None
    with tempfile.TemporaryDirectory() as prof:
        subprocess.run(["soffice", "-env:UserInstallation=file://" + prof, "--headless", "--convert-to", "pdf",
                        "--outdir", folder, docx], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return docx, pdf


if __name__ == "__main__":
    for path in sys.argv[1:]:
        ref = None
        if os.path.basename(path).startswith("START HERE"):
            # START HERE had no Word copy: borrow the styles of another user document
            ref = os.path.join(os.path.dirname(os.path.abspath(path)), "Hardware setup by hand.docx")
        print("made", *make(path, ref))
