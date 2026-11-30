import argparse
from pathlib import Path

import pytest
from docx import Document
from docx.text.paragraph import Paragraph

from chgksuite.cli import ArgparseBuilder
from chgksuite.common import DefaultArgs
from chgksuite.composer.docx import DocxExporter

RESOURCES = Path(__file__).parents[1] / "chgksuite" / "resources"
REMINDER = (
    "[Ведущему: на следующий вопрос необходимо подготовить раздаточный материал.]"
)


@pytest.fixture
def export_docx(tmp_path):
    def export(next_question, **options):
        args = DefaultArgs(
            docx_template=str(RESOURCES / "template.docx"),
            regexes_file=str(RESOURCES / "regexes_ru.json"),
            game="chgk",
            optimize_size="off",
            **options,
        )
        structure = [
            ["Question", {"question": "Первый текст.", "answer": "Первый ответ."}],
            ["meta", "Примечание между вопросами."],
            ["Question", {"answer": "Второй ответ.", **next_question}],
        ]
        out = tmp_path / "reminder.docx"
        DocxExporter(
            structure, args, {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path)}
        ).export(out)
        assert "handout_reminder" not in structure[0][1]
        return Document(out)

    return export


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize(
    "screen_mode", ["off", "replace_all", "add_versions", "add_versions_columns"]
)
@pytest.mark.parametrize(
    "next_question,has_handout",
    [
        ({"question": "Второй текст.", "handout": "Раздатка."}, True),
        ({"question": "[Раздаточный материал: Раздатка.]\nВторой текст."}, True),
        ({"question": "Второй текст."}, False),
        ({"question": r"\[Раздаточный материал: не раздатка.\]"}, False),
    ],
)
def test_docx_handout_reminder(
    export_docx, enabled, screen_mode, next_question, has_handout
):
    doc = export_docx(next_question, handout_reminder=enabled, screen_mode=screen_mode)
    paragraphs = [Paragraph(p, doc) for p in doc.element.body.xpath(".//w:p")]
    text = "\n".join(p.text for p in paragraphs)
    expected = enabled and has_handout and screen_mode != "replace_all"
    assert text.count(REMINDER) == int(expected)
    if expected:
        assert text.index("Первый текст.") < text.index(REMINDER)
        assert text.index(REMINDER) < text.index("Первый ответ.")
        runs = [r for p in paragraphs for r in p.runs if REMINDER in r.text]
        assert len(runs) == 1
        assert runs[0].italic is True
        if screen_mode == "add_versions_columns":
            assert REMINDER in doc.tables[0].cell(0, 0).text
            assert REMINDER not in doc.tables[0].cell(0, 1).text
        else:
            assert any(p.text == REMINDER for p in paragraphs)


def test_docx_handout_reminder_without_answers(export_docx):
    doc = export_docx(
        {"question": "Второй текст.", "handout": "Раздатка."},
        handout_reminder=True,
        noanswers=True,
    )
    text = "\n".join(p.text for p in doc.paragraphs)
    assert text.count(REMINDER) == 1
    assert "Первый ответ." not in text


def test_docx_handout_reminder_cli(monkeypatch):
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    parser = argparse.ArgumentParser()
    ArgparseBuilder(parser, False).build()
    assert parser.parse_args(["compose", "docx", "test.4s"]).handout_reminder is False
    assert (
        parser.parse_args(
            ["compose", "docx", "--handout_reminder", "test.4s"]
        ).handout_reminder
        is True
    )
