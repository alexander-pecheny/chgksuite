from pathlib import Path

import pytest
from docx import Document

from chgksuite.common import DefaultArgs, DummyLogger, compose_4s
from chgksuite.composer.chgksuite_parser import parse_4s
from chgksuite.composer.docx import add_hyperlink_to_docx
from chgksuite.parser import si_parse_docx, si_parse_text


@pytest.mark.parametrize("engine", ["python_docx", "mammoth"])
def test_si_sources_from_linked_labels_in_example(engine):
    args = DefaultArgs(game="si", parsing_engine=engine, numbers_handling="all")
    result = si_parse_docx(
        str(Path(__file__).with_name("si_links_in_fields.docx")),
        args=args,
        logger=DummyLogger(),
    )
    questions = [value for kind, value in result if kind == "Question"]
    assert [q["answer"] for q in questions] == [
        "Времена года",
        "Бесконечное лето",
        "Весна священная",
        "Зима близко",
        "Что случилось осенью",
    ]
    assert [q["source"] for q in questions] == [
        "https://w.wiki/FqGv",
        "https://w.wiki/FqJH",
        ["https://w.wiki/FxT8", "https://ru.wikipedia.org/wiki/Пример"],
        "https://w.wiki/FqHD",
        "https://seance.ru/articles/fransois-ozon-2025",
    ]
    assert questions[2]["zachet"] == "Священная весна"
    assert questions[2]["comment"].startswith("знаменитый балет")
    assert all(
        "https://" not in value
        for q in questions
        for key, value in q.items()
        if key != "source"
    )
    assert (
        parse_4s(compose_4s(result, args=args), game=args.game, logger=DummyLogger())
        == result
    )


@pytest.mark.parametrize("engine", ["python_docx", "mammoth"])
@pytest.mark.parametrize(
    "label,field",
    [("Ответ", "answer"), ("Зачёт", "zachet"), ("Комментарий", "comment")],
)
@pytest.mark.parametrize("separator", [":", ".", None])
def test_si_hyperlinks_on_labels_and_content(tmp_path, engine, label, field, separator):
    doc = Document()
    doc.styles.add_style("Hyperlink", 2)
    doc.add_paragraph("Тема: Пример")
    doc.add_paragraph("10. Вопрос?")
    if field != "answer":
        doc.add_paragraph("Ответ: Ответ.")
    paragraph = doc.add_paragraph()
    url = "https://example.org/source_with_underscores_(test)"
    if separator:
        add_hyperlink_to_docx(doc, paragraph, label, url)
        paragraph.add_run(f"{separator} Текст.")
    else:
        paragraph.add_run(f"{label}: ")
        add_hyperlink_to_docx(doc, paragraph, "Текст", url)
        paragraph.add_run(".")
    path = tmp_path / "links.docx"
    doc.save(path)
    result = si_parse_docx(
        str(path),
        args=DefaultArgs(game="si", parsing_engine=engine),
        logger=DummyLogger(),
    )
    question = next(value for kind, value in result if kind == "Question")
    assert question[field] == "Текст."
    assert question["source"] == url


def test_si_inline_sources_keep_explicit_sources_and_question_text():
    result = si_parse_text(
        "Тема: Пример\n10. Вопрос https://example.org/question?\n"
        "Ответ: Ответ (https://example.org/a_(b)).\n"
        "Зачёт: Вариант (https://example.org/a_(b)).\n"
        "Комментарий: Текст (https://example.org/c), продолжение.\n"
        "Ещё https://example.org/d\n"
        "Источники:\n1. Книга.\n2. https://example.org/c",
        args=DefaultArgs(game="si"),
        logger=DummyLogger(),
    )
    question = next(value for kind, value in result if kind == "Question")
    assert question["question"] == "Вопрос https://example.org/question?"
    assert question["answer"] == "Ответ."
    assert question["zachet"] == "Вариант."
    assert question["comment"] == "Текст, продолжение.\nЕщё"
    assert question["source"] == [
        "Книга.",
        "https://example.org/c",
        "https://example.org/a_(b)",
        "https://example.org/d",
    ]


def test_si_linked_heading_labels_and_theme_metadata():
    result = si_parse_text(
        "Тема 1. Пример\n"
        "Комментарий к теме: Текст (https://example.org/theme)\n"
        "10. Вопрос?\n$$H3$$ Ответ (https://example.org/a): Ответ.\n"
        "20. Второй вопрос?\nОтвет: Другой ответ.",
        args=DefaultArgs(game="si"),
        logger=DummyLogger(),
    )
    assert ["comment", "Текст (https://example.org/theme)"] in result
    questions = [value for kind, value in result if kind == "Question"]
    assert questions[0]["answer"] == "Ответ."
    assert questions[0]["source"] == "https://example.org/a"
    assert "source" not in questions[1]


@pytest.mark.parametrize("engine", [None, "python_docx", "mammoth"])
@pytest.mark.parametrize("suffix", ["", " (или название сайта)"])
def test_si_url_used_as_answer(tmp_path, engine, suffix):
    url = "https://example.org/answer_path"
    args = DefaultArgs(game="si", parsing_engine=engine)
    logger = DummyLogger()
    if engine is None:
        result = si_parse_text(
            f"10. Какой адрес?\nОтвет: {url}{suffix}", args, logger=logger
        )
    else:
        doc = Document()
        doc.styles.add_style("Hyperlink", 2)
        doc.add_paragraph("10. Какой адрес?")
        paragraph = doc.add_paragraph("Ответ: ")
        add_hyperlink_to_docx(doc, paragraph, url, url)
        paragraph.add_run(suffix)
        path = tmp_path / "answer.docx"
        doc.save(path)
        result = si_parse_docx(str(path), args, logger=logger)
    question = next(value for kind, value in result if kind == "Question")
    assert question["answer"] == url + suffix


@pytest.mark.parametrize(
    "answer,expected",
    [
        (
            "https://example.org/a, https://example.org/b",
            "https://example.org/a, https://example.org/b",
        ),
        ("Текст\nhttps://example.org/b", "Текст"),
    ],
)
def test_si_distinguishes_answer_urls_from_source_lines(answer, expected):
    result = si_parse_text(
        f"10. Вопрос?\nОтвет: {answer}",
        args=DefaultArgs(game="si"),
        logger=DummyLogger(),
    )
    question = next(value for kind, value in result if kind == "Question")
    assert question["answer"] == expected


@pytest.mark.parametrize(
    "comment,expected,source",
    [
        (
            "(img https://example.org/pic.png)",
            "(img https://example.org/pic.png)",
            None,
        ),
        (
            "Текст «https://example.org/path» и ещё.",
            "Текст «https://example.org/path» и ещё.",
            "https://example.org/path",
        ),
        (
            "Текст [https://example.org/path] и ещё.",
            "Текст [https://example.org/path] и ещё.",
            "https://example.org/path",
        ),
        ("Текст https://example.org/path!", "Текст!", "https://example.org/path"),
    ],
)
def test_si_source_extraction_keeps_media_and_punctuation(comment, expected, source):
    result = si_parse_text(
        f"10. Вопрос?\nОтвет: Ответ.\nКомментарий: {comment}",
        args=DefaultArgs(game="si"),
        logger=DummyLogger(),
    )
    question = next(value for kind, value in result if kind == "Question")
    assert question["comment"] == expected
    assert question.get("source") == source
