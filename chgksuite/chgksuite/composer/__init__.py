import json
import os
import shutil
import sys
from itertools import takewhile

from chgksuite.common import (
    ChgksuiteError,
    DefaultArgs,
    get_chgksuite_dir,
    get_lastdir,
    get_source_dirs,
    init_logger,
    log_wrap,
    read_text_file,
    set_lastdir,
)
from chgksuite.composer.chgksuite_parser import parse_4s
from chgksuite.composer.composer_common import (
    ext_to_game,
    game_to_ext,
    make_filename,
    make_temp_directory,
)
from chgksuite.composer.db import DbExporter
from chgksuite.composer.docx import DocxExporter
from chgksuite.composer.lj import LjExporter
from chgksuite.composer.markdown import MarkdownExporter
from chgksuite.composer.openquiz import OpenquizExporter
from chgksuite.composer.pptx import PptxExporter
from chgksuite.composer.stats import StatsAdder
from chgksuite.composer.telegram import TelegramExporter
from chgksuite.composer.typst import TypstExporter


def gui_compose(args, logger=None):
    sourcedir = get_source_dirs()[0]

    argsdict = vars(args)
    logger = logger or init_logger("composer", debug=args.debug)
    logger.debug(log_wrap(argsdict))

    ld = get_lastdir()
    if args.filename:
        if isinstance(args.filename, list):
            ld = os.path.dirname(os.path.abspath(args.filename[0]))
        else:
            ld = os.path.dirname(os.path.abspath(args.filename))
    set_lastdir(ld)
    if not args.filename:
        print("No file specified.")
        sys.exit(1)

    if isinstance(args.filename, list) and not args.merge:
        files = [os.path.split(os.path.abspath(fn)) for fn in args.filename]
        if getattr(args, "split_files", False) and args.filetype in ("docx", "pdf"):
            jobs = []
            claimed = set()
            for targetdir, filename in files:
                structure = parse_filepath(os.path.join(targetdir, filename), args=args)
                outputs = document_outputs(filename, structure, args)
                for name, _ in outputs:
                    path = os.path.join(
                        targetdir, os.path.splitext(name)[0] + "." + args.filetype
                    )
                    key = os.path.normcase(os.path.realpath(path))
                    if key in claimed:
                        raise ChgksuiteError(f"Multiple exports would write to {path}")
                    claimed.add(key)
                jobs.append((targetdir, filename, structure, outputs))
            for targetdir, filename, structure, outputs in jobs:
                process_file_wrapper(
                    filename, sourcedir, targetdir, args, prepared=(structure, outputs)
                )
        else:
            for targetdir, filename in files:
                process_file_wrapper(filename, sourcedir, targetdir, args)
    elif isinstance(args.filename, list):
        targetdir = os.path.dirname(os.path.abspath(args.filename[0]))
        process_file_wrapper(args.filename, sourcedir, targetdir, args)
    else:
        targetdir = os.path.dirname(os.path.abspath(args.filename))
        filename = os.path.basename(os.path.abspath(args.filename))
        process_file_wrapper(filename, sourcedir, targetdir, args)


def process_file_wrapper(filename, sourcedir, targetdir, args, *, prepared=None):
    with make_temp_directory(dir=get_chgksuite_dir()) as tmp_dir:
        shutil.copy(args.docx_template, tmp_dir)
        process_file(filename, tmp_dir, targetdir, args, prepared=prepared)


def parse_filepath(filepath, args=None):
    args = args or DefaultArgs()
    game = getattr(args, "game", None) or ext_to_game(filepath)
    input_text = read_text_file(filepath)
    debug_dir = os.path.dirname(os.path.abspath(filepath))
    return parse_4s(
        input_text,
        randomize=args.randomize,
        debug=args.debug,
        debug_dir=debug_dir,
        game=game,
    )


def make_merged_filename(filelist):
    filelist = [os.path.splitext(os.path.basename(x))[0] for x in filelist]
    prefix = os.path.commonprefix(filelist)
    suffix = "_".join(x[len(prefix) :] for x in filelist)
    return prefix + suffix


_FILE_HEADERS = ("heading", "editor", "preamble")


def _with_inherited_headers(part, inherited):
    opening = list(takewhile(lambda element: element[0] in _FILE_HEADERS, part))
    supplied = {kind for kind, _ in opening}
    missing = [value for kind, value in inherited.items() if kind not in supplied]
    if "heading" in supplied:
        return [*opening, *missing, *part[len(opening) :]]
    return [*missing, *part]


def split_files(structure):
    """Split complete parsed records, replaying only headers already encountered."""
    parts = []
    headers = {}
    current = []
    inherited = {}
    for element in structure:
        kind = element[0]
        if kind == "filebreak":
            if any(e[0] == "Question" for e in current):
                parts.append(_with_inherited_headers(current, inherited))
                current = []
                inherited = headers.copy()
            continue
        if kind in _FILE_HEADERS:
            headers.pop(kind, None)
            headers[kind] = element
        current.append(element)
    if any(e[0] == "Question" for e in current):
        parts.append(_with_inherited_headers(current, inherited))
    elif parts:
        parts[-1].extend(current)
    return parts or [[e for e in structure if e[0] != "filebreak"]]


def document_outputs(filename, structure, args):
    if args.filetype == "docx":
        ext = "docx"
        addsuffix = {
            "replace_all": "_screen",
            "add_versions": "_screen_versions",
            "add_versions_columns": "_screen_versions",
        }.get(args.screen_mode, "")
        if args.spoilers != "off":
            addsuffix += "_spoilers"
    else:
        ext = "typ"
        addsuffix = "_mobile" if getattr(args, "device", None) == "mobile" else ""
    parts = (
        split_files(structure) if getattr(args, "split_files", False) else [structure]
    )
    stem, extension = os.path.splitext(filename)
    return [
        (
            make_filename(
                f"{stem}_{i}{extension}" if len(parts) > 1 else filename,
                ext,
                args,
                addsuffix=addsuffix,
            ),
            part,
        )
        for i, part in enumerate(parts, 1)
    ]


def process_file(
    filename, tmp_dir, targetdir, args=None, logger=None, *, prepared=None
):
    dir_kwargs = {"tmp_dir": tmp_dir, "targetdir": targetdir}
    logger = logger or init_logger("composer")
    input_filename = filename[0] if isinstance(filename, list) else filename

    if prepared is not None:
        structure, outputs = prepared
    elif isinstance(filename, list):
        structure = []
        for x in filename:
            structure.extend(parse_filepath(os.path.join(targetdir, x), args=args))
        filename = make_merged_filename(filename)
    else:
        structure = parse_filepath(os.path.join(targetdir, filename), args=args)

    if args.debug:
        debug_fn = os.path.join(
            targetdir,
            make_filename(os.path.basename(filename), "dbg", args),
        )
        with open(debug_fn, "w", encoding="utf-8") as output_file:
            output_file.write(json.dumps(structure, indent=2, ensure_ascii=False))

    if not args.filetype:
        print("Filetype not specified.")
        sys.exit(1)
    if args.filetype == "docx":
        spoilers = args.spoilers
    else:
        spoilers = "off" if args.nospoilers else "on"
    logger.info(f"Exporting to {args.filetype}, spoilers are {spoilers}...\n")

    if args.filetype in ("docx", "pdf"):
        exporter, outdir = (
            (DocxExporter, targetdir)
            if args.filetype == "docx"
            else (TypstExporter, tmp_dir)
        )
        if prepared is None:
            outputs = document_outputs(filename, structure, args)
        for i, (name, part) in enumerate(outputs):
            following_question = None
            if getattr(args, "handout_reminder", False) and i + 1 < len(outputs):
                following_question = next(
                    value for kind, value in outputs[i + 1][1] if kind == "Question"
                )
            exporter(part, args, dir_kwargs).export(
                os.path.join(outdir, name), following_question=following_question
            )

    if args.filetype == "lj":
        exporter = LjExporter(structure, args, dir_kwargs)
        exporter.export()

    if args.filetype == "base":
        exporter = DbExporter(structure, args, dir_kwargs)
        outfilename = os.path.join(targetdir, make_filename(filename, "txt", args))
        exporter.export(outfilename)

    if args.filetype in ("redditmd", "markdown"):
        exporter = MarkdownExporter(structure, args, dir_kwargs)
        outfilename = os.path.join(targetdir, make_filename(filename, "md", args))
        exporter.export(outfilename)

    if args.filetype == "pptx":
        outfilename = os.path.join(targetdir, make_filename(filename, "pptx", args))
        exporter = PptxExporter(structure, args, dir_kwargs)
        exporter.export(outfilename)

    if args.filetype == "add_stats":
        game = getattr(args, "game", None) or ext_to_game(input_filename)
        outfilename = os.path.join(
            targetdir,
            make_filename(filename, game_to_ext(game), args, addsuffix="_with_stats"),
        )
        exporter = StatsAdder(structure, args, dir_kwargs)
        exporter.export(outfilename)

    if args.filetype == "telegram":
        exporter = None
        try:
            exporter = TelegramExporter(structure, args, dir_kwargs)
            exporter.export()
        finally:
            if exporter is not None:
                exporter.close()

    if args.filetype == "openquiz":
        outfilename = os.path.join(targetdir, make_filename(filename, "json", args))
        exporter = OpenquizExporter(structure, args, dir_kwargs)
        exporter.export(outfilename)


def main():
    print("This program was not designed to run standalone.")


if __name__ == "__main__":
    main()
