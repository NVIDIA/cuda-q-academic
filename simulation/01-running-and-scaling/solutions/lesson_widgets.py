"""Use the parent lesson's live figures from this solutions folder."""
from pathlib import Path
import importlib.util

_path = Path(__file__).resolve().parents[1] / "lesson_widgets.py"
_spec = importlib.util.spec_from_file_location("_parent_lesson_widgets", _path)
_module = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
WIDGETS = _module.WIDGETS
widget_html = _module.widget_html
show_widget = _module.show_widget
if hasattr(_module, "widget_data"):
    widget_data = _module.widget_data
