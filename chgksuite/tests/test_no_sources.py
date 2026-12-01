import argparse
import re
from copy import deepcopy
from pathlib import Path

import pytest
from docx import Document
from docx.text.paragraph import Paragraph
from pypdf import PdfReader

from chgksuite.cli import ArgparseBuilder
from chgksuite.common import DefaultArgs, DummyLogger
from chgksuite.composer.composer_common import make_filename
from chgksuite.composer.docx import DocxExporter
from chgksuite.composer.typst import TypstExporter

RESOURCES = Path(__file__).parents[1] / "chgksuite" / "resources"
QUESTION = {
    "question": "Вопрос со ссылкой https://example.com/question.",
    "answer": "Ответ.",
    "zachet": "Зачёт.",
    "nezachet": "Незачёт.",
    "comment": "Комментарий со ссылкой https://example.com/comment.",
    "source": "https://example.com/source-only",
    "author": "Автор.",
}


def options(**kwargs):
    return DefaultArgs(
        docx_template=str(RESOURCES / "template.docx"),
        regexes_file=str(RESOURCES / "regexes_ru.json"),
        optimize_size="off",
        spoilers="off",
        **kwargs,
    )


@pytest.mark.parametrize("nosources", [None, False, True])
@pytest.mark.parametrize("add_ts", ["off", "on"])
@pytest.mark.parametrize(
    "ext,suffix",
    [
        ("docx", ""),
        ("docx", "_screen"),
        ("docx", "_screen_versions_spoilers"),
        ("typ", ""),
        ("typ", "_mobile"),
        ("4s", ""),
        ("md", ""),
        ("dbg", ""),
    ],
)
def test_export_filename(nosources, add_ts, ext, suffix):
    args = DefaultArgs(add_ts=add_ts)
    if nosources is not None:
        args.nosources = nosources
    name = "packet_1" + suffix
    if nosources and ext in ("docx", "typ"):
        name += "_no_sources"
    pattern = re.escape(name)
    if add_ts == "on":
        pattern += r"_\d{8}T\d{4}"
    pattern += re.escape("." + ext)
    assert re.fullmatch(pattern, make_filename("packet_1.si4s", ext, args, suffix))


@pytest.mark.parametrize("nosources", [False, True])
@pytest.mark.parametrize("screen_mode", ["off", "add_versions_columns"])
@pytest.mark.parametrize("source_list", [False, True])
def test_docx_sources(tmp_path, nosources, screen_mode, source_list):
    question = deepcopy(QUESTION)
    if source_list:
        question["source"] = [QUESTION["source"], "Второй источник."]
    original = deepcopy(question)
    path = tmp_path / "packet.docx"
    DocxExporter(
        [["Question", question]],
        options(nosources=nosources, screen_mode=screen_mode, comment_first=True),
        {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path)},
        logger=DummyLogger(),
    ).export(path)
    doc = Document(path)
    text = "\n".join(Paragraph(p, doc).text for p in doc.element.body.xpath(".//w:p"))
    text = text.replace("\xa0", " ")
    assert ("source-only" in text) is not nosources
    assert ("Источник" in text) is not nosources
    for field in ("question", "answer", "zachet", "nezachet", "comment", "author"):
        assert QUESTION[field] in text
    assert text.index("Комментарий") < text.index("Ответ:")
    assert question == original
    targets = [r.target_ref for r in doc.part.rels.values() if r.is_external]
    assert (QUESTION["source"] in targets) is not nosources


@pytest.mark.parametrize("author", [None, "Автор."])
@pytest.mark.parametrize("kind", ["docx", "pdf"])
def test_omitted_sources_are_not_processed(tmp_path, author, kind):
    question = {
        "question": "Вопрос.",
        "answer": "Ответ.",
        "source": "(img missing.png)",
    }
    if author:
        question["author"] = author
    args = options(nosources=True)
    dirs = {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path)}
    if kind == "docx":
        DocxExporter([["Question", question]], args, dirs, logger=DummyLogger()).export(
            tmp_path / "out.docx"
        )
    else:
        text = TypstExporter([], args, dirs, logger=DummyLogger()).render_question(
            question
        )
        assert "missing.png" not in text
        assert ("Автор." in text) is bool(author)


@pytest.mark.pdf
@pytest.mark.parametrize("nosources", [False, True])
def test_pdf_sources(tmp_path, nosources):
    question = deepcopy(QUESTION)
    original = deepcopy(question)
    work = tmp_path / "work"
    work.mkdir()
    TypstExporter(
        [["Question", question]],
        options(nosources=nosources, comment_first=True),
        {"tmp_dir": str(work), "targetdir": str(tmp_path)},
        logger=DummyLogger(),
    ).export(work / "packet.typ")
    pdf = PdfReader(tmp_path / "packet.pdf")
    text = "\n".join(page.extract_text() for page in pdf.pages).replace("\xa0", " ")
    assert ("source-only" in text) is not nosources
    assert ("Источник:" in text) is not nosources
    for field in ("question", "answer", "zachet", "nezachet", "comment", "author"):
        assert QUESTION[field] in text
    assert text.index("Комментарий") < text.index("Ответ:")
    assert question == original


def test_cli_and_advanced_setting(monkeypatch):
    captured = []
    original = ArgparseBuilder.add_argument

    def capture(self, parser, *args, **kwargs):
        if args == ("--nosources",):
            captured.append(kwargs.copy())
        return original(self, parser, *args, **kwargs)

    monkeypatch.setattr(ArgparseBuilder, "add_argument", capture)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    parser = argparse.ArgumentParser()
    ArgparseBuilder(parser, False).build()
    for kind in ("docx", "pdf"):
        assert parser.parse_args(["compose", kind, "packet.4s"]).nosources is False
        assert parser.parse_args(
            ["compose", kind, "--nosources", "packet.4s"]
        ).nosources
    assert len(captured) == 2
    assert all(
        spec["advanced"] and spec["caption"] == "Без источников" for spec in captured
    )
