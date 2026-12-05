"""The window has to arrive in the foreground, not behind its launcher."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _app_text() -> str:
    return (ROOT / "app" / "main.py").read_text(encoding="utf-8")


def _method(text: str, name: str) -> str:
    body = text.split(f"def {name}", 1)[1]
    return body.split("\n        def ", 1)[0]


def test_the_window_raises_itself_on_startup() -> None:
    # a fresh window can map behind the terminal that handed it off, so the
    # startup raise reuses the bring-forward trick _watch_single uses
    text = _app_text()
    assert "self.after(150, self._raise_to_front)" in text
    body = _method(text, "_raise_to_front")
    assert "self.lift()" in body
    assert "self.focus_force()" in body
    assert 'self.attributes("-topmost", True)' in body
    # raising before the first map does nothing, so it waits for the window
    assert "winfo_ismapped" in body


def test_a_second_launch_still_brings_the_running_window_forward() -> None:
    body = _method(_app_text(), "_watch_single")
    assert "self._raise_to_front()" in body


def test_the_save_dialog_defaults_to_a_timestamped_name() -> None:
    # the person's builds should not all be called installer.img: the dialog
    # offers OPN-image-<stamp>.img and the state default matches
    text = _app_text()
    assert 'initialfile=f"OPN-image-{time.strftime' in text
    state = (ROOT / "app" / "state.py").read_text(encoding="utf-8")
    assert 'f"OPN-image-{stamp}.img"' in state