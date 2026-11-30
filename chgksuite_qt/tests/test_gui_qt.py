from chgksuite_qt.gui import get_radiobutton_default


def test_radiobutton_default_uses_explicit_default():
    kwargs = {"choices": ["a", "b"], "default": "b"}

    assert get_radiobutton_default(kwargs) == "b"


def test_radiobutton_default_falls_back_when_missing():
    kwargs = {"choices": ["a", "b"]}

    assert get_radiobutton_default(kwargs) == "a"


def test_radiobutton_default_falls_back_when_none():
    kwargs = {"choices": ["a", "b"], "default": None}

    assert get_radiobutton_default(kwargs) == "a"


def test_small_window_keeps_form_accessible(monkeypatch):
    import argparse
    from types import SimpleNamespace

    from chgksuite.cli import ArgparseBuilder
    from PyQt6.QtCore import QRect

    from chgksuite_qt import gui

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("PYAPP", raising=False)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    screen = QRect(0, 0, 1600, 1000)
    monkeypatch.setattr(
        wrapper.window,
        "screen",
        lambda: SimpleNamespace(availableGeometry=lambda: screen),
    )

    def settle():
        for _ in range(5):
            wrapper.app.processEvents()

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
        wrapper.advanced_checkbox_var.setChecked(True)
        for caption, name in (
            ("Разделять на файлы по FILEBREAK", "--split_files"),
            ("Без источников", "--nosources"),
        ):
            option = next(
                box
                for box in docx.advanced_frame.findChildren(gui.QtWidgets.QCheckBox)
                if box.text() == caption
            )
            option.setChecked(True)
            assert next(v.var.get() for v in docx.vars if v.name == name) == "true"
        entry = docx.advanced_frame.findChild(gui.QtWidgets.QLineEdit)
        entry.setText("Arial")
        wrapper.output_text.setPlainText("Existing output")
        wrapper.window.show()
        settle()
        wrapper.window.resize(480, 320)
        settle()
        assert wrapper.window.height() == 320

        scroll = wrapper.window.findChild(gui.QtWidgets.QScrollArea)
        assert scroll.viewport().width() >= scroll.widget().minimumSizeHint().width()
        assert scroll.horizontalScrollBar().maximum() == 0
        assert not scroll.horizontalScrollBar().isVisible()
        assert scroll.verticalScrollBar().maximum() > 0
        expanded_height = scroll.widget().minimumSizeHint().height()
        scroll.verticalScrollBar().setValue(scroll.verticalScrollBar().maximum())
        settle()
        assert (
            scroll.viewport()
            .rect()
            .contains(
                wrapper.output_text.mapTo(
                    scroll.viewport(), wrapper.output_text.rect().bottomRight()
                )
            )
        )
        wrapper.advanced_checkbox_var.setChecked(False)
        settle()
        assert scroll.widget().minimumSizeHint().height() < expanded_height
        wrapper.advanced_checkbox_var.setChecked(True)
        compose.show_frame()
        docx.show_frame()
        settle()
        assert wrapper.window.height() > 320
        assert entry.text() == "Arial"
        assert wrapper.output_text.toPlainText() == "Existing output"
        wrapper.advanced_checkbox_var.setChecked(False)
        wrapper.window.resize(1200, 750)
        settle()
        assert scroll.horizontalScrollBar().maximum() == 0
        assert scroll.verticalScrollBar().maximum() == 0
    finally:
        wrapper.window.close()


def test_window_expands_with_selected_forms(monkeypatch):
    import argparse
    from types import SimpleNamespace

    from chgksuite.cli import ArgparseBuilder
    from PyQt6.QtCore import QRect

    from chgksuite_qt import gui

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("PYAPP", raising=False)
    monkeypatch.setattr(ArgparseBuilder, "get_default_overrides", lambda self: {})
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    screen = QRect(0, 0, 1600, 500)
    monkeypatch.setattr(
        wrapper.window,
        "screen",
        lambda: SimpleNamespace(availableGeometry=lambda: screen),
    )

    def settle():
        for _ in range(5):
            wrapper.app.processEvents()

    def select(parser, name):
        next(
            rb for value, rb in parser.subparsers_var.radio_buttons if value == name
        ).setChecked(True)
        settle()
        return next(
            p for p in parser.subparsers.parsers if p.parser.prog.endswith(" " + name)
        )

    try:
        ArgparseBuilder(wrapper, True).build()
        wrapper.window.show()
        wrapper.resize_to_contents()
        settle()
        initial_height = wrapper.window.height()
        compose = select(wrapper, "compose")
        compose_height = wrapper.window.height()
        select(compose, "docx")
        docx_height = wrapper.window.height()
        assert initial_height < compose_height < docx_height

        wrapper.advanced_checkbox_var.setChecked(True)
        settle()
        assert wrapper.window.height() > docx_height
        assert screen.contains(wrapper.window.frameGeometry())
        assert wrapper.scroll_area.verticalScrollBar().maximum() > 0
        assert not wrapper.scroll_area.horizontalScrollBar().isVisible()

        wide_size = screen.size()
        wide_width = wrapper.window.width()
        screen.setWidth(480)
        screen.setHeight(300)
        wrapper.resize_to_contents()
        settle()
        scroll = wrapper.scroll_area
        assert screen.contains(wrapper.window.frameGeometry())
        assert scroll.viewport().width() >= scroll.widget().minimumSizeHint().width()
        assert scroll.horizontalScrollBar().maximum() == 0

        screen.setSize(wide_size)
        wrapper.resize_to_contents()
        settle()
        assert wrapper.window.width() == wide_width

        wrapper.advanced_checkbox_var.setChecked(False)
        settle()
        assert wrapper.window.height() == docx_height
        assert wrapper.scroll_area.verticalScrollBar().maximum() == 0
    finally:
        wrapper.window.close()


def test_long_filename_does_not_clip_the_form(monkeypatch):
    import argparse
    from types import SimpleNamespace

    from PyQt6.QtCore import QRect

    from chgksuite_qt import gui

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("PYAPP", raising=False)
    wrapper = gui.ParserWrapper(argparse.ArgumentParser())
    name = "W" * 130 + ".docx"
    path = "C:/tmp/" + name
    monkeypatch.setattr(
        gui.QtWidgets.QFileDialog, "getOpenFileName", lambda *args: (path, "")
    )
    screen = QRect(0, 0, 1280, 800)
    monkeypatch.setattr(
        wrapper.window,
        "screen",
        lambda: SimpleNamespace(availableGeometry=lambda: screen),
    )
    try:
        wrapper.add_argument("filename")
        wrapper.window.show()
        label = next(
            widget
            for widget in wrapper.frame.findChildren(gui.QtWidgets.QLabel)
            if widget.text() == "(имя файла)"
        )
        gui.OpenFileDialog(label, wrapper.vars[0].var)()
        for _ in range(5):
            wrapper.app.processEvents()
        wrapper.resize_to_contents()
        wrapper.window.resize(320, 240)
        wrapper.app.processEvents()
        assert label.toolTip() == name
        assert label.text() != name and label.text().endswith(".docx")
        assert wrapper.vars[0].var.get() == path
        scroll = wrapper.scroll_area
        assert scroll.viewport().width() >= scroll.widget().minimumSizeHint().width()
        assert screen.contains(wrapper.window.frameGeometry())
    finally:
        wrapper.window.close()
