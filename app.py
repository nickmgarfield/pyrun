"""
PYRUN - Drop a Python script, get a GUI.

Inspects a script's main() function signature, generates input widgets
from type annotations, and runs it with collected arguments.

Requirements: Python 3.10+ (for match/case, type unions). No external deps.
"""

import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import importlib.util
import inspect
import threading
import sys
import io
import os
import traceback
from pathlib import Path
from typing import get_type_hints, get_origin, get_args, Union
from types import NoneType
import persistence



# Type -> widget mapping
def is_optional(annotation):
    """Check if a type hint is Optional[X] (i.e. Union[X, None])."""
    if get_origin(annotation) is Union:
        args = get_args(annotation)
        if NoneType in args:
            return True, next(a for a in args if a is not NoneType)
    return False, annotation


def resolve_type(annotation):
    """Collapse Optional and return the core type + whether it's required."""
    if annotation is inspect.Parameter.empty:
        return str, True  # no annotation -> treat as str, required if no default
    is_opt, inner = is_optional(annotation)
    return inner, not is_opt


def resolve_list_type(annotation) -> tuple[bool, type]:
    """Return (True, inner_type) for list[str/int/float], else (False, str)."""
    origin = get_origin(annotation)
    if origin is list:
        args = get_args(annotation)
        if args and args[0] in (str, int, float):
            return True, args[0]
    return False, str



# Shared widget factories

ENTRY_STYLE = dict(
    font=("Consolas", 11),
    bg="#1A1A1A", fg="#D4D4D4", insertbackground="#D4D4D4",
    relief="flat", highlightthickness=1, highlightcolor="#444",
    highlightbackground="#333",
)

BUTTON_STYLE = dict(
    font=("Consolas", 10), relief="flat",
    activebackground="#333333", cursor="hand2",
)


def _entry(parent, var):
    return tk.Entry(parent, textvariable=var, **ENTRY_STYLE)


def _button(parent, text, command, **overrides):
    return tk.Button(parent, text=text, command=command, **{**BUTTON_STYLE, **overrides})



# Parameter widget builders

class ParameterWidget:
    """Base for a labeled parameter input."""

    def __init__(self, parent, parameter, hint_type, doc=""):
        self.parameter = parameter
        self.hint_type = hint_type
        self.frame = tk.Frame(parent, bg="#111111")
        self.frame.pack(fill="x", pady=(0, 10))

        # Label row
        label_frame = tk.Frame(self.frame, bg="#111111")
        label_frame.pack(fill="x")

        tk.Label(
            label_frame, text=parameter.name, font=("Consolas", 11, "bold"),
            fg="#D4D4D4", bg="#111111", anchor="w"
        ).pack(side="left")

        type_name = getattr(hint_type, "__name__", str(hint_type))
        tk.Label(
            label_frame, text=type_name, font=("Consolas", 9),
            fg="#5B9BD5", bg="#111111", anchor="w"
        ).pack(side="left", padx=(6, 0))

        if parameter.default is inspect.Parameter.empty:
            tk.Label(
                label_frame, text="required", font=("Consolas", 8),
                fg="#D45A5A", bg="#111111"
            ).pack(side="left", padx=(8, 0))

        if doc:
            tk.Label(
                label_frame, text=doc, font=("Consolas", 9),
                fg="#555555", bg="#111111", anchor="e"
            ).pack(side="right")

    def get_value(self):
        raise NotImplementedError


class EntryParameter(ParameterWidget):
    """Shared base for single-line text-entry parameters (str, int, float)."""

    def __init__(self, parent, parameter, hint_type, doc=""):
        super().__init__(parent, parameter, hint_type, doc)
        self.var = tk.StringVar(
            value="" if parameter.default is inspect.Parameter.empty else str(parameter.default)
        )
        _entry(self.frame, self.var).pack(fill="x", pady=(4, 0), ipady=4)


class StringParameter(EntryParameter):
    def get_value(self):
        v = self.var.get()
        if not v and self.parameter.default is not inspect.Parameter.empty:
            return self.parameter.default
        return v or None


class IntParameter(EntryParameter):
    def get_value(self):
        v = self.var.get().strip()
        if not v and self.parameter.default is not inspect.Parameter.empty:
            return self.parameter.default
        return int(v) if v else None


class FloatParameter(EntryParameter):
    def get_value(self):
        v = self.var.get().strip()
        if not v and self.parameter.default is not inspect.Parameter.empty:
            return self.parameter.default
        return float(v) if v else None


class BoolParameter(ParameterWidget):
    def __init__(self, parent, parameter, hint_type, doc=""):
        super().__init__(parent, parameter, hint_type, doc)
        default = parameter.default if parameter.default is not inspect.Parameter.empty else False
        self.var = tk.BooleanVar(value=bool(default))

        toggle_frame = tk.Frame(self.frame, bg="#111111")
        toggle_frame.pack(fill="x", pady=(4, 0))

        self.btn = _button(
            toggle_frame, text="True" if self.var.get() else "False",
            command=self._toggle, width=8,
            bg="#2A4A2A" if self.var.get() else "#2A2A2A",
            fg="#A8D8A8" if self.var.get() else "#666666",
        )
        self.btn.pack(side="left")

    def _toggle(self):
        self.var.set(not self.var.get())
        v = self.var.get()
        self.btn.config(
            text="True" if v else "False",
            bg="#2A4A2A" if v else "#2A2A2A",
            fg="#A8D8A8" if v else "#666666",
        )

    def get_value(self):
        return self.var.get()


class PathParameter(ParameterWidget):
    def __init__(self, parent, parameter, hint_type, doc=""):
        super().__init__(parent, parameter, hint_type, doc)
        self.var = tk.StringVar(
            value="" if parameter.default is inspect.Parameter.empty else str(parameter.default or "")
        )
        row = tk.Frame(self.frame, bg="#111111")
        row.pack(fill="x", pady=(4, 0))

        _entry(row, self.var).pack(side="left", fill="x", expand=True, ipady=4)

        _button(
            row, text="Browse…", command=self._browse,
            bg="#2A2A2A", fg="#999999", padx=8
        ).pack(side="right", padx=(6, 0))

    def _browse(self):
        path = filedialog.askopenfilename()
        if path:
            self.var.set(path)

    def get_value(self):
        v = self.var.get().strip()
        if not v and self.parameter.default is not inspect.Parameter.empty:
            return self.parameter.default
        return Path(v) if v else None


class ListParameter(ParameterWidget):
    """Dynamic row list for list[str], list[int], or list[float]."""

    def __init__(self, parent, parameter, hint_type, doc="", inner_type=str):
        super().__init__(parent, parameter, hint_type, doc)
        self.inner_type = inner_type
        self.rows = []  # parallel list of (frame, StringVar)

        self.rows_frame = tk.Frame(self.frame, bg="#111111")
        self.rows_frame.pack(fill="x", pady=(4, 0))

        add_row = tk.Frame(self.frame, bg="#111111")
        add_row.pack(fill="x", pady=(4, 0))
        _button(add_row, "+ Add item", self._add_row,
                bg="#1A1A1A", fg="#666666", padx=6, pady=1).pack(side="left")

        default = parameter.default
        seeds = default if default is not inspect.Parameter.empty and isinstance(default, list) else []
        for val in (seeds or [""]):
            self._add_row("" if val == "" else str(val))

    def _add_row(self, value=""):
        var = tk.StringVar(value=value)
        row = tk.Frame(self.rows_frame, bg="#111111")
        row.pack(fill="x", pady=(0, 2))
        _entry(row, var).pack(side="left", fill="x", expand=True, ipady=3)
        _button(row, "×", lambda r=row, v=var: self._remove_row(r, v),
                bg="#1A1A1A", fg="#555555", padx=6, pady=1).pack(side="right", padx=(4, 0))
        self.rows.append((row, var))

    def _remove_row(self, frame, var):
        frame.destroy()
        self.rows = [(f, v) for f, v in self.rows if v is not var]

    def restore(self, values: list):
        for frame, _ in self.rows:
            frame.destroy()
        self.rows.clear()
        for val in (values or [""]):
            self._add_row(str(val))

    def get_value(self):
        result = []
        for _, var in self.rows:
            v = var.get().strip()
            if v:
                result.append(self.inner_type(v))
        if not result:
            default = self.parameter.default
            return default if default is not inspect.Parameter.empty else []
        return result


# Map types -> widget classes
WIDGET_MAP = {
    str:   StringParameter,
    int:   IntParameter,
    float: FloatParameter,
    bool:  BoolParameter,
    Path:  PathParameter,
}



# Docstring parameter extraction
def parse_parameter_docs(docstring):
    """
    Extract parameter descriptions from a docstring.
    Supports Google, NumPy, and Sphinx styles (best effort).
    """
    docs = {}
    if not docstring:
        return docs

    lines = docstring.split("\n")
    current_parameter = None

    for line in lines:
        stripped = line.strip()
        # Sphinx style: ":param name: description"
        if stripped.startswith(":param "):
            parts = stripped[7:].split(":", 1)
            if len(parts) == 2:
                current_parameter = parts[0].strip()
                docs[current_parameter] = parts[1].strip()
            continue

        # Google / NumPy style: "name: description" or "name (type): description"
        if ":" in stripped and not stripped.startswith(":"):
            candidate = stripped.split(":")[0].strip()
            clean_name = candidate.split("(")[0].strip()
            if clean_name.isidentifier() and len(clean_name) < 30:
                desc = stripped.split(":", 1)[1].strip()
                if desc:
                    current_parameter = clean_name
                    docs[current_parameter] = desc
                    continue

    return docs



# Main application


class PyRunApp:
    def __init__(self, root):
        self.root = root
        self.root.title("PYRUN")
        self.root.geometry("680x800")
        self.root.configure(bg="#111111")
        self.root.minsize(500, 600)

        self.loaded_module = None
        self.main_fn = None
        self.parameter_widgets = []
        self.script_path = None

        self._build_ui()

    def _build_ui(self):
        # Title bar
        title_bar = tk.Frame(self.root, bg="#0A0A0A", height=36)
        title_bar.pack(fill="x")
        title_bar.pack_propagate(False)

        tk.Label(
            title_bar, text="  PYRUN", font=("Consolas", 12, "bold"),
            fg="#999999", bg="#0A0A0A"
        ).pack(side="left", padx=(8, 0))
        tk.Label(
            title_bar, text="v0.1", font=("Consolas", 9),
            fg="#444444", bg="#0A0A0A"
        ).pack(side="left", padx=(6, 0))

        py_version = f"Python {sys.version_info.major}.{sys.version_info.minor}.{sys.version_info.micro}"
        tk.Label(
            title_bar, text=py_version, font=("Consolas", 9),
            fg="#333333", bg="#0A0A0A"
        ).pack(side="right", padx=(0, 12))

        # Main content area (scrollable)
        container = tk.Frame(self.root, bg="#111111")
        container.pack(fill="both", expand=True)

        canvas = tk.Canvas(container, bg="#111111", highlightthickness=0)
        scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
        self.scroll_frame = tk.Frame(canvas, bg="#111111")

        self.scroll_frame.bind(
            "<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        canvas.create_window((0, 0), window=self.scroll_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)

        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind_all("<MouseWheel>", _on_mousewheel)

        scrollbar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)

        def _on_canvas_resize(event):
            canvas.itemconfig(canvas.find_all()[0], width=event.width)

        canvas.bind("<Configure>", _on_canvas_resize)

        self.content = tk.Frame(self.scroll_frame, bg="#111111", padx=20, pady=16)
        self.content.pack(fill="both", expand=True)

        # Open button
        self.open_btn = tk.Button(
            self.content, text="Open .py script…", font=("Consolas", 12),
            bg="#1A1A1A", fg="#888888", activebackground="#222222",
            activeforeground="#AAAAAA", relief="flat", cursor="hand2",
            command=self._open_file, padx=20, pady=16
        )
        self.open_btn.pack(fill="x", pady=(0, 8))

        tk.Label(
            self.content,
            text="Script must have a main() function with type-annotated parameters",
            font=("Consolas", 9), fg="#333333", bg="#111111"
        ).pack(pady=(0, 16))

        # Recent scripts (rebuilt when a script is loaded)
        self.recent_frame = tk.Frame(self.content, bg="#111111")
        self.recent_frame.pack(fill="x", pady=(0, 8))

        # Script info label (hidden until loaded)
        self.script_info = tk.Frame(self.content, bg="#161616")
        self.info_name = tk.Label(
            self.script_info, text="", font=("Consolas", 11, "bold"),
            fg="#E8B84B", bg="#161616", anchor="w"
        )
        self.info_name.pack(fill="x", padx=10, pady=(8, 0))
        self.info_path = tk.Label(
            self.script_info, text="", font=("Consolas", 9),
            fg="#555555", bg="#161616", anchor="w"
        )
        self.info_path.pack(fill="x", padx=10, pady=(0, 2))
        self.info_doc = tk.Label(
            self.script_info, text="", font=("Consolas", 9),
            fg="#888888", bg="#161616", anchor="w", wraplength=600, justify="left"
        )
        self.info_doc.pack(fill="x", padx=10, pady=(0, 8))

        # Section label for parameters
        self.parameters_label = tk.Label(
            self.content, text="PARAMETERS", font=("Consolas", 9, "bold"),
            fg="#555555", bg="#111111", anchor="w"
        )

        # Parameters container
        self.parameters_frame = tk.Frame(self.content, bg="#111111")

        # Run button
        self.run_btn = tk.Button(
            self.content, text="▶  Run", font=("Consolas", 13, "bold"),
            bg="#2A4A2A", fg="#A8D8A8", activebackground="#3A5A3A",
            activeforeground="#C8E8C8", relief="flat", cursor="hand2",
            command=self._run_script, pady=10
        )

        # Console output
        self.console_label = tk.Label(
            self.content, text="OUTPUT", font=("Consolas", 9, "bold"),
            fg="#555555", bg="#111111", anchor="w"
        )
        self.console = tk.Text(
            self.content, font=("Consolas", 10), bg="#0D0D0D", fg="#888888",
            insertbackground="#888888", relief="flat", height=10, wrap="word",
            highlightthickness=1, highlightcolor="#222", highlightbackground="#222",
            state="disabled"
        )

        self._refresh_recent()

    def _console_write(self, text, color="#888888"):
        self.console.config(state="normal")
        tag = f"color_{color}"
        self.console.tag_configure(tag, foreground=color)
        self.console.insert("end", text + "\n", tag)
        self.console.see("end")
        self.console.config(state="disabled")

    def _console_clear(self):
        self.console.config(state="normal")
        self.console.delete("1.0", "end")
        self.console.config(state="disabled")

    def _open_file(self):
        path = filedialog.askopenfilename(
            filetypes=[("Python files", "*.py"), ("All files", "*.*")]
        )
        if not path:
            return
        self._load_script(path)

    def _load_script(self, path):
        self.script_path = path
        persistence.push_recent(path)
        self._refresh_recent()

        # Clear previous parameters
        for w in self.parameter_widgets:
            w.frame.destroy()
        self.parameter_widgets.clear()

        # Load module
        try:
            spec = importlib.util.spec_from_file_location("user_script", path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            if not hasattr(module, "main"):
                messagebox.showerror(
                    "No main() found",
                    f"Script does not have a main() function:\n{path}"
                )
                return

            self.loaded_module = module
            self.main_fn = module.main

        except Exception as e:
            messagebox.showerror("Load error", f"Failed to load script:\n{e}")
            return

        # Show script info
        sig = inspect.signature(self.main_fn)
        docstring = inspect.getdoc(self.main_fn) or ""
        parameter_docs = parse_parameter_docs(docstring)

        # Try to get type hints (resolves string annotations)
        try:
            hints = get_type_hints(self.main_fn)
        except Exception:
            hints = {}

        filename = os.path.basename(path)
        self.info_name.config(text=f"◆  {filename}")
        self.info_path.config(text=path)

        desc = docstring.split("\n")[0] if docstring else "No description"
        self.info_doc.config(text=desc)
        self.script_info.pack(fill="x", pady=(0, 16))

        n_required = sum(
            1 for p in sig.parameters.values() if p.default is inspect.Parameter.empty
        )
        n_optional = len(sig.parameters) - n_required

        self._console_clear()
        self._console_write(f"> Loaded {filename}", "#5B9BD5")
        self._console_write(
            f"  {len(sig.parameters)} parameters inferred from main() signature", "#666666"
        )
        self._console_write(f"  {n_required} required, {n_optional} optional", "#666666")

        # Build parameter widgets
        self.parameters_label.pack(fill="x", pady=(0, 8))
        self.parameters_frame.pack(fill="x", pady=(0, 12))

        for name, parameter in sig.parameters.items():
            annotation = hints.get(name, parameter.annotation)
            doc = parameter_docs.get(name, "")

            is_list, inner_type = resolve_list_type(annotation)
            if is_list:
                type_label = list[inner_type]
                widget = ListParameter(self.parameters_frame, parameter,
                                       type_label, doc=doc, inner_type=inner_type)
            else:
                core_type, _ = resolve_type(annotation)
                widget_cls = WIDGET_MAP.get(core_type, StringParameter)
                widget = widget_cls(self.parameters_frame, parameter, core_type, doc=doc)

            self.parameter_widgets.append(widget)

        self._restore_inputs()

        # Show run button and console
        self.run_btn.pack(fill="x", pady=(0, 12))
        self.console_label.pack(fill="x", pady=(0, 4))
        self.console.pack(fill="x", pady=(0, 8))

    def _run_script(self):
        if not self.main_fn:
            return

        # Collect values
        kwargs = {}
        sig = inspect.signature(self.main_fn)

        for widget in self.parameter_widgets:
            try:
                val = widget.get_value()
            except (ValueError, TypeError) as e:
                self._console_write(
                    f"ERROR: Bad value for '{widget.parameter.name}': {e}", "#D45A5A"
                )
                return

            # Check required
            if val is None and widget.parameter.default is inspect.Parameter.empty:
                self._console_write(
                    f"ERROR: '{widget.parameter.name}' is required", "#D45A5A"
                )
                return

            if val is not None:
                kwargs[widget.parameter.name] = val

        # Show the call
        self._console_write("", "#666666")
        filename = os.path.basename(self.script_path)
        args_str = ", ".join(f"{k}={v!r}" for k, v in kwargs.items())
        self._console_write(f"> main({args_str})", "#E8B84B")
        persistence.save_inputs(self.script_path, kwargs)

        # Disable run button
        self.run_btn.config(state="disabled", text="⟳  Running…", bg="#1A2A1A", fg="#5A8F5A")

        # Run in thread so UI doesn't freeze
        def _exec():
            old_stdout = sys.stdout
            old_stderr = sys.stderr
            capture = io.StringIO()
            sys.stdout = capture
            sys.stderr = capture

            try:
                result = self.main_fn(**kwargs)
                output = capture.getvalue()
                if output:
                    self.root.after(0, self._console_write, output.rstrip(), "#888888")
                if result is not None:
                    self.root.after(0, self._console_write, f"-> {result!r}", "#7DC47A")
                self.root.after(0, self._console_write, "Done.", "#7DC47A")
            except Exception:
                output = capture.getvalue()
                if output:
                    self.root.after(0, self._console_write, output.rstrip(), "#888888")
                tb = traceback.format_exc()
                self.root.after(0, self._console_write, tb, "#D45A5A")
            finally:
                sys.stdout = old_stdout
                sys.stderr = old_stderr
                self.root.after(0, self._restore_run_btn)

        threading.Thread(target=_exec, daemon=True).start()

    def _restore_run_btn(self):
        self.run_btn.config(state="normal", text="▶  Run", bg="#2A4A2A", fg="#A8D8A8")

    # ── Recent scripts ─────────────────────────────────────────────────────

    def _refresh_recent(self):
        for w in self.recent_frame.winfo_children():
            w.destroy()

        recent = persistence.load_recent()
        if not recent:
            return

        tk.Label(
            self.recent_frame, text="RECENT", font=("Consolas", 9, "bold"),
            fg="#555555", bg="#111111", anchor="w"
        ).pack(fill="x", pady=(0, 4))

        for path in recent[:5]:
            row = tk.Frame(self.recent_frame, bg="#161616", cursor="hand2")
            row.pack(fill="x", pady=(0, 2))

            tk.Label(
                row, text=os.path.basename(path), font=("Consolas", 10, "bold"),
                fg="#D4D4D4", bg="#161616", anchor="w"
            ).pack(side="left", padx=(8, 4), pady=4)
            tk.Label(
                row, text=os.path.dirname(path), font=("Consolas", 8),
                fg="#3A3A3A", bg="#161616", anchor="w"
            ).pack(side="left", pady=4)

            for widget in [row] + row.winfo_children():
                widget.bind("<Button-1>", lambda e, p=path: self._load_script(p))

    # ── Last inputs ────────────────────────────────────────────────────────

    def _restore_inputs(self):
        saved = persistence.load_inputs(self.script_path)
        if not saved:
            return
        for widget in self.parameter_widgets:
            val = saved.get(widget.parameter.name)
            if val is None:
                continue
            if isinstance(widget, ListParameter):
                widget.restore(val if isinstance(val, list) else [val])
            elif isinstance(widget, BoolParameter):
                widget.var.set(bool(val))
                v = widget.var.get()
                widget.btn.config(
                    text="True" if v else "False",
                    bg="#2A4A2A" if v else "#2A2A2A",
                    fg="#A8D8A8" if v else "#666666",
                )
            else:
                widget.var.set(str(val))




# Entry point


def main():
    root = tk.Tk()

    # Dark title bar on Windows 10/11
    try:
        import ctypes
        root.update()
        DWMWA_USE_IMMERSIVE_DARK_MODE = 20
        hwnd = ctypes.windll.user32.GetParent(root.winfo_id())
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            hwnd, DWMWA_USE_IMMERSIVE_DARK_MODE,
            ctypes.byref(ctypes.c_int(1)), ctypes.sizeof(ctypes.c_int)
        )
    except Exception:
        pass

    app = PyRunApp(root)

    # Accept a script path as CLI argument
    if len(sys.argv) > 1 and sys.argv[1].endswith(".py"):
        root.after(100, lambda: app._load_script(sys.argv[1]))

    root.mainloop()


if __name__ == "__main__":
    main()
