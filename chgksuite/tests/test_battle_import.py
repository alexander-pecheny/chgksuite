import pytest
from docx import Document

import chgksuite.parser as parser_module
from chgksuite.common import DefaultArgs, DummyLogger, compose_4s
from chgksuite.composer.chgksuite_parser import parse_4s
from chgksuite.parser import ChgkParser, chgk_parse_docx


@pytest.mark.parametrize("heading", ["Перестрелка", "Бой 2"])
@pytest.mark.parametrize("numbered", [True, False])
@pytest.mark.parametrize("next_question", [True, False])
def test_battle_heading_follows_the_completed_question(
    heading, numbered, next_question
):
    marker = "Вопрос 1. " if numbered else ""
    text = f"{marker}Основной вопрос?\nОтвет: Основной ответ.\n\n{heading}"
    if next_question:
        marker = "Вопрос 2. " if numbered else ""
        text += f"\n\n{marker}Дополнительный вопрос?\nОтвет: Дополнительный ответ."

    result = ChgkParser(args=DefaultArgs(), logger=DummyLogger()).parse(text)

    expected = ["Question", "battle"] + (["Question"] if next_question else [])
    assert [kind for kind, value in result] == expected
    assert result[0][1]["answer"] == "Основной ответ."
    assert result[1] == ["battle", heading]
    if next_question:
        assert result[2][1]["answer"] == "Дополнительный ответ."


@pytest.mark.parametrize("engine", ["python_docx", "mammoth"])
def test_docx_shootout_starts_with_the_third_question(tmp_path, monkeypatch, engine):
    monkeypatch.setattr(parser_module, "init_logger", lambda *a, **kw: DummyLogger())
    doc = Document()
    for number in (1, 2, 3):
        if number == 3:
            doc.add_paragraph("Перестрелка")
        doc.add_paragraph(f"Вопрос {number}. Текст вопроса?")
        doc.add_paragraph(f"Ответ: {number}.")
        doc.add_paragraph("Автор: Автор вопроса.")
    path = tmp_path / "shootout.docx"
    doc.save(path)
    args = DefaultArgs(parsing_engine=engine, numbers_handling="all")

    result = chgk_parse_docx(str(path), args=args)

    assert [kind for kind, value in result] == [
        "Question",
        "Question",
        "battle",
        "Question",
    ]
    roundtrip = parse_4s(compose_4s(result, args=args), logger=DummyLogger())
    assert [kind for kind, value in roundtrip] == [
        "Question",
        "Question",
        "battle",
        "Question",
    ]
    assert [value["answer"] for kind, value in roundtrip if kind == "Question"] == [
        "1.",
        "2.",
        "3.",
    ]
