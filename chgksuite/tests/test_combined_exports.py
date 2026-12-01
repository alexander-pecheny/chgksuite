import pytest
from docx import Document
from pypdf import PdfReader

from chgksuite.composer import process_file

from .test_filebreak import options

SAMPLE = """### Проверка экспорта
#EDITOR Иван Иванов
#PREAMBLE Перед началом игры проверьте готовность команд.

№ 20
? Столицей Франции является ЭТОТ ГОРОД.
& в ответе одно слово, ЭТОТ ГОРОД
! Париж.
= Paris.
!= Пари.
/ Париж расположен на Сене.
^ Ссылка на источник.

№ 50
> Текст раздаточного материала.
? Назовите город на раздатке.
! Париж.

(FILEBREAK)

№ 100
> Раздаточный материал второй части.
? Последний вопрос (PAGEBREAK) после разрыва страницы.
& два слова
! Конец игры.
"""


@pytest.mark.parametrize("kind", ["docx", pytest.param("pdf", marks=pytest.mark.pdf)])
@pytest.mark.parametrize("nosources", [False, True])
def test_combined(tmp_path, kind, nosources):
    source = tmp_path / "packet.si4s"
    source.write_text(SAMPLE, encoding="utf8")
    work = tmp_path / "work"
    work.mkdir()
    process_file(
        source.name,
        str(work),
        str(tmp_path),
        options(
            filetype=kind,
            split_files=True,
            handout_reminder=True,
            nosources=nosources,
        ),
    )
    suffix = "_no_sources" if nosources else ""
    assert sorted(p.name for p in tmp_path.glob(f"*.{kind}")) == [
        f"packet_{i}{suffix}.{kind}" for i in (1, 2)
    ]
    for i in (1, 2):
        path = tmp_path / f"packet_{i}{suffix}.{kind}"
        if kind == "docx":
            doc = Document(path)
            from docx.text.paragraph import Paragraph

            text = "\n".join(
                Paragraph(p, doc).text for p in doc.element.body.xpath(".//w:p")
            )
        else:
            text = "\n".join(p.extract_text() for p in PdfReader(path).pages)
        text = text.replace("\xa0", " ")
        assert "Перед началом игры" in text
        assert "FILEBREAK" not in text
        assert "Форма:" in text
        if i == 1:
            assert ("Ссылка на источник." in text) is not nosources
            assert (
                text.index("ЭТОТ ГОРОД.") < text.index("Форма:") < text.index("Ответ:")
            )
            assert text.count("Ведущему:") == 2
            assert "20" in text and "50" in text
        else:
            assert "100" in text
            assert "Ведущему:" not in text
    assert source.read_text(encoding="utf8") == SAMPLE
