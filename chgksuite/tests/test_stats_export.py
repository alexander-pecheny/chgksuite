import argparse
import logging
from pathlib import Path
from types import SimpleNamespace

import pytest

from chgksuite.cli import ArgparseBuilder
from chgksuite.common import ChgksuiteError, DefaultArgs, DummyLogger, get_source_dirs
from chgksuite.composer import stats


def result(name, mask, *flags):
    return {
        "current": {"name": name},
        "mask": mask,
        "flags": [{"shortName": flag} for flag in flags],
    }


@pytest.mark.parametrize(
    ("flags", "expected", "missing_flags"),
    [
        (
            " М, ШС, М, Ю, Ю ",
            [
                (
                    "Взятия М: 2/2 (100%)\n"
                    "Взятия ШС: 1/2 (50%) (Alpha)\n"
                    "Взятия: 3/4 (75%)"
                ),
                ("Взятия М: 1/2 (50%) (Beta)\nВзятия ШС: 0/2 (0%)\nВзятия: 1/4 (25%)"),
            ],
            ["Ю"],
        ),
        ("Н, Ю", ["Взятия: 3/4 (75%)", "Взятия: 1/4 (25%)"], ["Н", "Ю"]),
        (None, ["Взятия: 3/4 (75%)", "Взятия: 1/4 (25%) (Beta)"], []),
    ],
)
def test_export_tournament_stats(
    monkeypatch, tmp_path, caplog, flags, expected, missing_flags
):
    results = {
        "11": [
            result("Alpha", "010", "М", "ШС"),
            result("Beta", "011", "М"),
            result("Hidden", None, "ШС", "Н"),
        ],
        "12": [result("Gamma", "000", "ШС"), result("Delta", "010", "Д")],
    }

    def get(url, *, params):
        assert params["includeMasksAndControversials"] == 1
        assert params.get("includeTeamFlags") == (1 if flags else None)
        return SimpleNamespace(json=lambda: results.pop(url.split("/")[-2]))

    monkeypatch.setattr(stats, "load_settings", dict)
    monkeypatch.setattr(stats.requests, "get", get)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    parser = argparse.ArgumentParser()
    ArgparseBuilder(parser, False).build()
    command = [
        "compose",
        "add_stats",
        "-r",
        "11,12",
        "--question_range",
        "2-3",
        "-tnt",
        "1",
    ]
    if flags:
        command.extend(["--rating_flags", flags])
    args = parser.parse_args(command)
    resources = Path(get_source_dirs()[1])
    args.labels_file = resources / "labels_ru.toml"
    args.regexes_file = resources / "regexes_ru.json"

    first = {"question": "Первый", "answer": "Ответ", "comment": "Исходный текст"}
    second = {"question": "Второй", "answer": "Ответ"}
    output = tmp_path / "packet_with_stats.4s"
    logger = logging.getLogger(__name__)
    stats.StatsAdder(
        [["Question", first], ["Question", second]], args, {}, logger=logger
    ).export(output)
    assert output.read_text(encoding="utf8") == (
        f"? Первый\n! Ответ\n/ Исходный текст\n{expected[0]}\n\n"
        f"? Второй\n! Ответ\n/ {expected[1]}\n\n"
    )
    assert [
        record.getMessage()
        for record in caplog.records
        if record.name == logger.name and record.levelno == logging.WARNING
    ] == [f"No team results for tournament flag {flag!r}." for flag in missing_flags]
    assert not results


@pytest.mark.parametrize("ids", ["", " , , ", "11"])
def test_export_rejects_missing_team_results(monkeypatch, tmp_path, ids):
    monkeypatch.setattr(
        stats.StatsAdder,
        "get_tournament_results",
        staticmethod(lambda *args, **kwargs: [result("Unpublished", None, "М")]),
    )
    args = DefaultArgs(
        rating_ids=ids, rating_flags="М", regexes_file=DefaultArgs.regexes
    )
    question = {"question": "Вопрос", "answer": "Ответ"}
    exporter = stats.StatsAdder(
        [["Question", question]], args, {}, logger=DummyLogger()
    )
    output = tmp_path / "packet_with_stats.4s"
    with pytest.raises(ChgksuiteError, match="No team results"):
        exporter.export(output)
    assert not output.exists()
    assert "comment" not in question
