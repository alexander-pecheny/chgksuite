from pathlib import Path

import pytest
import toml
from docx import Document

from chgksuite.common import DefaultArgs, compose_4s
from chgksuite.composer import parse_filepath, process_file
from chgksuite.composer.chgksuite_parser import parse_4s
from chgksuite.composer.docx import DocxExporter
from chgksuite.composer.stats import StatsAdder
from chgksuite.composer.typst import TypstExporter
from chgksuite.parser import parse_wrapper

from .chgksuite_test import _make_rich_telegram_exporter

RES = Path(__file__).parents[1] / "chgksuite" / "resources"


def options(language="ru", **kw):
    regexes = str(RES / f"regexes_{language}.json")
    return DefaultArgs(
        language=language,
        labels_file=str(RES / f"labels_{language}.toml"),
        regexes=regexes,
        regexes_file=regexes,
        game="si",
        docx_template=str(RES / "template.docx"),
        optimize_size="off",
        **kw,
    )


@pytest.mark.parametrize(
    "form",
    [
        "",
        "& одно слово\nпродолжение\n\\& буквальный маркер\n",
        "& !!Свой~заголовок одно слово\n",
    ],
)
def test_roundtrip(form):
    structure = parse_4s("№ 20\n? Город\n" + form + "! Париж", game="si")
    assert (
        parse_4s(compose_4s(structure, options(numbers_handling="all")), game="si")
        == structure
    )
    assert structure[0][1]["question"] == "Город"


@pytest.mark.parametrize(
    "language,label",
    [
        ("ru", "Форма"),
        ("ru", "форма"),
        ("ru", "ФОРМА"),
        ("en", "Form"),
        ("en", "Форма"),
    ],
)
@pytest.mark.parametrize("suffix", [".txt", ".docx"])
def test_import(tmp_path, language, label, suffix):
    path = tmp_path / ("input" + suffix)
    theme, answer = ("Theme", "Answer") if language == "en" else ("Тема", "Ответ")
    text = f"{theme} 1. Города\n20. Город\n{label}: одно слово\n{answer}: Париж"
    if suffix == ".docx":
        doc = Document()
        for line in text.splitlines():
            doc.add_paragraph(line)
        doc.save(path)
    else:
        path.write_text(text, encoding="utf8")
    result = parse_4s(
        Path(parse_wrapper(str(path), options(language))).read_text(encoding="utf8"),
        game="si",
    )
    q = next(e[1] for e in result if e[0] == "Question")
    assert q["form"] == "одно слово"
    assert "одно слово" not in q["question"]


@pytest.mark.parametrize("game", [None, "chgk", "brain"])
def test_ampersand_keeps_legacy_meaning(game):
    text = "? Компания\n& Sons\n\\& Partners\n! Ответ"
    structure = parse_4s(text, game=game)
    question = structure[0][1]
    assert question["question"] == "Компания\n& Sons\n\\& Partners"
    assert "form" not in question
    assert (
        parse_4s(compose_4s(structure, DefaultArgs(game=game)), game=game) == structure
    )


@pytest.mark.parametrize("ext", ["si4s", "tr4s"])
@pytest.mark.parametrize("merge", [False, True])
def test_add_stats_preserves_question_form(tmp_path, monkeypatch, ext, merge):
    source = tmp_path / f"pack.{ext}"
    source.write_text("№ 20\n? Город\n& одно слово\n! Париж\n", encoding="utf8")
    filename = source.name
    if merge:
        second = tmp_path / f"part.{ext}"
        second.write_text("№ 30\n? Город\n& другое слово\n! Рига\n", encoding="utf8")
        filename = [source.name, second.name]
    monkeypatch.setattr(
        StatsAdder,
        "get_tournament_results",
        staticmethod(
            lambda *args, **kwargs: [{"current": {"name": "Команда"}, "mask": "11"}]
        ),
    )

    args = DefaultArgs(
        filetype="add_stats",
        rating_ids="1",
        regexes_file=str(RES / "regexes_ru.json"),
        team_naming_threshold=0,
    )
    process_file(filename, str(tmp_path), str(tmp_path), args)

    (output,) = tmp_path.glob(f"*_with_stats.{ext}")
    assert [q["form"] for kind, q in parse_filepath(output) if kind == "Question"] == (
        ["одно слово", "другое слово"] if merge else ["одно слово"]
    )


@pytest.mark.parametrize(
    "language,prefix,label",
    [
        ("ru", "", "Форма"),
        ("ru", "!!Свой~заголовок ", "Свой заголовок"),
        ("en", "", "Form"),
    ],
)
def test_exports(tmp_path, language, prefix, label):
    structure = parse_4s(f"№ 20\n? Город\n& {prefix}одно слово\n! Париж", game="si")
    q = structure[0][1]
    out = tmp_path / "form.docx"
    args = options(language)
    DocxExporter(structure, args, {}).export(out)
    text = "\n".join(p.text for p in Document(out).paragraphs)
    answer_label = "Answer:" if language == "en" else "Ответ:"
    assert (
        text.index("Город")
        < text.index(f"{label}: одно слово")
        < text.index(answer_label)
    )
    typ = TypstExporter(structure, args, {}).generate()
    assert typ.index("Город") < typ.index(f"{label}:") < typ.index("Париж")
    tg = _make_rich_telegram_exporter()
    tg.labels = toml.load(args.labels_file)
    parts = tg._format_question_parts(q, number=20)
    assert f"<b>{label}:</b> одно слово" in parts["q"]
    assert "одно слово" not in parts["a"]
    tg.args.nospoilers = False
    payload = tg.tg_format_question(q, number=20)[0][0]["html"]
    assert payload.index("одно слово") < payload.index("<details>")
    tg.rich_mode = False
    tg.si_mode = True
    text, _ = tg.tg_format_question(q, number=20)
    assert text.index("одно слово") < text.index("<tg-spoiler>")


@pytest.mark.pdf
def test_pdf_form(tmp_path):
    from pypdf import PdfReader

    structure = parse_4s("№ 20\n? Город\n& одно слово\n! Париж", game="si")
    pdf_dir = tmp_path / "pdf"
    pdf_dir.mkdir()
    exporter = TypstExporter(
        structure,
        options(),
        {"tmp_dir": str(tmp_path), "targetdir": str(pdf_dir)},
    )
    exporter.export(str(tmp_path / "form.typ"))
    pdf_text = "\n".join(
        p.extract_text() for p in PdfReader(pdf_dir / "form.pdf").pages
    )
    assert pdf_text.index("Город") < pdf_text.index("Форма:") < pdf_text.index("Париж")
