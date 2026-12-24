"""Lightweight import/structure smoke test run in the Windows Actions build."""
import inspect
from neuroresearch.app import MainWindow, main

required = ("on_fetched", "on_failed", "on_analyzed", "refresh", "analyze_article", "make_ideas")
for name in required:
    method = getattr(MainWindow, name, None)
    assert callable(method), f"MainWindow.{name} is missing or not callable"

# Catch accidental duplicate/misplaced slots in the class source.
source = inspect.getsource(MainWindow)
for name in ("on_fetched", "on_failed", "on_analyzed"):
    assert source.count(f"def {name}(") == 1, f"Duplicate or missing {name} method"
assert callable(main)
print("NeuroResearch AI smoke check passed: entry point and Qt slots are present.")
