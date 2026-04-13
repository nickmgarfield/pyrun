# PYRUN

Drop a Python script into it, get a form. Fill in the fields, hit Run.

No config files, no wiring. It reads your `main()` signature and builds the UI from the type annotations.

---

## How it works

PYRUN inspects the `main()` function in whatever script you open. Each annotated parameter becomes an input field — text box for strings and numbers, toggle for booleans, file browser for `Path`. Required parameters are flagged. Output from `print()` and any return value show up in the console at the bottom.

---

## Requirements

- Python 3.10+
- No external dependencies (uses `tkinter`, which ships with Python)

Install with [Poetry](https://python-poetry.org/):

```
poetry install
```

Or just run it directly if you have tkinter:

```
python app.py
```

You can also pass a script path as an argument to skip the file picker:

```
python app.py my_script.py
```

---

## Your script

Your script needs a `main()` with type annotations. For Example:

```python
def main(
    width: float,
    height: float,
    rounded_rectangle: bool = True
):
    """Calculate bead cross-sectional area.

    width: Total bead width (mm)
    height: Bead height (mm)
    rounded_rectangle: Use rounded-rectangle profile (semicircular caps)

    """
    import numpy as np
    
    if rounded_rectangle:
        return np.pi / 4 * height**2 + height * (width - height)
    else:
        return height*width
```

Supported types: `str`, `int`, `float`, `bool`, `Path`, `list[str]`, `list[int]`, `list[float]`

Unannotated parameters default to `str`. `Optional[X]` parameters are treated as optional. Parameters without a default value are marked required and will block the run if left empty.

List parameters render as a stack of individual entry fields with `+ Add item` and `×` buttons — no comma-separated strings, no parsing ambiguity.

If your docstring describes parameters (Google, NumPy, or Sphinx style), those descriptions appear as inline hints next to each field.

---

## Persistence

PYRUN remembers the last 10 scripts you opened and the last inputs you ran each one with. Recent scripts show up as clickable rows below the open button. When you reload a script, the form is pre-filled with whatever you last ran.

Cached data lives in `~/.pyrun/`.

---

## Limitations

- Only reads `main()` — other functions are ignored
- Top-level script code runs on load (same as a normal import)
- No support for `*args`, `**kwargs`, or complex types like lists or dicts
