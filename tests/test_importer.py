"""Tests for importer.py: turning EPUB, Word and PDF files into chapter .md files."""
import shutil
from collections import Counter
from pathlib import Path

import pytest

import audiobook
import importer

FIXTURES = Path(__file__).parent / "fixtures"


def imported(tmp_path, name):
    source = tmp_path / name
    shutil.copy(FIXTURES / name, source)
    return importer.import_book(source, log=lambda m: None)


def test_epub_chapters_title_author_and_cover(tmp_path):
    folder, book = imported(tmp_path, "sample.epub")
    assert (book.title, book.author) == ("The Gate", "A. Writer")
    files = sorted(folder.glob("*.md"))
    # The contents page and the short title page are skipped.
    assert [f.name for f in files] == ["01 - Chapter One The Gate.md", "02 - Chapter Two The Road.md"]
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith("# Chapter One: The Gate\n\n“You’re late,” Mara said.")
    assert "said *nothing*." in text and "\n\n---\n\n" in text  # italics and the scene break survive
    assert (folder / "cover.jpg").exists() and not (folder / "cover.png").exists()


def test_word_chapters_split_at_headings(tmp_path):
    folder, book = imported(tmp_path, "sample.docx")
    assert (book.title, book.author) == ("The Gate", "A. Writer")
    files = sorted(folder.glob("*.md"))
    assert len(files) == 2
    text = files[0].read_text(encoding="utf-8")
    assert text.startswith("# Chapter One: The Gate\n\n“You’re late,” *Mara* said.")
    assert text.count("\n\n") == 2  # heading, then two paragraphs


def test_pdf_chapters_without_headers_or_page_numbers(tmp_path):
    folder, book = imported(tmp_path, "sample.pdf")
    files = sorted(folder.glob("*.md"))
    assert len(files) == 4 and book.title == "The Gate"
    text = files[0].read_text(encoding="utf-8")
    assert "THE GATE" not in text
    paragraphs = text.split("\n\n")[1:]
    assert len(paragraphs) == 4 and paragraphs[0].endswith("down to the valley.")


def test_pdf_laid_out_like_a_novel(tmp_path):
    folder, book = imported(tmp_path, "novel.pdf")
    files = sorted(folder.glob("*.md"))
    assert [f.name for f in files] == ["01 - CHAPTER ONE.md", "02 - CHAPTER TWO.md", "03 - CHAPTER THREE.md"]
    paragraphs = files[0].read_text(encoding="utf-8").split("\n\n")[1:]
    assert len(paragraphs) == 12  # indented paragraphs are found again
    assert paragraphs[0].endswith("line of the hills.") and paragraphs[1].startswith("“You’re late,”")
    assert not any("The Arrival" in p for p in paragraphs)  # the running header is gone


def test_imported_folder_works_in_the_app(tmp_path):
    folder, _ = imported(tmp_path, "sample.epub")
    paragraphs = audiobook.md_to_paragraphs((sorted(folder.glob("*.md"))[0]).read_text(encoding="utf-8"))
    assert paragraphs[0] == ("Chapter One: The Gate.", audiobook.TITLE_PAUSE)
    assert any(pause == audiobook.SCENE_PAUSE for _, pause in paragraphs)


def test_importing_twice_never_overwrites(tmp_path):
    first, _ = imported(tmp_path, "sample.docx")
    second, _ = importer.import_book(tmp_path / "sample.docx", log=lambda m: None)
    assert first != second and second.name == "sample chapters (2)"


def test_unknown_format_is_refused(tmp_path):
    (tmp_path / "book.txt").write_text("hello")
    with pytest.raises(ValueError, match="EPUB, Word"):
        importer.import_book(tmp_path / "book.txt")


def test_hyphenated_line_ends_are_joined():
    lines = [[(40, 500, "The rain had not stopped since the morn-"), (40, 486, "ing, and the road was wet.")]]
    assert importer.pdf_paragraphs(lines) == ["The rain had not stopped since the morning, and the road was wet."]


def test_hyphenated_words_keep_their_hyphen_across_lines(tmp_path):
    folder, book = imported(tmp_path, "hyphens.pdf")
    text = next(folder.glob("*.md")).read_text(encoding="utf-8")
    for word in ("third-to-last", "narration", "well-known", "self-aware", "grey-green under", "Anglo-Saxon"):
        assert word in text


def test_broken_or_hyphenated_by_the_rest_of_the_book():
    words = Counter({"narration": 1, "grey-green": 1})
    join = importer.join_broken_word
    assert join("the narr-", "ation slowed", words) == "the narration slowed"
    assert join("the grey-", "green hills", words) == "the grey-green hills"
    assert join("so self-", "ish of him", words) == "so selfish of him"
    assert join("a seventy-", "five year", Counter()) == "a seventy-five year"
    assert join("the long, slow, sing\u00ad", "ing", Counter({"sing-ing": 3})) == "the long, slow, singing"
    assert join("then -", "nothing", words) == "then - nothing"  # a dash, not a broken word


def test_plain_text_chapter_lines():
    chapters = importer.split_on_chapter_lines(["Title page", "Chapter 1", "Text.", "Prologue? no", "Chapter 2: Home",
                                                "More."], "Book")
    assert [t for t, _ in chapters] == ["Book", "Chapter 1", "Chapter 2: Home"]


def test_only_a_pages_first_or_last_line_can_be_a_page_number():
    page = [(72, 700, "He counted the years since"), (72, 686, "1984"), (72, 672, "and found there were too many."),
            (72, 100, "12")]
    text = " ".join(importer.pdf_paragraphs([page]))
    assert "1984" in text and not text.endswith("12")


# ---- EPUB structure and covers

CHAPTER_TEXT = " ".join(["The rain had not stopped since morning and the road was a river."] * 6)


def make_epub(tmp_path, items, spine, cover_meta=None, extra=None, container=None, opf_path="OEBPS/content.opf"):
    """A small EPUB: items are (id, href, media type, properties) and extra maps zip paths to bytes."""
    import zipfile

    manifest = "".join(f'<item id="{i}" href="{h}" media-type="{m}"' + (f' properties="{p}"' if p else "") + "/>"
                       for i, h, m, p in items)
    meta = f'<meta name="cover" content="{cover_meta}"/>' if cover_meta else ""
    opf = (f'<?xml version="1.0"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0"><metadata '
           f'xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:title>Spaces</dc:title>{meta}</metadata>'
           f'<manifest>{manifest}</manifest><spine>' + "".join(f'<itemref idref="{s}"/>' for s in spine) +
           "</spine></package>")
    if container is None:
        container = (f'<?xml version="1.0"?><container xmlns="urn:oasis:names:tc:opendocument:xmlns:container" '
                     f'version="1.0"><rootfiles><rootfile full-path="{opf_path}"/></rootfiles></container>')
    path = tmp_path / "book.epub"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        if container is not False:
            z.writestr("META-INF/container.xml", container)
        z.writestr(opf_path, opf)
        for name, data in (extra or {}).items():
            z.writestr(name, data)
    return path


def chapter(title):
    return f"<html><body><h1>{title}</h1><p>{CHAPTER_TEXT}</p></body></html>"


def image_bytes(fmt, mode="RGB"):
    import io

    from PIL import Image
    out = io.BytesIO()
    Image.new(mode, (40, 60), "red").save(out, fmt)
    return out.getvalue()


def test_epub_hrefs_with_spaces_fragments_and_leading_slash(tmp_path):
    path = make_epub(tmp_path, [("c1", "Text/Chapter%201.xhtml#start", "application/xhtml+xml", ""),
                                ("c2", "/OEBPS/Text/Chapter%202.xhtml", "application/xhtml+xml", ""),
                                ("img", "Images/My%20Cover.jpg", "image/jpeg", "cover-image")],
                     ["c1", "c2"], extra={"OEBPS/Text/Chapter 1.xhtml": chapter("One"),
                                          "OEBPS/Text/Chapter 2.xhtml": chapter("Two"),
                                          "OEBPS/Images/My Cover.jpg": image_bytes("JPEG")})
    folder, book = importer.import_book(path, log=lambda m: None)
    assert [title for title, _ in book.chapters] == ["One", "Two"]
    assert (folder / "cover.jpg").exists()


def test_epub_missing_files_skip_instead_of_failing(tmp_path):
    path = make_epub(tmp_path, [("c1", "c1.xhtml", "application/xhtml+xml", ""),
                                ("gone", "gone.xhtml", "application/xhtml+xml", ""),
                                ("img", "cover.jpg", "image/jpeg", "")],
                     ["c1", "gone"], cover_meta="img", extra={"OEBPS/c1.xhtml": chapter("One")})
    folder, book = importer.import_book(path, log=lambda m: None)
    assert [title for title, _ in book.chapters] == ["One"]
    assert book.cover is None and not list(folder.glob("cover*"))


@pytest.mark.parametrize("container", [False, "<container/>", "<container><rootfiles><rootfile/></rootfiles></container>",
                                       "not xml <"])
def test_epub_broken_structure_says_so(tmp_path, container):
    path = make_epub(tmp_path, [("c1", "c1.xhtml", "application/xhtml+xml", "")], ["c1"], container=container,
                     extra={"OEBPS/c1.xhtml": chapter("One")})
    with pytest.raises(ValueError, match="isn't a valid EPUB"):
        importer.import_book(path, log=lambda m: None)


def test_not_a_zip_says_so(tmp_path):
    path = tmp_path / "book.epub"
    path.write_text("hello")
    with pytest.raises(ValueError, match="isn't a valid EPUB"):
        importer.import_book(path, log=lambda m: None)


@pytest.mark.parametrize("fmt, mime", [("WEBP", "image/webp"), ("GIF", "image/gif"), ("PNG", "image/png")])
def test_epub_covers_become_jpeg(tmp_path, fmt, mime):
    from PIL import Image

    path = make_epub(tmp_path, [("c1", "c1.xhtml", "application/xhtml+xml", ""), ("img", "cover.x", mime, "")],
                     ["c1"], cover_meta="img",
                     extra={"OEBPS/c1.xhtml": chapter("One"), "OEBPS/cover.x": image_bytes(fmt, "P" if fmt == "GIF"
                                                                                           else "RGB")})
    folder, book = importer.import_book(path, log=lambda m: None)
    assert [p.name for p in folder.glob("cover*")] == ["cover.jpg"]
    with Image.open(folder / "cover.jpg") as image:
        assert (image.format, image.mode, image.size) == ("JPEG", "RGB", (40, 60))


def test_epub_svg_cover_is_left_out(tmp_path):
    svg = '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10"><rect width="10" height="10"/></svg>'
    path = make_epub(tmp_path, [("c1", "c1.xhtml", "application/xhtml+xml", ""),
                                ("img", "cover.svg", "image/svg+xml", "cover-image")],
                     ["c1"], extra={"OEBPS/c1.xhtml": chapter("One"), "OEBPS/cover.svg": svg})
    folder, book = importer.import_book(path, log=lambda m: None)
    assert book.cover is None and not list(folder.glob("cover*"))


# ---- Markdown from EPUB and Word

def spoken(markdown):
    return " ".join(text for text, _ in audiobook.md_to_paragraphs(markdown))


def test_epub_italics_keep_spaces_outside_the_asterisks(tmp_path):
    parser = importer._HtmlToMarkdown()
    parser.feed("<p>He was<em> very </em>late, <i>so</i> late.<b> Bold</b>.</p>"
                "<p><em>Two paragraphs</em></p><div><em>start</p><p>end</em></div><p>x</em>y</p>")
    text = parser.markdown()
    assert "He was *very* late, *so* late. **Bold**." in text
    assert "*Two paragraphs*\n\n*start*\n\n*end*\n\nxy" in text  # an end tag with no start adds nothing
    parser = importer._HtmlToMarkdown()
    parser.feed("<p><em>one</em><em> two</em><i>three</i><b>four</b></p>")
    assert parser.markdown() == "*one* *twothree***four**"
    assert spoken(parser.markdown()) == "one twothreefour"
    assert "*" not in spoken(text)


def test_epub_later_headings_get_a_title_pause(tmp_path):
    parser = importer._HtmlToMarkdown()
    parser.feed("<h1>Chapter <span>One</span><h2>inner</h2></h1><p>Text here.</p><h2>The <em>Second</em> Part</h2>"
                "<p>More text.</p>")
    assert parser.headings == ["Chapter One inner", "The Second Part"]
    text = parser.markdown()
    assert text == "Text here.\n\n## The Second Part\n\nMore text."
    pauses = dict(audiobook.md_to_paragraphs(text))
    assert pauses["The Second Part."] == audiobook.TITLE_PAUSE


WORD_NS = ('xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
           'xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"')


def make_docx(tmp_path, body, styles=""):
    import zipfile

    path = tmp_path / "book.docx"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", f"<w:document {WORD_NS}><w:body>{body}</w:body></w:document>")
        if styles:
            z.writestr("word/styles.xml", f"<w:styles {WORD_NS}>{styles}</w:styles>")
    return path


def run(text, italic=False):
    props = "<w:rPr><w:i/></w:rPr>" if italic else ""
    return f'<w:r>{props}<w:t xml:space="preserve">{text}</w:t></w:r>'


def para(*runs, style="", level=None):
    ppr = (f'<w:pStyle w:val="{style}"/>' if style else "") + \
        (f'<w:outlineLvl w:val="{level}"/>' if level is not None else "")
    return f"<w:p>{f'<w:pPr>{ppr}</w:pPr>' if ppr else ''}{''.join(runs)}</w:p>"


LONG = run(" ".join(["The road ran east through the hills past farms long empty."] * 5))


def test_word_text_box_read_once_and_italics_spacing(tmp_path):
    box = "<w:txbxContent>" + para(run("Boxed note.")) + "</w:txbxContent>"
    alternate = (f"<mc:AlternateContent><mc:Choice><w:drawing>{box}</w:drawing></mc:Choice>"
                 f"<mc:Fallback><w:pict>{box}</w:pict></mc:Fallback></mc:AlternateContent>")
    body = para(run("Chapter One"), style="Heading1") + \
        para(run("She was"), run(" very", True), run(" tired"), f"<w:r>{alternate}</w:r>", run(" now.")) + \
        para(run("A "), run("long", True), run(" day", True), run(" ended.")) + para(LONG)
    book = importer.read_docx(make_docx(tmp_path, body))
    (title, text), = book.chapters
    assert title == "Chapter One"
    assert text.count("Boxed note.") == 1
    assert "She was *very* tired now." in text and "A *long day* ended." in text
    assert "*" not in spoken(text)


def test_word_headings_in_any_language(tmp_path):
    styles = ('<w:style w:styleId="Titre1"><w:name w:val="Titre 1"/><w:pPr><w:outlineLvl w:val="0"/></w:pPr></w:style>'
              '<w:style w:styleId="MonTitre"><w:name w:val="Mon titre"/><w:basedOn w:val="Titre1"/></w:style>'
              '<w:style w:styleId="Titre2"><w:name w:val="heading 2"/><w:pPr><w:outlineLvl w:val="1"/></w:pPr>'
              '</w:style><w:style w:styleId="berschrift1"><w:name w:val="heading 1"/></w:style>')
    body = (para(run("Un"), style="Titre1") + para(LONG) + para(run("Deux"), style="MonTitre") + para(LONG) +
            para(run("Section"), style="Titre2") + para(LONG) + para(run("Drei"), style="berschrift1") + para(LONG) +
            para(run("Vier"), level=0) + para(LONG) + para(run("Not a chapter"), style="Titre1", level=2) + para(LONG))
    book = importer.read_docx(make_docx(tmp_path, body, styles))
    assert [title for title, _ in book.chapters] == ["Un", "Deux", "Drei", "Vier"]
    assert "Section" in book.chapters[1][1] and "Not a chapter" in book.chapters[3][1]


# ---- PDF extraction

def pdf_text(tmp_path, name):
    folder, book = imported(tmp_path, name)
    return book, [f.read_text(encoding="utf-8") for f in sorted(folder.glob("*.md"))]


def test_pdf_words_placed_without_spaces(tmp_path):
    book, (text,) = pdf_text(tmp_path, "spaced.pdf")
    assert "“You’re late,” Mara said. The rain had not stopped since morning," in text  # one word at a time
    assert "Kai shrugged and said nothing. He had walked the whole night" in text  # one letter at a time
    assert len(text.split()) < 80


def test_line_pieces_get_a_space_only_where_there_is_a_gap():
    parts = [(0, 20, 10, "Hello"), (23, 50, 10, "there"), (50.5, 55, 10, "!"), (60, 70, 10, " so"), (70, 80, 10, "on")]
    assert importer.join_pieces(parts) == "Hello there! soon"


def test_pdf_two_columns_read_one_after_the_other(tmp_path):
    book, (text,) = pdf_text(tmp_path, "columns.pdf")
    assert text.startswith("# Chapter One: The Gate, told in two columns\n\n")
    left, right = text.index("down to the valley. The road ran east"), text.index("Kai shrugged and said nothing.")
    assert left < right and "over the ditch like a tired man resting on a stick." in text


def test_pdf_alternating_running_headers(tmp_path):
    book, texts = pdf_text(tmp_path, "alternating.pdf")
    assert [t.split("\n")[0] for t in texts] == ["# Chapter One: The Gate", "# Chapter Two: The Road"]
    assert not any("THE GATE" in t or "Chapter 1:" in t or "Chapter 2:" in t for t in texts)


def test_a_running_chapter_header_that_is_also_the_title_starts_the_chapter_once():
    def page(n, header):
        body = [(40, 500 - 14 * i, f"Page {n} line {i}: the road ran east through the hills and far away.")
                for i in range(5)]
        return [(40, 540, header)] + body + [(200, 20, str(n))]

    pages = [page(n, "Chapter 1" if n % 2 else "THE GATE") for n in range(1, 9)]
    paragraphs = importer.pdf_paragraphs(pages)
    assert paragraphs.count("Chapter 1") == 1 and paragraphs[0] == "Chapter 1"
    assert not any("THE GATE" in p for p in paragraphs)


def test_pdf_title_and_author_that_are_not_text(tmp_path):
    from pypdf import PdfReader, PdfWriter
    from pypdf.generic import NameObject, NumberObject, TextStringObject

    writer = PdfWriter(clone_from=PdfReader(str(FIXTURES / "sample.pdf")))
    author = writer._add_object(TextStringObject("A. Writer"))
    writer.add_metadata({"/Title": "x"})
    writer._info.get_object()[NameObject("/Title")] = NumberObject(7)
    writer._info.get_object()[NameObject("/Author")] = author
    path = tmp_path / "odd.pdf"
    with open(path, "wb") as f:
        writer.write(f)
    book = importer.read_pdf(path)
    assert (book.title, book.author) == ("7", "A. Writer")
