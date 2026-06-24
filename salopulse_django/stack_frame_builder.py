"""Build structured stack frames from a Python exception.

Mirrors the intent of Ruby Salopulse::StackFrameBuilder, producing the contract's
``stack_frames`` shape: filename, lineno, function, abs_path, context_line, in_app.
"""

import os
import traceback

MAX_FRAMES = 50
FRAMEWORK_MARKERS = (
    os.sep + "site-packages" + os.sep,
    os.sep + "dist-packages" + os.sep,
    os.sep + "lib" + os.sep + "python",
)


def build(exc, app_root=None):
    if exc is None:
        return []

    root = os.path.abspath(str(app_root)) if app_root else None
    tb = getattr(exc, "__traceback__", None)
    frames = traceback.extract_tb(tb)[:MAX_FRAMES] if tb is not None else []

    result = []
    for frame in frames:
        abs_path = os.path.abspath(frame.filename) if frame.filename else frame.filename
        in_app = _in_app(abs_path, root)
        result.append(
            {
                "filename": _relative(abs_path, root),
                "lineno": frame.lineno or 0,
                "function": frame.name,
                "abs_path": abs_path,
                "context_line": frame.line if frame.line else None,
                "in_app": in_app,
            }
        )
    return result


def format_traceback(exc):
    if exc is None:
        return ""
    return "".join(
        traceback.format_exception(type(exc), exc, getattr(exc, "__traceback__", None))
    )


def _in_app(path, root):
    if not path:
        return False
    if any(marker in path for marker in FRAMEWORK_MARKERS):
        return False
    if root is None:
        return True
    return os.path.abspath(path).startswith(root)


def _relative(path, root):
    if not path or root is None:
        return path
    expanded = os.path.abspath(path)
    if not expanded.startswith(root):
        return path
    return os.path.relpath(expanded, root)
