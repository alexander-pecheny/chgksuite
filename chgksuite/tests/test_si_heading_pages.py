import argparse
from pathlib import Path

import pytest
from docx import Document
from docx.shared import Pt
from PIL import Image

from chgksuite.cli import ArgparseBuilder
from chgksuite.common import DefaultArgs, DummyLogger
from chgksuite.composer.docx import DocxExporter

RESOURCES = Path(__file__).parents[1] / "chgksuite" / "resources"
STYLES = {"battle": "Heading 1", "round": "Heading 2", "theme": "Heading 3"}


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("inherited_break", [False, True])
@pytest.mark.parametrize("kind", STYLES)
@pytest.mark.parametrize("previous_kind", [None, *STYLES, "meta", "Question"])
def test_si_heading_page_breaks(
    tmp_path, enabled, inherited_break, kind, previous_kind
):
    template = Document()
    template.add_paragraph()
    for style in STYLES.values():
        template.styles[style].paragraph_format.page_break_before = inherited_break
    template.styles["Heading 3"].paragraph_format.space_before = Pt(18)
    template_path = tmp_path / "template.docx"
    template.save(template_path)
    args = DefaultArgs(
        game="si",
        each_theme_on_new_page=enabled,
        docx_template=str(template_path),
        regexes_file=str(RESOURCES / "regexes_ru.json"),
        optimize_size="off",
        spoilers="off",
    )
    structure = []
    if previous_kind:
        content = (
            {"question": "Вопрос.", "answer": "Ответ."}
            if previous_kind == "Question"
            else "Предыдущий абзац"
        )
        structure.append([previous_kind, content])
    structure.append([kind, "Проверяемый заголовок"])
    path = tmp_path / "packet.docx"
    DocxExporter(
        structure,
        args,
        {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path)},
        logger=DummyLogger(),
    ).export(path)

    paragraphs = Document(path).paragraphs
    paragraph = paragraphs[-1]
    if previous_kind is None:
        assert len(paragraphs) == (1 if enabled else 2)
    assert paragraph.style.name == STYLES[kind]
    if kind == "theme":
        expected_space = (
            Pt(0) if enabled else (Pt(24) if previous_kind == "theme" else None)
        )
        assert paragraph.paragraph_format.space_before == expected_space
        assert paragraph.style.paragraph_format.space_before == Pt(18)
    if not enabled:
        expected = True if kind == previous_kind == "battle" else None
        assert paragraph.paragraph_format.page_break_before is expected
        assert paragraph.style.paragraph_format.page_break_before is inherited_break
        return
    allowed_previous = {
        "battle": (),
        "round": ("battle",),
        "theme": ("battle", "round"),
    }
    assert paragraph.paragraph_format.page_break_before is (
        previous_kind not in allowed_previous[kind]
    )


@pytest.mark.parametrize("game", ["chgk", "troika"])
def test_other_games_keep_template_pagination(tmp_path, game):
    args = DefaultArgs(
        game=game,
        each_theme_on_new_page=True,
        docx_template=str(RESOURCES / "template.docx"),
        regexes_file=str(RESOURCES / "regexes_ru.json"),
        optimize_size="off",
    )
    exporter = DocxExporter([], args, {}, logger=DummyLogger())
    exporter.doc = Document()
    paragraph = exporter.doc.add_paragraph("Заголовок")
    assert exporter._style_para(paragraph, "Heading 3")
    assert paragraph.paragraph_format.page_break_before is None


@pytest.mark.parametrize("existing_content", ["drawing", "sectPr"])
def test_first_theme_keeps_template_paragraph(tmp_path, existing_content):
    template = Document()
    if existing_content == "drawing":
        logo = tmp_path / "logo.png"
        Image.new("RGB", (10, 10)).save(logo)
        template.add_paragraph().add_run().add_picture(str(logo))
    else:
        template.add_section()
    template_path = tmp_path / "template.docx"
    template.save(template_path)
    args = DefaultArgs(
        game="si",
        each_theme_on_new_page=True,
        docx_template=str(template_path),
        regexes_file=str(RESOURCES / "regexes_ru.json"),
        optimize_size="off",
    )
    out = tmp_path / "packet.docx"
    exporter = DocxExporter(
        [["theme", "Первая тема"]],
        args,
        {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path)},
        logger=DummyLogger(),
    )
    exporter.export(out)
    template_paragraph, heading = Document(out).paragraphs
    assert template_paragraph._p.xpath(f".//w:{existing_content}")
    assert template_paragraph.style.name == "Normal"
    assert heading.style.name == "Heading 3"
    assert heading.paragraph_format.page_break_before is True


def test_cli_and_gui_option(monkeypatch):
    captured = []
    original = ArgparseBuilder.add_argument

    def capture(self, parser, *args, **kwargs):
        if args == ("--each_theme_on_new_page",):
            captured.append(kwargs.copy())
        return original(self, parser, *args, **kwargs)

    monkeypatch.setattr(ArgparseBuilder, "add_argument", capture)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    parser = argparse.ArgumentParser()
    ArgparseBuilder(parser, False).build()
    assert not parser.parse_args(
        ["compose", "docx", "packet.si4s"]
    ).each_theme_on_new_page
    assert parser.parse_args(
        ["compose", "docx", "--each_theme_on_new_page", "packet.si4s"]
    ).each_theme_on_new_page
    assert len(captured) == 1
    assert captured[0]["action"] == "store_true"
    assert captured[0]["advanced"]
    assert captured[0]["caption"] == "Каждая тема с новой страницы"
