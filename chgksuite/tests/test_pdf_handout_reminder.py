from pathlib import Path

import pytest

from chgksuite.common import DefaultArgs
from chgksuite.composer.typst import TypstExporter


@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("handout", [False, True])
def test_typst_reminder(tmp_path, enabled, handout):
    exporter = reminder_exporter(tmp_path, enabled, handout)
    text = exporter.generate()
    reminder = (
        "[Ведущему: на следующий вопрос необходимо подготовить раздаточный материал.]"
    )
    assert text.count(reminder) == int(enabled and handout)
    if enabled and handout:
        assert text.index("First") < text.index(reminder) < text.index('"Answer"')
        assert 'style: "italic"' in text


@pytest.mark.pdf
@pytest.mark.parametrize("enabled", [False, True])
@pytest.mark.parametrize("handout", [False, True])
def test_pdf_reminder(tmp_path, enabled, handout):
    exporter = reminder_exporter(tmp_path, enabled, handout)
    from pypdf import PdfReader

    (tmp_path / "output").mkdir()
    exporter.export(str(tmp_path / "reminder.typ"))
    pdf = PdfReader(tmp_path / "output/reminder.pdf")
    actual = "\n".join(p.extract_text() for p in pdf.pages)
    assert ("Ведущему:" in actual) == (enabled and handout)


def reminder_exporter(tmp_path, enabled, handout):
    q = {"question": "Second", "answer": "Answer"}
    if handout:
        q["handout"] = "Material"
    return TypstExporter(
        [
            ["Question", {"question": "First", "answer": "Answer"}],
            ["meta", "Between"],
            ["Question", q],
        ],
        DefaultArgs(
            handout_reminder=enabled,
            regexes_file=str(
                Path(__file__).parents[1] / "chgksuite/resources/regexes_ru.json"
            ),
        ),
        {"tmp_dir": str(tmp_path), "targetdir": str(tmp_path / "output")},
    )
