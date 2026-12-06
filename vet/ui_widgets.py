"""Shared AquaStrap canvas widgets used by the settings pages and mod browser."""

from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

from theme import (
    ACCENT,
    ACCENT_DEEP,
    CARD,
    CARD_HI,
    INK,
    STROKE,
    gradient_round_rect,
    mix,
    round_rect,
    tween,
)

BUTTON_VARIANTS = {
    "accent": {
        "top": "#63d2fb", "bottom": "#2799cf",
        "hover_top": "#8bdeff", "hover_bottom": "#39b9ee",
        "rim": "#a5e9ff", "rim_hover": "#d9f6ff",
        "fg": "#03131e", "bold": True,
    },
    "soft": {
        "top": "#173650", "bottom": "#0c2033",
        "hover_top": "#1f4d6c", "hover_bottom": "#123350",
        "rim": "#2b5c7a", "rim_hover": "#418ab1",
        "fg": "#86dcff", "bold": True,
    },
    "ghost": {
        "top": "#152a40", "bottom": "#0a1828",
        "hover_top": "#1d3a55", "hover_bottom": "#112738",
        "rim": "#25405a", "rim_hover": "#3b7091",
        "fg": "#e9f4ff", "bold": False,
    },
    "danger": {
        "top": "#4d1e2b", "bottom": "#34121d",
        "hover_top": "#632837", "hover_bottom": "#481925",
        "rim": "#713043", "rim_hover": "#93435a",
        "fg": "#ffc1cc", "bold": False,
    },
}

class Toggle(tk.Canvas):
    """Compact switch that sits quietly on the cards instead of glowing."""

    WIDTH = 42
    HEIGHT = 22

    def __init__(self, master, variable: tk.BooleanVar, command=None):
        parent_bg = master.cget("bg")
        super().__init__(master, width=self.WIDTH, height=self.HEIGHT, bg=parent_bg,
                         highlightthickness=0, bd=0, cursor="hand2")
        self.variable = variable
        self.command = command
        self._pos = 1.0 if variable.get() else 0.0
        self._hover = 0.0
        self.bind("<Button-1>", self._click)
        self.bind("<Enter>", lambda _event: self._animate_hover(1.0))
        self.bind("<Leave>", lambda _event: self._animate_hover(0.0))
        self.bind("<Configure>", lambda _event: self._draw())
        variable.trace_add("write", self._on_variable)
        self._draw()

    def _click(self, _event=None):
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()

    def _on_variable(self, *_args):
        target = 1.0 if self.variable.get() else 0.0
        start = self._pos

        def step(t: float) -> None:
            self._pos = start + (target - start) * t
            self._draw()

        tween(self, "knob", 6, 16, step)

    def _animate_hover(self, target: float) -> None:
        start = self._hover

        def step(t: float) -> None:
            self._hover = start + (target - start) * t
            self._draw()

        tween(self, "hover", 5, 14, step)

    def _draw(self) -> None:
        self.delete("all")
        on = self._pos
        track = mix("#15283b", ACCENT_DEEP, on)
        if self._hover:
            track = mix(track, ACCENT, 0.10 * self._hover)
        edge = mix(track, "#ffffff", 0.10 + 0.06 * on)
        round_rect(self, 2, 3, 40, 19, 5, fill=track, outline=edge, width=1)

        knob_x = 10.2 + 21.6 * on
        self.create_oval(
            knob_x - 6, 7, knob_x + 6, 18,
            fill=mix(track, INK, 0.45), outline="",
        )
        knob = mix("#9ab2c9", "#eef7ff", on)
        if self._hover:
            knob = mix(knob, "#ffffff", 0.18 * self._hover)
        self.create_oval(
            knob_x - 5.2, 6, knob_x + 5.2, 16.4,
            fill=knob, outline=mix(knob, INK, 0.22),
        )


class RoundedButton(tk.Canvas):
    """Gradient button with an inner rim light, soft shadow, and press feedback."""

    def __init__(self, master, text: str, command, variant: str = "ghost"):
        spec = BUTTON_VARIANTS.get(variant, BUTTON_VARIANTS["ghost"])
        self._font = tkfont.Font(font=("TkDefaultFont", 9, "bold" if spec["bold"] else "normal"))
        width = max(88, self._font.measure(text) + 38)
        super().__init__(master, width=width, height=36, bg=master.cget("bg"),
                         highlightthickness=0, bd=0, cursor="hand2")
        self._spec = spec
        self._parent_bg = master.cget("bg")
        self.text = text
        self.command = command
        self._level = 0.0
        self._hovering = False
        self._pressed = False
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.bind("<Configure>", lambda _event: self._draw())
        self._draw()

    def _on_enter(self, _event=None) -> None:
        self._hovering = True
        self._animate(1.0)

    def _on_leave(self, _event=None) -> None:
        self._hovering = False
        self._pressed = False
        self._animate(0.0)

    def _on_press(self, _event=None) -> None:
        self._pressed = True
        self._draw()

    def _on_release(self, _event=None) -> None:
        pressed = self._pressed
        self._pressed = False
        self._draw()
        if pressed and self._hovering and self.command:
            self.command()

    def _animate(self, target: float) -> None:
        start = self._level

        def step(t: float) -> None:
            self._level = start + (target - start) * t
            self._draw()

        tween(self, "hover", 6, 14, step)

    def _draw(self) -> None:
        self.delete("all")
        width = max(self.winfo_width(), int(self.cget("width")), 40)
        height = 36
        spec = self._spec
        level = self._level
        press = 1 if self._pressed else 0
        top_y = 1 + press
        bottom_y = height - 3 + press
        top = mix(spec["top"], spec["hover_top"], level)
        bottom = mix(spec["bottom"], spec["hover_bottom"], level)
        if self._pressed:
            top = mix(top, "#000000", 0.16)
            bottom = mix(bottom, "#000000", 0.12)
        round_rect(self, 2, top_y + 2, width - 2, bottom_y + 2, 10,
                   fill=mix(self._parent_bg, "#000000", 0.55), outline="")
        gradient_round_rect(self, 1, top_y, width - 1, bottom_y, 10, top, bottom)
        round_rect(self, 2, top_y + 1, width - 2, bottom_y - 1, 9, fill="",
                   outline=mix(spec["rim"], spec["rim_hover"], level), width=1)
        self.create_text(width / 2, (top_y + bottom_y) / 2, text=self.text,
                         fill=spec["fg"], font=self._font)


class Card(tk.Frame):
    """Rounded panel that hosts ordinary widgets in a transparent-looking body."""

    def __init__(self, master, *, radius: int = 16, pad: int = 0, bg: str = CARD):
        parent_bg = master.cget("bg")
        super().__init__(master, bg=parent_bg)
        self.radius = radius
        self.pad = pad
        self.fill = bg
        self.canvas = tk.Canvas(self, bg=parent_bg, highlightthickness=0, bd=0, width=1, height=40)
        self.canvas.pack(fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=bg)
        self._window = self.canvas.create_window(pad, pad, window=self.body, anchor="nw")
        self._shape = None
        self.canvas.bind("<Configure>", self._on_canvas)
        self.body.bind("<Configure>", self._on_body)

    def _on_body(self, _event=None) -> None:
        wanted = self.body.winfo_reqheight() + self.pad * 2
        if abs(int(self.canvas.cget("height")) - wanted) >= 1:
            self.canvas.configure(height=wanted)

    def _on_canvas(self, event) -> None:
        self.canvas.itemconfigure(self._window, width=max(1, event.width - self.pad * 2))
        self._draw(event.width, event.height)

    def _draw(self, width: int, height: int) -> None:
        if width < 4 or height < 4:
            return
        if self._shape is not None:
            self.canvas.delete(self._shape)
        self._shape = round_rect(self.canvas, 1, 1, width - 1, height - 1, self.radius,
                                 fill=self.fill, outline=STROKE, width=1)
        self.canvas.tag_lower(self._shape)


