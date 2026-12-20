---
name: python-testing
description: Write and run Python tests with pytest or unittest: fixtures, mocks, failing tests, coverage, Ran 0 tests
---

# Python tests (pytest and unittest)

## Quick answer
- **Run them:** `python -m pytest -q` (pytest) or `python -m unittest discover -s tests -v` (unittest), from the project folder. `python -m` makes sure the tests use the same Python (and venv) as the project.
- **"Ran 0 tests" / "collected 0 items":** the names don't match discovery. Files must be `test_*.py`, unittest classes must subclass `unittest.TestCase`, test methods start with `test`. For unittest, `tests/` needs an `__init__.py` when you use `-s tests` with imports between test files.
- **ModuleNotFoundError for the project's own code:** run from the project root with `python -m pytest`, or add an empty `conftest.py` in the root (pytest then puts the root on the path). Don't edit `sys.path` inside every test.
- **One test only:** `python -m pytest tests/test_x.py::test_name -q` or `python -m unittest tests.test_x.TestClass.test_name`.
- **Stop at the first failure and show locals:** `python -m pytest -x -l`. Re-run only what failed last time: `python -m pytest --lf`.

## Reading a failure
pytest prints the assertion with both values (`assert 3 == 2`). Read it from the bottom: the last `E` lines are the error, the line marked `>` is where it happened. A failing test is the specification: fix the code, not the test, unless the test itself contradicts the requirement (then say so and show why).

## Writing good tests
- One behaviour per test, named after it: `test_empty_file_prints_message`.
- Arrange, act, assert. Use real small inputs (a 3-line log), not mocks of your own code.
- Cover the edges the spec names: empty input, a bad line, the limit (top 3 of only 2 items).
- pytest: `tmp_path` gives a fresh folder, `capsys` captures printed output, `monkeypatch` sets env vars or attributes for one test, `pytest.raises(ValueError)` checks an error, `@pytest.mark.parametrize` runs one test over many inputs.
- unittest: `self.assertEqual/assertIn/assertRaises`, `tempfile.TemporaryDirectory()`, `unittest.mock.patch` for the network, the clock or `input()`.
- Mock only what you don't own or can't run in a test (web calls, time, randomness); mocking your own function tests the mock, not the code.

## Example (pytest)
```python
from summarize import parse_line

def test_parses_a_valid_line():
    assert parse_line("2026-12-11 22:16:03 ERROR disk full")[2] == "ERROR"

def test_bad_line_gives_none():
    assert parse_line("garbage") is None
```

## Coverage
`python -m pip install pytest-cov`, then `python -m pytest --cov=. --cov-report=term-missing`: the Missing column lists lines no test ran. Aim at the important branches, not a number.

## In VS Code and PyCharm
VS Code: Testing panel (beaker icon) > Configure Python Tests > pytest or unittest > the tests folder; it writes `.vscode/settings.json`. PyCharm: right-click the tests folder > Run 'pytest in tests'; set the default runner in Settings > Tools > Python Integrated Tools.
