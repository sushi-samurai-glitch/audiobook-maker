"""Import an EPUB, Word (.docx) or PDF file as a folder of chapter .md files the app can read.

EPUB and Word are read with the standard library only. PDF needs pypdf (uv pip install pypdf)."""
import io
import math
import posixpath
import re
import unicodedata
import zipfile
from collections import Counter
from itertools import pairwise
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree

import desktop

FORMATS = {".epub": "EPUB", ".docx": "Word", ".pdf": "PDF"}
# A line that starts a chapter in plain text (PDF, or Word without heading styles).
CHAPTER_LINE = re.compile(r"^\s*(chapter|part|book|prologue|epilogue|interlude|afterword|foreword|introduction)\b"
                          r"[\w\s.:,'’—–-]{0,70}$", re.I)
MIN_CHAPTER_WORDS = 40  # shorter sections (title page, copyright, contents) are skipped


class Book:
    def __init__(self, title="", author="", chapters=None, cover=None):
        self.title, self.author = title, author
        self.chapters = chapters or []  # [(title, markdown body)]
        self.cover = cover  # (file extension, bytes) or None; EPUB covers are always (".jpg", JPEG bytes)


def import_book(path, log=print):
    """Convert path and write the chapters next to it in a new folder "<name> chapters".

    Returns (folder, book). The folder never overwrites an existing one."""
    path = Path(path)
    kind = path.suffix.lower()
    if kind not in FORMATS:
        raise ValueError(f"Can't import {path.suffix} files. Choose an EPUB, Word (.docx) or PDF file.")
    book = {".epub": read_epub, ".docx": read_docx, ".pdf": read_pdf}[kind](path)
    book.chapters = [(title, body) for title, body in book.chapters if len(body.split()) >= MIN_CHAPTER_WORDS]
    if not book.chapters:
        raise ValueError(f"Couldn't find any chapter text in {path.name}.")
    folder = path.with_name(f"{path.stem} chapters")
    n = 2
    while folder.exists():
        folder = path.with_name(f"{path.stem} chapters ({n})")
        n += 1
    folder.mkdir()
    width = max(2, len(str(len(book.chapters))))
    for i, (title, body) in enumerate(book.chapters, 1):
        name = re.sub(r'[\\/:*?"<>|]+', "", title).strip().rstrip(".")[:60] or "Chapter"
        (folder / f"{i:0{width}d} - {name}.md").write_text(f"# {title}\n\n{body.strip()}\n", encoding="utf-8")
    if book.cover:
        ext, data = book.cover
        (folder / f"cover{ext}").write_bytes(data)
    log(f"Imported {len(book.chapters)} chapters from {path.name} into {folder.name}")
    return folder, book


def tidy(text):
    """Collapse runs of spaces and blank lines, and remove spaces before line ends."""
    text = re.sub(r"[ \t ]+", " ", text)
    text = re.sub(r" *\n *", "\n", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def split_on_chapter_lines(paragraphs, fallback_title):
    """[(title, body)] from a list of paragraphs, starting a new chapter at each CHAPTER_LINE paragraph."""
    chapters, title, body = [], None, []
    for para in paragraphs:
        if CHAPTER_LINE.match(para) and len(para) < 80:
            if body or title:
                chapters.append((title or fallback_title, "\n\n".join(body)))
            title, body = para.strip(), []
        else:
            body.append(para)
    if body:
        chapters.append((title or fallback_title, "\n\n".join(body)))
    return chapters


# ---- EPUB

class _HtmlToMarkdown(HTMLParser):
    """Paragraphs, headings, italics, bold and scene breaks from one EPUB chapter's XHTML."""

    BLOCKS = {"p", "div", "li", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6", "section", "tr"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out, self.headings, self.skip = [], [], 0
        self.heading = None  # where the open heading's text starts in out
        self.heading_depth = 0  # headings inside headings (<h1><h2>…</h2></h1>) end with the outer one
        self.emphasis = []  # [(marker, where its text starts in out)] for open <em>/<strong>

    def handle_starttag(self, tag, attrs):
        if tag in ("script", "style", "head", "title"):
            self.skip += 1
        elif tag in self.BLOCKS:
            self.out.append("\n\n")
            if tag[0] == "h" and tag[1:].isdigit():
                self.heading_depth += 1
                if self.heading is None:
                    self.heading = len(self.out)
        elif tag == "br":
            self.out.append("\n")
        elif tag == "hr":
            self.out.append("\n\n---\n\n")
        elif tag in ("em", "i"):
            self.emphasis.append(("*", len(self.out)))
        elif tag in ("strong", "b"):
            self.emphasis.append(("**", len(self.out)))

    def handle_endtag(self, tag):
        if tag in ("script", "style", "head", "title"):
            self.skip = max(0, self.skip - 1)
        elif tag in self.BLOCKS:
            if tag[0] == "h" and tag[1:].isdigit() and self.heading is not None:
                self.heading_depth = max(0, self.heading_depth - 1)
                if not self.heading_depth:
                    self.end_heading()
            self.out.append("\n\n")
        elif tag in ("em", "i"):
            self.end_emphasis("*")
        elif tag in ("strong", "b"):
            self.end_emphasis("**")

    def end_heading(self):
        self.emphasis = [(m, i) for m, i in self.emphasis if i < self.heading]
        text = " ".join("".join(self.out[self.heading:]).replace("*", "").split())
        del self.out[self.heading:]
        if text:
            self.headings.append(text)
            if len(self.headings) > 1:  # later headings stay in the text as section titles, with a title's pause
                self.out.append(f"\n\n## {text}\n\n")
        self.heading = None

    def end_emphasis(self, marker):
        """Wrap the text since the matching start tag in marker, with spaces kept outside: "<em> so</em>" is " *so*",
        since audiobook.py only removes "*so*" (a "* so*" would be read with its asterisks)."""
        if not self.emphasis or self.emphasis[-1][0] != marker:
            return  # an end tag without its start tag
        start = self.emphasis.pop()[1]
        text = "".join(self.out[start:])
        del self.out[start:]
        # Each line on its own, so emphasis running over a paragraph break doesn't leave a lone * at either end.
        pieces = re.split(r"(\s*\n\s*)", text)
        for i in range(0, len(pieces), 2):
            piece = pieces[i]
            if piece.strip():
                lead, trail = piece[:len(piece) - len(piece.lstrip())], piece[len(piece.rstrip()):]
                opening = marker
                before = self.out[-1] if self.out and i == 0 else ""
                if not lead and before.endswith(marker) and not before.endswith(marker + "*"):
                    # Straight after the same emphasis ("<em>a</em><em>b</em>"): one "*ab*", as "*a**b*" reads as bold.
                    self.out[-1], opening = before[:-len(marker)], ""
                pieces[i] = f"{lead}{opening}{piece.strip()}{marker}{trail}"
        self.out.append("".join(pieces))

    def handle_data(self, data):
        if not self.skip:
            self.out.append(data.replace("\n", " "))

    def markdown(self):
        return tidy("".join(self.out))  # (empty emphasis is never written, see end_emphasis)


def epub_path(base, href):
    """The zip entry an EPUB href points to. hrefs are URLs: "Chapter%201.xhtml#start" is the file "Chapter 1.xhtml",
    and one starting with / is from the top of the book, not from the folder of the package (.opf) file."""
    href = unquote((href or "").split("#", 1)[0])
    path = href.lstrip("/") if href.startswith("/") else posixpath.join(base, href)
    return posixpath.normpath(path)


def cover_jpeg(data):
    """An EPUB's cover image as JPEG bytes no bigger than book_settings.COVER_MAX, or None if Pillow can't read it.

    The .m4b build copies the cover in as it is, which only works for JPEG and PNG, so a WebP or GIF cover is
    converted here; an SVG cover (a drawing, not a picture) can't be read and is left out."""
    from PIL import Image, ImageOps

    from book_settings import COVER_MAX
    try:
        with Image.open(io.BytesIO(data)) as image:
            image = ImageOps.exif_transpose(image).convert("RGB")
    except Exception:
        return None
    image.thumbnail((COVER_MAX, COVER_MAX))
    out = io.BytesIO()
    image.save(out, "JPEG", quality=90)
    return out.getvalue()


def read_epub(path):
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise ValueError(f"{path.name} isn't a valid EPUB file (it can't be opened as one).") from None
    with z:
        names = set(z.namelist())
        try:
            container = ElementTree.fromstring(z.read("META-INF/container.xml"))
            opf_path = next((e.get("full-path") for e in container.iter() if e.tag.endswith("rootfile")), None)
            if not opf_path:
                raise ValueError("its container.xml names no book inside it")
            opf_path = unquote(opf_path).lstrip("/")
            opf = ElementTree.fromstring(z.read(opf_path))
        except KeyError as e:
            raise ValueError(f"{path.name} isn't a valid EPUB file: {e.args[0]} is missing.") from None
        except ElementTree.ParseError as e:
            raise ValueError(f"{path.name} isn't a valid EPUB file: its book information can't be read ({e}).") \
                from None
        except ValueError as e:
            raise ValueError(f"{path.name} isn't a valid EPUB file: {e}.") from None
        base = posixpath.dirname(opf_path)

        def meta(name):
            element = next((e for e in opf.iter() if e.tag.endswith("}" + name)), None)
            return (element.text or "").strip() if element is not None else ""

        manifest = {e.get("id"): e for e in opf.iter() if e.tag.endswith("item")}
        spine = [e.get("idref") for e in opf.iter() if e.tag.endswith("itemref") and e.get("linear") != "no"]
        chapters = []
        for idref in spine:
            item = manifest.get(idref)
            if item is None or "html" not in (item.get("media-type") or ""):
                continue
            if "nav" in (item.get("properties") or ""):
                continue  # the table of contents
            file = epub_path(base, item.get("href"))
            if file not in names:
                continue  # listed but not in the book; the other chapters can still be read
            parser = _HtmlToMarkdown()
            parser.feed(z.read(file).decode("utf-8", "replace"))
            body = parser.markdown()
            title = parser.headings[0] if parser.headings else f"Chapter {len(chapters) + 1}"
            chapters.append((title, body))

        cover = None
        cover_id = next((e.get("content") for e in opf.iter() if e.tag.endswith("meta") and e.get("name") == "cover"), None)
        cover_item = manifest.get(cover_id)  # (an Element without children is falsy, so no "or" here)
        if cover_item is None or not (cover_item.get("media-type") or "").startswith("image/"):
            cover_item = next((e for e in manifest.values() if "cover-image" in (e.get("properties") or "")), None)
        if cover_item is not None and (cover_item.get("media-type") or "").startswith("image/"):
            file = epub_path(base, cover_item.get("href"))
            if file in names:  # a missing or unreadable cover leaves the book without one; the import goes on
                data = cover_jpeg(z.read(file))
                cover = (".jpg", data) if data else None
    return Book(meta("title") or path.stem, meta("creator"), chapters, cover)


# ---- Word

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
MC_FALLBACK = "{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback"
HEADING_STYLES = ("title", "heading 1", "heading1")  # style names (Word keeps them in English in any language)


def docx_paragraphs(element):
    """Every <w:p> in reading order, text boxes included once: Word saves a second, older copy of each text box as a
    "fallback", which is skipped."""
    for child in element:
        if child.tag == MC_FALLBACK:
            continue
        if child.tag == W + "p":
            yield child
        yield from docx_paragraphs(child)


def own_runs(paragraph):
    """The paragraph's own <w:r> runs (in links and tracked insertions too), not those of a paragraph inside it,
    like a text box's, which is read as a paragraph of its own."""
    for child in paragraph:
        if child.tag == W + "r":
            yield child
        elif child.tag not in (W + "p", MC_FALLBACK, W + "txbxContent"):
            yield from own_runs(child)


def heading_styles(styles):
    """Style ids of the chapter heading styles: Title and Heading 1 by name, or any style at outline level 1, whatever
    the style is called ("Titre1", "Überschrift1"). Styles based on one of them count too."""
    if styles is None:
        return set()
    info = {}  # id: (name, outline level or None, based on)
    for style in styles.iter(W + "style"):
        name, level, based = style.find(W + "name"), style.find(f"{W}pPr/{W}outlineLvl"), style.find(W + "basedOn")
        info[style.get(W + "styleId")] = ((name.get(W + "val") or "").lower() if name is not None else "",
                                          level.get(W + "val") if level is not None else None,
                                          based.get(W + "val") if based is not None else None)

    def heading(style_id, seen=()):
        if style_id not in info or style_id in seen:
            return False
        name, level, based = info[style_id]
        if name in HEADING_STYLES or level == "0":
            return True
        return level is None and heading(based, (*seen, style_id))

    return {style_id for style_id in info if heading(style_id)}


def read_docx(path):
    with zipfile.ZipFile(path) as z:
        document = ElementTree.fromstring(z.read("word/document.xml"))
        names = z.namelist()
        core = ElementTree.fromstring(z.read("docProps/core.xml")) if "docProps/core.xml" in names else None
        styles = ElementTree.fromstring(z.read("word/styles.xml")) if "word/styles.xml" in names else None
    headings = heading_styles(styles)
    paragraphs, headed = [], False  # [(text, is_heading)]
    for p in docx_paragraphs(document):
        style_id = p.find(f"{W}pPr/{W}pStyle")
        style_id = style_id.get(W + "val") if style_id is not None else ""
        style, level = style_id.lower(), p.find(f"{W}pPr/{W}outlineLvl")
        runs = []  # [text, italic], neighbouring runs of the same kind joined, so "*a**b*" is never made
        for run in own_runs(p):
            text = "".join((t.text or "") if t.tag == W + "t" else "\n" if t.tag == W + "br" and
                           t.get(W + "type") != "page" else "\t" if t.tag == W + "tab" else ""
                           for t in run)
            if not text:
                continue
            props = run.find(W + "rPr")
            italic = props is not None and props.find(W + "i") is not None and \
                props.find(W + "i").get(W + "val") not in ("0", "false")
            if runs and runs[-1][1] == italic:
                runs[-1][0] += text
            else:
                runs.append([text, italic])
        parts = []
        for text, italic in runs:
            if italic and text.strip():  # spaces stay outside the asterisks: " so " is " *so* ", not "*so*"
                text = f"{text[:len(text) - len(text.lstrip())]}*{text.strip()}*{text[len(text.rstrip()):]}"
            parts.append(text)
        text = tidy("".join(parts))
        if not text:
            continue
        if level is not None:  # set on the paragraph itself, it wins over the style
            heading = level.get(W + "val") == "0"
        else:
            heading = style_id in headings or style in ("title", "heading1", "heading 1") or style.startswith("heading1")
        headed |= heading
        paragraphs.append((text, heading))

    title = author = ""
    if core is not None:
        for e in core.iter():
            if e.tag.endswith("}title") and e.text:
                title = e.text.strip()
            elif e.tag.endswith("}creator") and e.text:
                author = e.text.strip()
    if headed:
        chapters, current, body = [], None, []
        for text, heading in paragraphs:
            if heading:
                if current or body:
                    chapters.append((current or path.stem, "\n\n".join(body)))
                current, body = text, []
            else:
                body.append(text)
        if body:
            chapters.append((current or path.stem, "\n\n".join(body)))
    else:
        chapters = split_on_chapter_lines([text for text, _ in paragraphs], path.stem)
    return Book(title or path.stem, author, chapters)


# ---- PDF

def text_width(font, text, size):
    """How wide text is on the page, from the font's own character widths when pypdf can read them."""
    widths = getattr(font, "character_widths", None) or {}
    # A character the font gives no width for (often curly quotes) counts as narrow if it is punctuation.
    return sum(widths.get(ch) or (300 if unicodedata.category(ch)[0] == "P" else 500) for ch in text) / 1000 * size


def pdf_font(font_dict, fonts):
    """pypdf's Font for a font dictionary (cached in fonts), or None when this pypdf can't give one."""
    key = id(font_dict)
    if key not in fonts:
        try:
            from pypdf.generic._font import Font
            fonts[key] = Font.from_font_resource(font_dict)
        except Exception:
            fonts[key] = None
    return fonts[key]


def join_pieces(parts):
    """One line's text from its pieces [(x, end, size, text)], left to right. Pieces placed apart with no space
    character between them (PDFs that position each word) get a space; pieces that touch (a word split into
    letters, or kerned parts) are joined without one."""
    text, previous_end = "", None
    for x, end, size, piece in parts:
        if text and previous_end is not None and not text.endswith(" ") and not piece.startswith(" ") and \
                x - previous_end > size * 0.15:
            text += " "
        text += piece
        previous_end = end
    return text


def column_gutter(pieces, left, right):
    """The x of the space between two columns of text, or None for a page in one column.

    A gutter is a line down the middle part of the page that the text of almost no row crosses, with at least five
    rows of text wholly on each side of it. Words of a row less than a space apart count as one stretch of text, so
    the gaps between words never look like a gutter."""
    rows = {}
    for y, x, end, size, _ in pieces:
        rows.setdefault(round(y), []).append((x, end, size))
    stretches = []  # [(row, start, end)]
    for row, parts in rows.items():
        parts.sort()
        start, stop, size = parts[0]
        for x, end, size_ in parts[1:]:
            if x - stop > max(size, size_):
                stretches.append((row, start, stop))
                start = x
            stop = max(stop, end)
        stretches.append((row, start, stop))
    if len(rows) < 10:
        return None
    for step in range(30, 71):
        g = left + (right - left) * step / 100
        crossing = {r for r, a, b in stretches if a < g < b}
        on_left = {r for r, a, b in stretches if b <= g} - crossing
        on_right = {r for r, a, b in stretches if a >= g} - crossing
        if len(crossing) <= len(rows) * 0.1 and len(on_left) >= 5 and len(on_right) >= 5:
            return g
    return None


def page_lines(page):
    """[(x, y, text)] for each line on a PDF page in reading order, from the text's positions on the page.

    A page set in two columns is read down the left column, then down the right one."""
    pieces, fonts = [], {}

    def visit(text, cm, tm, font, size):
        text = text.replace("\n", " ")
        if text.strip():
            # Position in page space: the text matrix, moved by the current transformation matrix.
            x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
            y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
            size *= math.hypot(tm[0], tm[1]) * math.hypot(cm[0], cm[1]) or 1
            # Spaces at the ends are left for join_pieces to decide on.
            lead = len(text) - len(text.lstrip())
            x += text_width(pdf_font(font, fonts), text[:lead], size) if lead else 0
            text = text.strip()
            pieces.append((round(y, 1), x, x + text_width(pdf_font(font, fonts), text, size), size or 10, text))

    page.extract_text(visitor_text=visit)
    if not pieces:
        return []
    gutter = column_gutter(pieces, min(p[1] for p in pieces), max(p[2] for p in pieces))
    if gutter is None:
        return rows_to_lines(pieces)
    left = [p for p in pieces if p[2] <= gutter]
    # The right column moved over to the left one's edge, so its lines don't all look indented.
    def edge(side):  # a column's usual left edge
        return Counter(round(x) for _, x, _, _, _ in side).most_common(1)[0][0]

    shift = edge([p for p in pieces if p[1] >= gutter]) - edge(left)
    right = [(y, x - shift, end - shift, size, text) for y, x, end, size, text in pieces if x >= gutter]
    across = [p for p in pieces if p[1] < gutter < p[2]]  # a title over both columns, or a footer under them
    top = max(p[0] for p in left + right)
    return (rows_to_lines([p for p in across if p[0] > top]) + rows_to_lines(left) + rows_to_lines(right) +
            rows_to_lines([p for p in across if p[0] <= top]))


def rows_to_lines(pieces):
    """[(x, y, text)] lines, top to bottom, from pieces [(y, x, end, size, text)] grouped by their height."""
    rows = {}
    for y, x, end, size, text in pieces:
        row = next((key for key in rows if abs(key - y) < 2), y)
        rows.setdefault(row, []).append((x, end, size, text))
    lines = []
    for y in sorted(rows, reverse=True):
        parts = sorted(rows[y])
        text = join_pieces(parts).strip()
        if text:
            lines.append((parts[0][0], y, text))
    return lines


WORD = re.compile(r"[^\W\d_](?:[\w’']*[^\W\d_])?(?:-[^\W\d_](?:[\w’']*[^\W\d_])?)*")
# The first part of a compound that keeps its hyphen at a line end when the book doesn't show either way:
# "self-" "aware" is "self-aware". Only parts that seldom start a longer word, as "far-" "ther" would.
HYPHEN_PREFIXES = {"self", "well", "half", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty",
                   "ninety"}


def join_broken_word(head, tail, words):
    """Join a line ending in a hyphen to the next line.

    A word broken only to fit the line ("narr-" "ation") loses its hyphen, but a word that has its own hyphen
    ("third-to-" "last", "well-" "known") keeps it. The book's other words decide when they can: a word seen
    whole elsewhere is joined, one seen hyphenated keeps the hyphen. words counts the book's words, lowercased."""
    soft = head.endswith("\u00ad")
    stem = head[:-1]
    before = re.search(r"[\w’'-]*$", stem).group()
    after = WORD.match(tail)
    if not before[-1:].isalpha() or not after:
        return f"{head} {tail}"  # a dash, or a line starting with something other than a word
    first = after.group().split("-")[0]
    whole, hyphened = (before + first).lower(), f"{before}-{first}".lower()
    if soft:
        keep = False
    elif "-" in before or first[0].isupper():
        keep = True  # third-to-last, Anglo-Saxon, mid-July
    elif words[whole] != words[hyphened]:
        keep = words[hyphened] > words[whole]
    else:
        keep = before.lower() in HYPHEN_PREFIXES and len(first) >= 4  # but self-ish is selfish
    return stem + ("-" if keep else "") + tail


def running_headers(pages):
    """Running headers and footers: ({text}, {chapter-like text: first page it is on}).

    The first set holds short lines that are the first or last line of at least half the pages, or of half the
    even or half the odd pages, since books often put the title over left pages and the chapter over right ones.
    The second holds edge lines that look like chapter titles ("Chapter 3") on the edge of at least two pages of the
    same side, with the page of the one appearance that may start the chapter (-1 for none)."""
    if len(pages) < 4:
        return set(), {}
    edges = [{t for _, _, t in page[:1] + page[-1:] if len(t) < 80} for page in pages]
    repeated, chapter_headers = set(), {}
    for side in (edges, edges[0::2], edges[1::2]):
        counts = Counter(t for page in side for t in page)
        least = 2 if side is edges else 3  # (a side of a short book has few pages, so needs three to be sure)
        for t, n in counts.items():
            if CHAPTER_LINE.match(t):
                if n >= 2:
                    chapter_headers[t] = 0
            elif n >= max(least, len(side) * 0.5):
                repeated.add(t)
    titles = [{t for _, _, t in page if CHAPTER_LINE.match(t) and len(t) < 80} - set(chapter_headers) for page in pages]
    for t in chapter_headers:
        first = next(i for i, page in enumerate(edges) if t in page)
        # The chapter's own title on the same page or just before ("Chapter Two: The Road" before the header
        # "Chapter 2"): every header goes. Otherwise the first one may be the chapter's title and is kept.
        chapter_headers[t] = -1 if any(titles[max(0, first - 2):first + 1]) else first
    return repeated, chapter_headers


def pdf_paragraphs(pages):
    """Rejoin a PDF's lines into paragraphs. pages is a list of [(x, y, text)] lines per page.

    Page numbers and running headers or footers are dropped, hyphenation at line ends is undone, and a new
    paragraph starts at a bigger gap between lines, an indented line, or after a short line ending a sentence."""
    repeated, chapter_headers = running_headers(pages)
    gaps, lefts, widths = [], [], []
    for page in pages:
        for (x1, y1, t1), (x2, y2, t2) in pairwise(page):
            gaps.append(round(y1 - y2, 1))
        lefts += [round(x) for x, _, _ in page]
        widths += [len(t) for _, _, t in page]
    spacing = Counter(gaps).most_common(1)[0][0] if gaps else 0  # the usual distance between two lines
    margin = Counter(lefts).most_common(1)[0][0] if lefts else 0  # the usual left edge
    full = sorted(widths)[int(len(widths) * 0.8)] if widths else 80
    # Every word of the book that is not cut at a line end, to tell broken words from hyphenated ones.
    words = Counter(w.lower() for page in pages for _, _, t in page
                    for w in WORD.findall(re.sub(r"[\w’'-]*[-\u00ad]$", "", t)))
    paragraphs, current = [], ""

    def end():
        nonlocal current
        if current:
            paragraphs.append(current)
        current = ""

    for number, page in enumerate(pages):
        previous_y = None
        for n, (x, y, text) in enumerate(page):
            # A page number is the first or last line of its page; elsewhere a line that is only "I" or "1984"
            # is part of the text.
            edge = n in (0, len(page) - 1)
            if (edge and re.fullmatch(r"(page\s*)?\d{1,4}|[ivxlc]{1,6}", text, re.I)) or text in repeated:
                continue
            if edge and chapter_headers.get(text, number) < number:
                continue  # "Chapter 3" over every other page of chapter 3: only its first one starts the chapter
            gap = previous_y - y if previous_y is not None else 0
            previous_y = y
            if spacing and gap > spacing * 1.4 or x > margin + 6:
                end()  # a blank line's worth of space, or an indent
            if CHAPTER_LINE.match(text):
                end()
                paragraphs.append(text)
                continue
            if current.endswith(("-", "\u00ad")):
                current = join_broken_word(current, text, words)
            else:
                current = f"{current} {text}".strip()
            if re.search(r"[.!?”\"’]$", text) and len(text) < full * 0.85:
                end()  # a short last line of a paragraph
    end()
    return [tidy(p) for p in paragraphs]


def read_pdf(path):
    try:
        from pypdf import PdfReader
    except ImportError:
        raise ValueError(f"Importing PDFs needs pypdf. {desktop.install_hint('pypdf')}") from None
    reader = PdfReader(str(path))
    pages = [page_lines(page) for page in reader.pages]
    if not any(pages):
        raise ValueError(f"{path.name} has no text to read. It may be scanned pages, which need OCR first.")
    try:
        info = reader.metadata or {}
    except Exception:
        info = {}  # a damaged information dictionary only loses the title and author

    def field(name):
        value = info.get(name)
        if hasattr(value, "get_object"):
            value = value.get_object()
        return str(value).strip() if isinstance(value, (str, int, float)) else ""

    chapters = split_on_chapter_lines(pdf_paragraphs(pages), path.stem)
    return Book(field("/Title") or path.stem, field("/Author"), chapters)
