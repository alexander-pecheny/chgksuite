import argparse
import random
from pathlib import Path

import pytest
from docx import Document

from chgksuite.cli import ArgparseBuilder
from chgksuite.common import ChgksuiteError, DefaultArgs, compose_4s
from chgksuite.composer import gui_compose, process_file, split_files
from chgksuite.composer.chgksuite_parser import parse_4s
from chgksuite.composer.typst import TypstExporter

RES = Path(__file__).parents[1] / "chgksuite" / "resources"
HEADER = "### Пакет\n#EDITOR Иван\n#PREAMBLE Общая преамбула.\n\n"
Q1 = "№ 20\n? Первый\n! Ответ один\n\n"
Q2 = "№ 50\n? Второй\n! Ответ два\n\n"


def options(**kw):
    return DefaultArgs(
        regexes_file=str(RES / "regexes_ru.json"),
        docx_template=str(RES / "template.docx"),
        optimize_size="off",
        spoilers="off",
        screen_mode="off",
        game="si",
        **kw,
    )


def test_boundaries_and_roundtrip():
    structure = parse_4s(
        "(FILEBREAK)\n"
        + HEADER
        + Q1
        + "(FILEBREAK)\n(FILEBREAK)\n"
        + Q2
        + "(FILEBREAK)",
        game="si",
    )
    parts = split_files(structure)
    assert len(parts) == 2
    assert [p[:3] for p in parts] == [structure[1:4]] * 2
    assert [next(e[1]["number"] for e in p if e[0] == "Question") for p in parts] == [
        "20",
        "50",
    ]
    assert (
        parse_4s(compose_4s(structure, options(numbers_handling="all")), game="si")
        == structure
    )


def test_changing_headers():
    text = (
        HEADER
        + Q1
        + "#EDITOR Пётр\n#PREAMBLE Новая преамбула.\n\n(FILEBREAK)\n"
        + Q2
        + "### Будущий пакет\n\n(FILEBREAK)\n"
        + Q1
    )
    parts = split_files(parse_4s(text, game="si"))
    assert parts[1][:3] == [
        ["heading", "Пакет"],
        ["editor", "Пётр"],
        ["preamble", "Новая преамбула."],
    ]
    assert parts[2][:3] == [
        ["editor", "Пётр"],
        ["preamble", "Новая преамбула."],
        ["heading", "Будущий пакет"],
    ]
    assert ["heading", "Будущий пакет"] not in parts[0]


def test_new_opening_header_replaces_inherited_fields(tmp_path):
    text = HEADER + Q1 + "(FILEBREAK)\n### Переигровка\n#EDITOR Пётр\n\n" + Q2
    (tmp_path / "packet.4s").write_text(text, encoding="utf8")
    args = options(filetype="docx", split_files=True)
    args.game = "chgk"
    process_file("packet.4s", str(tmp_path), str(tmp_path), args)

    paragraphs = [p for p in Document(tmp_path / "packet_2.docx").paragraphs if p.text]
    assert [p.text.strip() for p in paragraphs[:3]] == [
        "Переигровка",
        "Пётр",
        "Общая преамбула.",
    ]
    assert paragraphs[0].paragraph_format.page_break_before is not True
    assert not any(p.text.strip() in ("Пакет", "Иван") for p in paragraphs)


def test_filebreak_drops_incomplete_question_before_next_part():
    text = Q1 + "? Incomplete\n(FILEBREAK)\n" + Q2
    parts = split_files(parse_4s(text, game="si"))
    assert [q["question"] for kind, q in parts[1] if kind == "Question"] == ["Второй"]


def test_unsplit_docx_filebreak_ignores_dotted_spoilers(tmp_path):
    (tmp_path / "packet.si4s").write_text(Q1 + "(FILEBREAK)\n" + Q2, encoding="utf8")
    args = options(filetype="docx", noanswers=True)
    args.spoilers = "dots"
    process_file("packet.si4s", str(tmp_path), str(tmp_path), args)

    doc = Document(tmp_path / "packet_spoilers.docx")
    assert len(doc.element.xpath('.//w:br[@w:type="page"]')) == 1
    assert all(p.text != "." for p in doc.paragraphs)


@pytest.mark.parametrize("split", [False, True])
@pytest.mark.parametrize("remind", [False, True])
@pytest.mark.parametrize(
    "filetype", ["docx", pytest.param("pdf", marks=pytest.mark.pdf)]
)
def test_exported_files(tmp_path, split, remind, filetype):
    if filetype == "pdf":
        pytest.importorskip("pypdf")
    target = tmp_path / "out"
    target.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    (target / "packet.si4s").write_text(
        HEADER + Q1 + "(FILEBREAK)\n" + Q2.rstrip() + "\n> Раздатка\n", encoding="utf8"
    )
    process_file(
        "packet.si4s",
        str(work),
        str(target),
        options(filetype=filetype, split_files=split, handout_reminder=remind),
    )
    names = ["packet_1", "packet_2"] if split else ["packet"]
    assert sorted(p.stem for p in target.glob("*." + filetype)) == names
    for i, name in enumerate(names):
        path = target / (name + "." + filetype)
        if filetype == "docx":
            text = "\n".join(p.text for p in Document(path).paragraphs)
        else:
            from pypdf import PdfReader

            doc = PdfReader(path)
            text = "\n".join(p.extract_text() for p in doc.pages)
            if not split:
                assert len(doc.pages) >= 2
        assert "Общая преамбула." in text
        assert "Преамбула:" not in text
        assert "FILEBREAK" not in text
        assert ("20" if i == 0 else "50") in text
        assert ("Первый" if i == 0 else "Второй") in text
        assert text.count("Ведущему:") == int(remind and i == 0)


@pytest.mark.parametrize("text", [Q1, "(FILEBREAK)\n" + Q1 + "(FILEBREAK)"])
def test_no_actual_split(tmp_path, text):
    (tmp_path / "packet.4s").write_text(text, encoding="utf8")
    process_file(
        "packet.4s",
        str(tmp_path),
        str(tmp_path),
        options(filetype="docx", split_files=True),
    )
    assert (tmp_path / "packet.docx").exists()
    assert not (tmp_path / "packet_1.docx").exists()


def test_cli_and_advanced_setting(monkeypatch):
    captured = []
    original = ArgparseBuilder.add_argument

    def capture(self, parser, *args, **kwargs):
        if args == ("--split_files",):
            captured.append(kwargs.copy())
        return original(self, parser, *args, **kwargs)

    monkeypatch.setattr(ArgparseBuilder, "add_argument", capture)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    parser = argparse.ArgumentParser()
    ArgparseBuilder(parser, False).build()
    for kind in ("docx", "pdf"):
        assert parser.parse_args(["compose", kind, "packet.4s"]).split_files is False
        assert parser.parse_args(
            ["compose", kind, "--split_files", "packet.4s"]
        ).split_files
    assert len(captured) == 2
    assert all(spec["advanced"] for spec in captured)


@pytest.mark.parametrize("kind", ["docx", "pdf"])
@pytest.mark.parametrize("reverse", [False, True])
def test_collision_is_rejected_before_export(tmp_path, kind, reverse):
    split = tmp_path / "packet.si4s"
    split.write_text(Q1 + "(FILEBREAK)\n" + Q2, encoding="utf8")
    other = tmp_path / "packet_1.si4s"
    other.write_text(Q1, encoding="utf8")
    files = [str(split), str(other)]
    if reverse:
        files.reverse()
    args = options(filetype=kind, filename=files, split_files=True)
    with pytest.raises(
        ChgksuiteError, match=r"Multiple exports would write to .+packet_1"
    ):
        gui_compose(args)
    assert not list(tmp_path.glob(f"*.{kind}"))


def test_trailing_records_stay_in_last_part():
    text = HEADER + Q1 + "(FILEBREAK)\n# Credits\n(FILEBREAK)\n"
    assert split_files(parse_4s(text, game="si")) == [
        parse_4s(HEADER + Q1 + "# Credits\n", game="si")
    ]


def test_filebreak_with_text_is_a_continuation():
    question = "? First\n(FILEBREAK) belongs here\n! Answer"
    parts = split_files(parse_4s(question, game="si"))
    assert len(parts) == 1
    assert parts[0][0][1]["question"] == "First\n(FILEBREAK) belongs here"


def test_randomized_questions_keep_their_part(monkeypatch):
    def reverse(parts):
        parts.reverse()

    monkeypatch.setattr(random, "shuffle", reverse)
    part1 = HEADER + "? First\n! Answer\n\n? Second\n! Answer\n"
    text = part1 + "(FILEBREAK)\n? Third\n! Answer"
    parts = split_files(parse_4s(text, game="si", randomize=True))
    assert [element[0] for element in parts[0][:3]] == ["heading", "editor", "preamble"]
    assert [
        [(q["number"], q["question"]) for kind, q in part if kind == "Question"]
        for part in parts
    ] == [[(1, "Second"), (2, "First")], [(3, "Third")]]


def test_no_blank_boundary_and_pagebreak():
    text = "? First\n! Answer\n(FILEBREAK)\n? Second\n! Answer (PAGEBREAK) end"
    parts = split_files(parse_4s(text, game="si"))
    assert len(parts) == 2
    assert parts[1][0][1]["number"] == 2
    typ = TypstExporter(parts[1], options(), {}).generate()
    assert "#pagebreak(weak: true)" in typ


def test_telegram_preamble_and_skipped_boundary():
    from .chgksuite_test import _make_rich_telegram_exporter

    tg = _make_rich_telegram_exporter()
    tg.args.skip_until = None
    tg.number = 1
    tg.buffer_texts = []
    tg.buffer_images = []
    tg.tg_process_element(["preamble", "Общая преамбула."])
    tg.tg_process_element(["filebreak", ""])
    assert len(tg.buffer_texts) == 1
    assert "Общая преамбула." in tg.buffer_texts[0]


@pytest.mark.parametrize(
    "kind,suffix",
    [("docx", "_screen"), pytest.param("pdf", "_mobile", marks=pytest.mark.pdf)],
)
def test_split_preserves_export_suffix(tmp_path, kind, suffix):
    (tmp_path / "packet.si4s").write_text(Q1 + "(FILEBREAK)\n" + Q2, encoding="utf8")
    work = tmp_path / "work"
    work.mkdir()
    args = options(filetype=kind, split_files=True)
    if kind == "docx":
        args.screen_mode = "replace_all"
    else:
        args.device = "mobile"
    process_file("packet.si4s", str(work), str(tmp_path), args)
    assert sorted(p.name for p in tmp_path.glob("*." + kind)) == [
        f"packet_1{suffix}.{kind}",
        f"packet_2{suffix}.{kind}",
    ]
