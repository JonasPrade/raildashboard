"""Archive of EBA procedure documents (feature-eba-verfahren.md, stage 4).

Notices and decisions are stored as published. Plan documents are split: text
and tables as Markdown per page, figures as JPG, large-format plans as
single-page PDF. Pages a script cannot judge are flagged; an agent looks at
them over MCP. The source PDF of a split file is deleted once all flagged
pages are reviewed.

Portal files are untrusted: names from a ZIP are never used as paths, and the
size of every download and ZIP member is capped.
"""

from __future__ import annotations

import hashlib
import re
import shutil
import tempfile
import uuid
import zipfile
from collections import Counter
from datetime import datetime
from pathlib import Path

import httpx
import pymupdf
from sqlalchemy import func
from sqlalchemy.orm import Session

from dashboard_backend.core.config import settings
from dashboard_backend.models import eba

PORTAL_DOWNLOADS = "https://beteiligung.bund.de/download/"
MAX_DOWNLOAD_BYTES = 5 * 1024**3
MAX_MEMBER_BYTES = 400 * 1024**2
MAX_PAGES = 1500
# Longer edge in points from which a page counts as a plan (A2 is 1684).
PLAN_EDGE = 1300
# Images smaller than this (points) are logos and lines, not figures.
FIGURE_WIDTH, FIGURE_HEIGHT = 150, 100
DPI = 150
JPG_QUALITY = 75
LITTLE_TEXT = 200

_DEFAULT_MEMBER = re.compile(r"erl(ä|ae|a)uterungsbericht", re.I)


class ArchiveError(Exception):
    """A German message for the person or agent."""


def enabled() -> bool:
    return settings.eba_archive_max_gb > 0


def root() -> Path:
    return Path(settings.eba_archive_dir)


def used_bytes(db: Session) -> int:
    return int(db.query(func.coalesce(func.sum(eba.EbaArchiveFile.size_bytes), 0)).scalar())


def check_room(db: Session, more: int = 0) -> None:
    if not enabled():
        raise ArchiveError("Das Archiv ist abgeschaltet (EBA_ARCHIVE_MAX_GB).")
    if used_bytes(db) + more > settings.eba_archive_max_gb * 1024**3:
        raise ArchiveError("Die Obergrenze des Archivs ist erreicht (EBA_ARCHIVE_MAX_GB).")


def is_plan_document(doc: eba.EbaDocument) -> bool:
    return doc.filename.lower().endswith(".zip") or "planunterlagen" in doc.kind.lower()


def is_notice(doc: eba.EbaDocument) -> bool:
    """Notice or decision, stored as published."""
    kind = doc.kind.lower()
    return (
        not is_plan_document(doc)
        and doc.filename.lower().endswith(".pdf")
        and any(word in kind for word in ("bekanntmachung", "beschluss", "plangenehmigung"))
    )


def unique_documents(documents: list[eba.EbaDocument]) -> list[eba.EbaDocument]:
    """The portal lists the same file on the procedure and the participation page."""
    seen: dict[tuple, eba.EbaDocument] = {}
    for doc in sorted(documents, key=lambda d: d.id):
        if doc.missing_since is None:
            seen.setdefault((doc.kind, doc.filename, doc.size_bytes), doc)
    return list(seen.values())


def download(client: httpx.Client, url: str, target: Path) -> None:
    if not url.startswith(PORTAL_DOWNLOADS):
        raise ArchiveError(f"Keine Datei des Portals: {url}")
    size = 0
    with client.stream("GET", url) as response:
        response.raise_for_status()
        with target.open("wb") as out:
            for chunk in response.iter_bytes(1024 * 1024):
                size += len(chunk)
                if size > MAX_DOWNLOAD_BYTES:
                    raise ArchiveError("Die Datei ist größer als 5 GB.")
                out.write(chunk)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _folder_size(folder: Path) -> int:
    return sum(p.stat().st_size for p in folder.rglob("*") if p.is_file())


def _new_folder(procedure: eba.EbaProcedure) -> str:
    return f"{re.sub(r'[^A-Za-z0-9-]', '_', procedure.vorhaben_id)}/{uuid.uuid4().hex}"


def _existing(db: Session, doc: eba.EbaDocument, member: str) -> eba.EbaArchiveFile | None:
    f = eba.EbaArchiveFile
    return db.query(f).filter(f.procedure_id == doc.procedure_id, f.source_url == doc.url, f.member == member).first()


def store_original(db: Session, doc: eba.EbaDocument, source: Path) -> eba.EbaArchiveFile:
    check_room(db, source.stat().st_size)
    folder = _new_folder(doc.procedure)
    (root() / folder).mkdir(parents=True)
    shutil.copyfile(source, root() / folder / "original.pdf")
    row = eba.EbaArchiveFile(
        procedure_id=doc.procedure_id, source_url=doc.url, member="", filename=doc.filename,
        mode=eba.ARCHIVE_ORIGINAL, sha256=_sha256(source), folder=folder, size_bytes=source.stat().st_size,
    )
    db.add(row)
    db.commit()
    return row


# --- splitting ---------------------------------------------------------------


def _figure_boxes(document) -> list[list]:
    """Per page the rectangles of figures; an image on more than three pages is
    decoration (logo, letterhead)."""
    per_page = [page.get_image_info(hashes=True) for page in document]
    pages_with = Counter(d for infos in per_page for d in {i["digest"] for i in infos})
    boxes = []
    for page, infos in zip(document, per_page):
        found = []
        for info in infos:
            box = pymupdf.Rect(info["bbox"]) & page.rect
            if box.width > FIGURE_WIDTH and box.height > FIGURE_HEIGHT and pages_with[info["digest"]] <= 3:
                found.append(box)
        boxes.append(found)
    return boxes


def _text_and_tables(page) -> tuple[str, bool]:
    """Markdown of a page in reading order; ``True`` when a table head has gaps."""
    tables = page.find_tables().tables
    areas = [pymupdf.Rect(t.bbox) for t in tables]
    parts = []
    for x0, y0, x1, y1, text, _no, kind in page.get_text("blocks"):
        middle = pymupdf.Point((x0 + x1) / 2, (y0 + y1) / 2)
        if kind == 0 and text.strip() and not any(middle in area for area in areas):
            parts.append((y0, x0, text.strip()))
    uncertain = False
    for table, area in zip(tables, areas):
        parts.append((area.y0, area.x0, table.to_markdown().strip()))
        uncertain = uncertain or any(not name for name in table.header.names)
    return "\n\n".join(text for _y, _x, text in sorted(parts, key=lambda p: (p[0], p[1]))), uncertain


def _write_plan(document, number: int, target: Path) -> None:
    single = pymupdf.open()
    single.insert_pdf(document, from_page=number, to_page=number)
    single.rewrite_images(dpi_threshold=DPI + 50, dpi_target=DPI, quality=JPG_QUALITY)
    single.save(target, garbage=3, deflate=True)
    single.close()


def split_pdf(source: Path, folder: Path) -> list[dict]:
    """Write figures and plans into ``folder``; returns one dict per page."""
    pages = []
    with pymupdf.open(source) as document:
        if len(document) > MAX_PAGES:
            raise ArchiveError(f"Mehr als {MAX_PAGES} Seiten.")
        boxes = _figure_boxes(document)
        for number, page in enumerate(document):
            page_no = number + 1
            plain = page.get_text().strip()
            if max(page.rect.width, page.rect.height) > PLAN_EDGE:
                _write_plan(document, number, folder / f"p{page_no:04d}-plan.pdf")
                pages.append(
                    {"page_no": page_no, "kind": eba.PAGE_PLAN, "markdown": plain, "flags": ["plan"], "figures": []}
                )
                continue
            markdown, uncertain = _text_and_tables(page)
            figures = []
            for index, box in enumerate(boxes[number], start=1):
                name = f"p{page_no:04d}-{index}.jpg"
                page.get_pixmap(clip=box, dpi=DPI).save(folder / name, jpg_quality=JPG_QUALITY)
                figures.append({"file": name, "caption": ""})
            flags = [
                flag
                for flag, applies in (
                    ("figure", bool(figures)),
                    ("little_text", len(plain) < LITTLE_TEXT),
                    ("table", uncertain),
                )
                if applies
            ]
            pages.append(
                {"page_no": page_no, "kind": eba.PAGE_TEXT, "markdown": markdown, "flags": flags, "figures": figures}
            )
    return pages


def store_split(db: Session, doc: eba.EbaDocument, source: Path, member: str) -> eba.EbaArchiveFile:
    check_room(db)
    folder = _new_folder(doc.procedure)
    path = root() / folder
    path.mkdir(parents=True)
    try:
        pages = split_pdf(source, path)
        needs_review = any(p["flags"] for p in pages)
        if needs_review:
            shutil.copyfile(source, path / "source.pdf")
        size = _folder_size(path) + sum(len(p["markdown"].encode()) for p in pages)
        check_room(db, size)
        row = eba.EbaArchiveFile(
            procedure_id=doc.procedure_id, source_url=doc.url, member=member,
            filename=member.rsplit("/", 1)[-1] or doc.filename, mode=eba.ARCHIVE_SPLIT, sha256=_sha256(source),
            folder=folder, size_bytes=size, page_count=len(pages), has_source=needs_review,
            pages=[eba.EbaArchivePage(**p) for p in pages],
        )
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        shutil.rmtree(path, ignore_errors=True)
        raise
    return row


def _member_name(info: zipfile.ZipInfo) -> str:
    """ZIP names without the UTF-8 flag are read as cp437; most are UTF-8."""
    if not info.flag_bits & 0x800:
        try:
            return info.filename.encode("cp437").decode("utf-8")
        except UnicodeError:
            pass
    return info.filename


def pdf_members(archive: zipfile.ZipFile) -> dict[str, zipfile.ZipInfo]:
    return {
        _member_name(info)[-500:]: info
        for info in archive.infolist()
        if not info.is_dir() and info.filename.lower().endswith(".pdf")
    }


def is_default_member(name: str) -> bool:
    base = name.rsplit("/", 1)[-1]
    return bool(_DEFAULT_MEMBER.search(base)) and "anlage" not in base.lower()


def needs_download(db: Session, doc: eba.EbaDocument, members: list[str] | None) -> bool:
    """Whether reading a plan document again could add anything. A PDF published
    on its own is taken without ``members`` only if it is an explanatory report."""
    if not doc.filename.lower().endswith(".zip"):
        wanted = doc.filename in members if members is not None else is_default_member(doc.filename)
        return wanted and not _existing(db, doc, "")
    if doc.zip_members is None:
        return True
    wanted = members if members is not None else [n for n in doc.zip_members if is_default_member(n)]
    return any(n in doc.zip_members and not _existing(db, doc, n) for n in wanted)


def _extract(archive: zipfile.ZipFile, info: zipfile.ZipInfo, target: Path) -> None:
    size = 0
    with archive.open(info) as source, target.open("wb") as out:
        while chunk := source.read(1024 * 1024):
            size += len(chunk)
            if size > MAX_MEMBER_BYTES:
                raise ArchiveError("Eine Datei im ZIP ist entpackt größer als 400 MB.")
            out.write(chunk)


def store_plan_document(db: Session, doc: eba.EbaDocument, source: Path, members: list[str] | None) -> int:
    """Split the wanted PDFs of a downloaded plan document (ZIP or single PDF);
    without ``members`` the explanatory reports. Returns the number of new files."""
    if not zipfile.is_zipfile(source):
        if _existing(db, doc, ""):
            return 0
        store_split(db, doc, source, "")
        return 1
    stored = 0
    with zipfile.ZipFile(source) as archive, tempfile.TemporaryDirectory() as tmp:
        found = pdf_members(archive)
        doc.zip_members = sorted(found)
        db.commit()
        wanted = members if members is not None else [n for n in found if is_default_member(n)]
        if members is not None:
            wanted = [n for n in wanted if n in found]  # the others are in another ZIP
        elif not wanted:
            raise ArchiveError("Kein Erläuterungsbericht erkannt — Dateien aus zip_members wählen.")
        for name in sorted(wanted):
            if _existing(db, doc, name):
                continue
            target = Path(tmp) / "member.pdf"
            _extract(archive, found[name], target)
            store_split(db, doc, target, name)
            stored += 1
    return stored


# --- review and reading ------------------------------------------------------


def get_page(db: Session, file_id: int, page_no: int) -> eba.EbaArchivePage:
    p = eba.EbaArchivePage
    row = db.query(p).filter(p.file_id == file_id, p.page_no == page_no).first()
    if row is None:
        raise ArchiveError(f"Seite {page_no} der Datei {file_id} gibt es nicht.")
    return row


def render_source_page(page: eba.EbaArchivePage, dpi: int) -> bytes:
    if not page.file.has_source:
        raise ArchiveError("Die Ausgangsdatei ist schon gelöscht, alle auffälligen Seiten sind geprüft.")
    with pymupdf.open(root() / page.file.folder / "source.pdf") as document:
        return document[page.page_no - 1].get_pixmap(dpi=dpi).tobytes("png")


def correct_page(
    db: Session,
    file_id: int,
    page_no: int,
    *,
    markdown: str | None = None,
    captions: dict[int, str] | None = None,
    drop_figures: list[int] | None = None,
) -> eba.EbaArchivePage:
    """Apply a review and mark the page as seen. Figures are numbered from 1 as
    they stand before this call."""
    page = get_page(db, file_id, page_no)
    figures = [dict(f) for f in page.figures]
    numbers = set(captions or {}) | set(drop_figures or [])
    if any(n < 1 or n > len(figures) for n in numbers):
        raise ArchiveError(f"Die Seite hat {len(figures)} Abbildungen.")
    for number, caption in (captions or {}).items():
        figures[number - 1]["caption"] = caption
    folder = root() / page.file.folder
    for number in drop_figures or []:
        (folder / figures[number - 1]["file"]).unlink(missing_ok=True)
    page.figures = [f for i, f in enumerate(figures, start=1) if i not in set(drop_figures or [])]
    if markdown is not None:
        page.markdown = markdown
    page.reviewed_at = datetime.utcnow()
    db.flush()

    file = page.file
    finished = file.has_source and not any(p.flags and p.reviewed_at is None for p in file.pages)
    if finished:
        file.has_source = False
    markdown_bytes = sum(len(p.markdown.encode()) for p in file.pages)
    source_bytes = 0 if finished else _size_of(folder / "source.pdf")
    file.size_bytes = _folder_size(folder) - _size_of(folder / "source.pdf") + source_bytes + markdown_bytes
    db.commit()
    if finished:
        (folder / "source.pdf").unlink(missing_ok=True)
    return page


def _size_of(path: Path) -> int:
    return path.stat().st_size if path.exists() else 0


def delete_file(db: Session, file_id: int) -> None:
    """Remove a stored file, e.g. for personal data. The row stays, so the
    nightly run does not fetch it again."""
    row = db.get(eba.EbaArchiveFile, file_id)
    if row is None or row.mode == eba.ARCHIVE_DELETED:
        raise ArchiveError(f"Die Archivdatei {file_id} gibt es nicht.")
    shutil.rmtree(root() / row.folder, ignore_errors=True)
    row.pages.clear()
    row.mode, row.size_bytes, row.has_source = eba.ARCHIVE_DELETED, 0, False
    db.commit()


def page_markdown(page: eba.EbaArchivePage, figure_prefix: str) -> str:
    parts = [f"<!-- Seite {page.page_no} -->"]
    if page.kind == eba.PAGE_PLAN:
        parts.append(f"[Plan Seite {page.page_no}]({figure_prefix}p{page.page_no:04d}-plan.pdf)")
    parts.append(page.markdown)
    for figure in page.figures:
        caption = figure["caption"] or f"Abbildung auf Seite {page.page_no}"
        parts.append(f"![{caption}]({figure_prefix}{figure['file']})\n\n*{caption}*")
    return "\n\n".join(p for p in parts if p)


def build_download(db: Session, procedure: eba.EbaProcedure, target: Path) -> int:
    """One ZIP with everything archived for a procedure; returns the file count."""
    f = eba.EbaArchiveFile
    files = (
        db.query(f)
        .filter(f.procedure_id == procedure.id, f.mode != eba.ARCHIVE_DELETED)
        .order_by(f.id)
        .all()
    )
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as out:
        for row in files:
            folder = root() / row.folder
            stem = re.sub(r"[^\w.-]", "_", row.filename.rsplit(".", 1)[0])[:80]
            name = f"{row.id}_{stem}"
            if row.mode == eba.ARCHIVE_ORIGINAL:
                out.write(folder / "original.pdf", f"{name}.pdf")
                continue
            out.writestr(f"{name}/text.md", "\n\n".join(page_markdown(p, "") for p in row.pages))
            for item in sorted(folder.iterdir()):
                if item.name != "source.pdf":
                    out.write(item, f"{name}/{item.name}")
    return len(files)
