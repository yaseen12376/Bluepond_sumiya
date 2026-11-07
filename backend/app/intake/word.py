"""Word files (.docx): the reading copy is made by Microsoft Word when it is installed, else by a plain reader.

Word runs in a child process (its own COM apartment), invisible, read-only, macros force-disabled, alerts off, with a
time limit; a Word instance that hangs is ended (only automation instances this app started). A file with a macro
project, or any failure in Word, falls back to the plain reader: paragraphs and tables from word/document.xml, parsed
with defusedxml, laid out by app.intake.render. Neither path runs anything inside the document."""
from __future__ import annotations

import io
import re
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

from app.intake.render import Writer, clip

WORD_TIMEOUT = 150  # seconds for Word to open and export one file
MAX_XML = 60 * 1024 * 1024
W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
_lock = threading.Lock()

# Runs in the child: argv = [src, dst]. wdExportFormatPDF = 17; msoAutomationSecurityForceDisable = 3.
WORKER = r"""
import sys
import pythoncom
import win32com.client
src, dst = sys.argv[1], sys.argv[2]
pythoncom.CoInitialize()
app = win32com.client.DispatchEx("Word.Application")
try:
    app.Visible = False
    app.DisplayAlerts = 0
    try:
        app.AutomationSecurity = 3
    except Exception:
        pass
    doc = app.Documents.Open(FileName=src, ConfirmConversions=False, ReadOnly=True, AddToRecentFiles=False,
                             PasswordDocument="-", Visible=False, NoEncodingDialog=True)
    try:
        doc.ExportAsFixedFormat(OutputFileName=dst, ExportFormat=17, OpenAfterExport=False)
        print("exported", flush=True)
    finally:
        try:
            doc.Close(SaveChanges=0)
        except Exception:  # Word can drop the connection after the export (seen: RPC_E_DISCONNECTED)
            pass
finally:
    try:
        app.Quit(SaveChanges=0)
    except Exception:
        pass
"""


def has_macros(data: bytes) -> bool:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            return any(n.lower().endswith("vbaproject.bin") for n in z.namelist())
    except zipfile.BadZipFile:
        return False


def _automation_words() -> set[int]:
    try:
        import psutil
    except ImportError:
        return set()
    out = set()
    for p in psutil.process_iter(["name", "cmdline"]):
        try:
            if (p.info["name"] or "").lower() == "winword.exe" and "/automation" in " ".join(p.info["cmdline"] or []).lower():
                out.add(p.pid)
        except (psutil.Error, OSError):
            continue
    return out


def _end(pids: set[int]) -> None:
    try:
        import psutil
    except ImportError:
        return
    for pid in pids:
        try:
            psutil.Process(pid).kill()
        except (psutil.Error, OSError):
            pass


def word_pdf(src: Path, dst: Path, timeout: int = WORD_TIMEOUT) -> tuple[bool, str]:
    """(ok, note). Microsoft Word exports `src` to `dst` as PDF."""
    if sys.platform != "win32":
        return False, "Microsoft Word is only used on Windows"
    with _lock:
        before = _automation_words()
        dst.unlink(missing_ok=True)
        t0 = time.monotonic()
        try:
            r = subprocess.run([sys.executable, "-I", "-c", WORKER, str(src.resolve()), str(dst.resolve())],
                               capture_output=True, text=True, timeout=timeout, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            _end(_automation_words() - before)
            return False, f"Word did not finish within {timeout} s"
        except OSError as e:
            return False, f"Word could not be started ({type(e).__name__})"
        time.sleep(0.5)
        _end(_automation_words() - before)  # an instance that did not quit (it never holds the user's own Word)
        if "exported" not in (r.stdout or "") or not _pdf_ok(dst):
            codes = re.findall(r"-\d{9,10}", r.stderr or "")
            return False, "Word could not convert the file" + (f" (error {codes[0]})" if codes else "")
        return True, f"Converted by Microsoft Word in {time.monotonic() - t0:.1f} s" + ("" if r.returncode == 0 else
                                                                                         "; Word closed with an error after the export")


def _pdf_ok(path: Path) -> bool:
    import fitz

    try:
        with fitz.open(path) as d:
            return d.page_count > 0
    except Exception:  # noqa: BLE001  (a truncated or empty export)
        return False


def _text(el) -> str:
    out = []
    for n in el.iter():
        tag = n.tag
        if tag == W + "t" and n.text:
            out.append(n.text)
        elif tag in (W + "tab", W + "ptab"):
            out.append("    ")
        elif tag in (W + "br", W + "cr"):
            out.append("\n")
        elif tag == W + "noBreakHyphen":
            out.append("-")
    return "".join(out)


def _style(p) -> str:
    ppr = p.find(W + "pPr")
    st = ppr.find(W + "pStyle") if ppr is not None else None
    val = (st.get(W + "val") or "").lower() if st is not None else ""
    if val.startswith(("heading", "title")) or val in ("subtitle",):
        return "h"
    if ppr is not None and ppr.find(W + "numPr") is not None:
        return "li"
    return "p"


def blocks(data: bytes) -> list[tuple[str, str]]:
    """(kind, text) in reading order: h heading, p paragraph, li list item, tr table row (cells joined by " | ")."""
    from defusedxml import ElementTree as ET

    with zipfile.ZipFile(io.BytesIO(data)) as z:
        info = z.getinfo("word/document.xml")
        if info.file_size > MAX_XML:
            raise ValueError("word/document.xml is too large")
        root = ET.fromstring(z.read(info))
    body = root.find(W + "body")
    out: list[tuple[str, str]] = []

    def walk(parent) -> None:
        for el in list(parent):
            tag = el.tag
            if tag == W + "p":
                out.append((_style(el), _text(el)))
            elif tag == W + "tbl":
                for tr in el.iter(W + "tr"):
                    cells = [" ".join(_text(tc).split()) for tc in tr.findall(W + "tc")]
                    if any(cells):
                        out.append(("tr", " | ".join(cells)))
                out.append(("p", ""))
            elif tag in (W + "sdt", W + "sdtContent", W + "customXml", W + "smartTag"):
                walk(el)

    if body is not None:
        walk(body)
    return out


def plain_pdf(name: str, data: bytes) -> bytes:
    w = Writer(f"Word document - {clip(name, 100)}")
    for kind, text in blocks(data):
        if kind == "h":
            w.space(0.6)
            w.para(text, bold=True, size=11)
        elif kind == "li":
            w.para("• " + text, indent=10)
        elif kind == "tr":
            w.para(text, size=8.5)
        else:
            w.para(text) if text.strip() else w.space(0.5)
    return w.finish()


def reading_copy(src: Path, dst: Path, name: str, renderer: str = "word") -> dict:
    """Write the reading copy of a Word file to `dst`. Returns how it was made."""
    data = src.read_bytes()
    note = None
    if renderer == "word" and not has_macros(data):
        ok, note = word_pdf(src, dst)
        if ok:
            return {"renderer": "word", "note": note}
    elif renderer == "word":
        note = "The file has a macro project, so Word was not used"
    dst.write_bytes(plain_pdf(name, data))
    return {"renderer": "python", "note": note or "Plain reading copy (Word not used)",
            "fallback": renderer == "word"}
