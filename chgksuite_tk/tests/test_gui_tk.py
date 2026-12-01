import importlib.util

import pytest
from chgksuite_tk.gui import get_radiobutton_default

needs_tk = pytest.mark.skipif(
    importlib.util.find_spec("tkinter") is None, reason="tkinter is not installed"
)


def test_radiobutton_default_uses_explicit_default():
    kwargs = {"choices": ["a", "b"], "default": "b"}

    assert get_radiobutton_default(kwargs) == "b"


def test_radiobutton_default_falls_back_when_missing():
    kwargs = {"choices": ["a", "b"]}

    assert get_radiobutton_default(kwargs) == "a"


def test_radiobutton_default_falls_back_when_none():
    kwargs = {"choices": ["a", "b"], "default": None}

    assert get_radiobutton_default(kwargs) == "a"


@needs_tk
def test_small_window_keeps_form_accessible(monkeypatch):
    import argparse

    from chgksuite.cli import ArgparseBuilder

    from chgksuite_tk import gui

    monkeypatch.delenv("PYAPP", raising=False)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    try:
        ArgparseBuilder(wrapper, True).build()
        compose = next(
            p for p in wrapper.subparsers.parsers if p.parser.prog.endswith(" compose")
        )
        docx = next(
            p for p in compose.subparsers.parsers if p.parser.prog.endswith(" docx")
        )
        compose.show_frame()
        docx.show_frame()
        wrapper.advanced_checkbox_var.set("true")
        wrapper.toggle_advanced_frame()
        for caption, name in (
            ("Разделять на файлы по FILEBREAK", "--split_files"),
            ("Без источников", "--nosources"),
        ):
            option = next(
                widget
                for row in docx.advanced_frame.winfo_children()
                for widget in row.winfo_children()
                if isinstance(widget, gui.tk.Checkbutton)
                and widget.cget("text") == caption
            )
            option.invoke()
            assert next(v.var.get() for v in docx.vars if v.name == name) == "true"
        entry = next(v.var for v in docx.vars if v.name == "--font")
        entry.set("Arial")
        wrapper.output_text.config(state="normal")
        wrapper.output_text.insert("end", "Existing output")
        wrapper.output_text.config(state="disabled")
        wrapper.tk.geometry("480x320")
        wrapper.tk.update()
        width = wrapper.tk.winfo_width()
        assert wrapper.tk.winfo_height() == 320

        canvas = wrapper.canvas
        assert canvas.winfo_width() >= wrapper.mainframe.winfo_reqwidth()
        assert canvas.xview() == (0.0, 1.0)
        assert not any(
            isinstance(widget, gui.tk.Scrollbar)
            and widget.cget("orient") == "horizontal"
            for widget in wrapper.tk.winfo_children()
        )
        assert canvas.yview()[1] < 1
        expanded_height = float(canvas.cget("scrollregion").split()[3])
        canvas.yview_moveto(1)
        wrapper.tk.update()
        assert wrapper.output_text.winfo_ismapped()
        assert (
            wrapper.output_frame.winfo_rooty()
            < canvas.winfo_rooty() + canvas.winfo_height()
        )
        canvas.yview_moveto(0)
        wrapper.tk.event_generate("<MouseWheel>", delta=-120)
        wrapper.tk.update()
        assert canvas.yview()[0] > 0
        wrapper.advanced_checkbox_var.set("false")
        wrapper.toggle_advanced_frame()
        wrapper.tk.update()
        assert float(canvas.cget("scrollregion").split()[3]) < expanded_height
        wrapper.advanced_checkbox_var.set("true")
        wrapper.toggle_advanced_frame()
        compose.show_frame()
        docx.show_frame()
        wrapper.tk.update()
        assert (wrapper.tk.winfo_width(), wrapper.tk.winfo_height()) == (width, 320)
        assert entry.get() == "Arial"
        assert wrapper.output_text.get("1.0", "end-1c") == "Existing output"
        wrapper.advanced_checkbox_var.set("false")
        wrapper.toggle_advanced_frame()
        wrapper.tk.geometry("1200x750")
        wrapper.tk.update()
        assert canvas.xview() == (0.0, 1.0)
        assert canvas.yview() == (0.0, 1.0)
    finally:
        wrapper.tk.destroy()


@needs_tk
def test_long_filename_keeps_window_wide_enough(tmp_path, monkeypatch):
    import argparse

    from chgksuite_tk import gui

    monkeypatch.delenv("PYAPP", raising=False)
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    try:
        wrapper.add_argument("filename")
        wrapper.tk.geometry("800x320")
        wrapper.tk.update()
        width = wrapper.tk.winfo_width()
        label = wrapper.frame.winfo_children()[0].winfo_children()[1]
        name = "W" * 240 + ".docx"
        path = (tmp_path / name).as_posix()
        monkeypatch.setattr(gui.filedialog, "askopenfilename", lambda **kwargs: path)
        gui.OpenFileDialog(label, wrapper.vars[0].var)()
        wrapper.tk.update()

        assert wrapper.vars[0].var.get() == path
        assert wrapper.tk.winfo_width() == width
        assert label.cget("text") == name
        assert wrapper.canvas.xview() == (0.0, 1.0)
    finally:
        wrapper.tk.destroy()


@needs_tk
def test_focus_scrolls_to_hidden_option(monkeypatch):
    import argparse

    from chgksuite_tk import gui

    monkeypatch.delenv("PYAPP", raising=False)
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    try:
        for i in range(16):
            wrapper.add_argument(f"--option{i}")
        wrapper.tk.geometry("720x240")
        wrapper.tk.update()
        entries = [
            widget
            for row in wrapper.frame.winfo_children()
            for widget in row.winfo_children()
            if isinstance(widget, gui.tk.Entry)
        ]
        first, last = entries[0], entries[-1]
        canvas = wrapper.canvas
        assert last.winfo_rooty() >= canvas.winfo_rooty() + canvas.winfo_height()
        last.focus_force()
        wrapper.tk.update()
        assert wrapper.tk.focus_get() == last
        assert last.winfo_rooty() + last.winfo_height() <= (
            canvas.winfo_rooty() + canvas.winfo_height()
        )
        first.focus_force()
        wrapper.tk.update()
        assert first.winfo_rooty() >= canvas.winfo_rooty()
    finally:
        wrapper.tk.destroy()
