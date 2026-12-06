"""GameBanana mod browser window, separated from the settings shell."""

from __future__ import annotations

import io
import queue
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from gamebanana import GameBananaClient, GameBananaError, ModSummary
from mod_manager import ModError, ModStore
from theme import (
    ACCENT,
    ACCENT_DEEP,
    CARD,
    CARD_HI,
    DANGER,
    FAINT,
    INK,
    MUTED,
    STROKE,
    TEXT,
)
from ui_widgets import Card, RoundedButton, Toggle

class ModBrowserWindow(tk.Toplevel):
    """GameBanana browser and local mod library, kept separate from Sober's config."""

    PAGE_SIZE = 8

    def __init__(self, master, store: ModStore, on_close=None):
        super().__init__(master)
        self.store = store
        self.on_close = on_close
        self.client = GameBananaClient()
        self.title("GameBanana Mod Browser · AquaStrap")
        self.configure(bg=INK)
        available = max(640, self.winfo_screenheight() - 80)
        self.geometry(f"900x{min(820, available)}")
        self.minsize(760, 640)
        self.transient(master.winfo_toplevel())
        self.protocol("WM_DELETE_WINDOW", self._close)
        self.search_var = tk.StringVar()
        self.sort_var = tk.StringVar(value="Popular")
        self.status_var = tk.StringVar(value="Browse Roblox mods on GameBanana.")
        self._page = 1
        self._page_data = None
        self._records: list[ModSummary] = []
        self._loading = False
        self._installing = False
        self._thumbs: dict[int, tk.PhotoImage] = {}
        self._inbox: queue.SimpleQueue = queue.SimpleQueue()
        self._drain_job = None
        self._results_inner: tk.Frame | None = None
        self._installed_inner: tk.Frame | None = None
        self._build()
        self._drain_job = self.after(80, self._drain_inbox)
        self.after(120, self.refresh)

    # -- shell ------------------------------------------------------------
    def _build(self) -> None:
        outer = tk.Frame(self, bg=INK, padx=18, pady=14)
        outer.pack(fill="both", expand=True)
        tk.Label(outer, text="GAMEBANANA / ROBLOX", bg=INK, fg=FAINT,
                 font=("TkDefaultFont", 7, "bold")).pack(anchor="w")
        tk.Label(outer, text="Mod Browser", bg=INK, fg=TEXT,
                 font=("TkDefaultFont", 20, "bold")).pack(anchor="w")
        tk.Label(
            outer,
            text="Download community mods, normalize Windows layouts for Sober, and "
                 "stage enabled mods before launch. Archives with executables are rejected.",
            bg=INK, fg=MUTED, wraplength=760, justify="left",
            font=("TkDefaultFont", 9),
        ).pack(anchor="w", pady=(3, 12))

        search_card = Card(outer, radius=14, pad=12)
        search_card.pack(fill="x", pady=(0, 10))
        row = search_card.body
        tk.Label(row, text="Search", bg=CARD, fg=MUTED,
                 font=("TkDefaultFont", 9)).pack(side="left", padx=(2, 8))
        entry = tk.Entry(row, textvariable=self.search_var, bg=CARD_HI, fg=TEXT,
                         insertbackground=TEXT, relief="flat", width=30,
                         font=("TkDefaultFont", 9))
        entry.pack(side="left", ipady=6)
        entry.bind("<Return>", lambda _event: self.refresh())
        self._button(row, "Search", self.refresh, accent=True).pack(side="left", padx=(8, 0))
        self._button(row, "Refresh", self.refresh).pack(side="left", padx=(6, 0))
        tk.Label(row, text="Sort", bg=CARD, fg=MUTED,
                 font=("TkDefaultFont", 9)).pack(side="right", padx=(8, 4))
        sort_menu = tk.OptionMenu(row, self.sort_var, "Popular", "Newest",
                                  command=lambda _value: self.refresh())
        sort_menu.configure(bg=CARD_HI, fg=TEXT, activebackground=ACCENT_DEEP,
                            activeforeground=TEXT, relief="flat", highlightthickness=0,
                            bd=0, padx=8, pady=3, font=("TkDefaultFont", 9))
        sort_menu["menu"].configure(bg=CARD, fg=TEXT, activebackground=ACCENT_DEEP,
                                    activeforeground=TEXT, bd=0)
        sort_menu.pack(side="right")

        results_card = Card(outer, radius=14, pad=1)
        results_card.pack(fill="both", expand=True, pady=(0, 10))
        results_body = results_card.body
        head = tk.Frame(results_body, bg=CARD_HI, padx=14, pady=8)
        head.pack(fill="x")
        tk.Label(head, text="RESULTS", bg=CARD_HI, fg=MUTED,
                 font=("TkDefaultFont", 8, "bold")).pack(side="left")
        self.page_label = tk.Label(head, text="Page 1", bg=CARD_HI, fg=FAINT,
                                   font=("TkDefaultFont", 8))
        self.page_label.pack(side="right")

        holder = tk.Frame(results_body, bg=CARD)
        holder.pack(fill="both", expand=True)
        self.results_canvas = tk.Canvas(holder, bg=CARD, highlightthickness=0, bd=0,
                                        height=280)
        scrollbar = tk.Scrollbar(holder, orient="vertical", command=self.results_canvas.yview)
        self.results_canvas.configure(yscrollcommand=scrollbar.set)
        scrollbar.pack(side="right", fill="y")
        self.results_canvas.pack(side="left", fill="both", expand=True)
        self._results_inner = tk.Frame(self.results_canvas, bg=CARD)
        self._results_window = self.results_canvas.create_window(
            (0, 0), window=self._results_inner, anchor="nw",
        )
        self._results_inner.bind(
            "<Configure>",
            lambda _event: self.results_canvas.configure(
                scrollregion=self.results_canvas.bbox("all"),
            ),
        )
        self.results_canvas.bind("<Configure>", self._resize_results)
        self._bind_wheel(self.results_canvas)

        pager = tk.Frame(results_body, bg=CARD, padx=14, pady=8)
        pager.pack(fill="x")
        self.prev_button = self._small_button(pager, "‹  Previous", lambda: self._go_page(-1))
        self.prev_button.pack(side="left")
        self.next_button = self._small_button(pager, "Next  ›", lambda: self._go_page(1))
        self.next_button.pack(side="left", padx=(6, 0))

        installed_card = Card(outer, radius=14, pad=1)
        installed_card.pack(fill="x")
        installed_body = installed_card.body
        installed_head = tk.Frame(installed_body, bg=CARD_HI, padx=14, pady=8)
        installed_head.pack(fill="x")
        tk.Label(installed_head, text="INSTALLED MODS", bg=CARD_HI, fg=MUTED,
                 font=("TkDefaultFont", 8, "bold")).pack(side="left")
        tk.Label(installed_head, text="priority ↑ applies later · uninstall below",
                 bg=CARD_HI, fg=FAINT,
                 font=("TkDefaultFont", 8)).pack(side="right")
        installed_holder = tk.Frame(installed_body, bg=CARD)
        installed_holder.pack(fill="x")
        self.installed_canvas = tk.Canvas(installed_holder, bg=CARD,
                                         highlightthickness=0, bd=0, height=170)
        installed_scroll = tk.Scrollbar(installed_holder, orient="vertical",
                                        command=self.installed_canvas.yview)
        self.installed_canvas.configure(yscrollcommand=installed_scroll.set)
        installed_scroll.pack(side="right", fill="y")
        self.installed_canvas.pack(side="left", fill="both", expand=True)
        self._installed_inner = tk.Frame(self.installed_canvas, bg=CARD)
        self._installed_window = self.installed_canvas.create_window(
            (0, 0), window=self._installed_inner, anchor="nw",
        )
        self._installed_inner.bind(
            "<Configure>",
            lambda _event: self.installed_canvas.configure(
                scrollregion=self.installed_canvas.bbox("all"),
            ),
        )
        self.installed_canvas.bind("<Configure>", self._resize_installed)
        self._bind_wheel(self.installed_canvas)

        status_row = tk.Frame(outer, bg=INK)
        status_row.pack(fill="x", pady=(10, 0))
        self.status_label = tk.Label(status_row, textvariable=self.status_var, bg=INK,
                                     fg=MUTED, font=("TkDefaultFont", 8),
                                     wraplength=700, justify="left")
        self.status_label.pack(side="left", fill="x", expand=True)
        self._small_button(status_row, "Close", self._close).pack(side="right")
        self._render_installed()

    def _button(self, parent, text: str, command, accent: bool = False) -> RoundedButton:
        return RoundedButton(parent, text, command, "accent" if accent else "ghost")

    def _small_button(self, parent, text: str, command) -> tk.Button:
        return tk.Button(parent, text=text, command=command, bg=CARD_HI, fg=TEXT,
                         activebackground=ACCENT_DEEP, activeforeground=TEXT,
                         relief="flat", bd=0, padx=9, pady=4, cursor="hand2",
                         font=("TkDefaultFont", 8, "bold"))

    def _resize_results(self, event) -> None:
        self.results_canvas.itemconfigure(self._results_window, width=event.width)

    def _resize_installed(self, event) -> None:
        self.installed_canvas.itemconfigure(self._installed_window, width=event.width)

    def _bind_wheel(self, canvas) -> None:
        canvas.bind("<Button-4>", lambda _event: canvas.yview_scroll(-3, "units"))
        canvas.bind("<Button-5>", lambda _event: canvas.yview_scroll(3, "units"))
        canvas.bind("<MouseWheel>",
                    lambda event: canvas.yview_scroll(-3 if event.delta > 0 else 3, "units"))

    def _set_status(self, message: str, error: bool = False) -> None:
        self.status_var.set(message)
        try:
            self.status_label.configure(fg=DANGER if error else MUTED)
        except (AttributeError, tk.TclError):
            pass

    # -- browsing ---------------------------------------------------------
    def refresh(self, page: int = 1) -> None:
        if self._loading:
            return
        self._loading = True
        self._page = max(1, int(page))
        self._set_status(f"Loading GameBanana mods · page {self._page}…")
        sort = "newest" if self.sort_var.get() == "Newest" else "popular"
        query = self.search_var.get().strip()
        threading.Thread(
            target=self._fetch, args=(query, sort, self._page), daemon=True,
        ).start()

    def _fetch(self, query: str, sort: str, page: int) -> None:
        data = None
        error = None
        try:
            data = self.client.browse(query, sort=sort, page=page,
                                      per_page=self.PAGE_SIZE)
        except (GameBananaError, OSError, ValueError) as exc:
            error = str(exc)
        self._inbox.put(("browse", data, error))

    def _show_page(self, data, error: str | None) -> None:
        self._loading = False
        if error:
            self._set_status(error, True)
            return
        if data is None:
            self._set_status("GameBanana returned no results.", True)
            return
        self._page_data = data
        self._records = data.items
        self.page_label.configure(text=f"Page {data.page} · {data.record_count} mods")
        total_pages = max(1, (data.record_count + data.per_page - 1) // data.per_page)
        self.prev_button.configure(state="normal" if data.page > 1 else "disabled")
        self.next_button.configure(state="normal" if data.has_next else "disabled")
        self.page_label.configure(text=f"Page {data.page} / {total_pages} · {data.record_count} mods")
        self._render_results()
        self._set_status(f"Showing {len(data.items)} mods. Select Install to add one.")

    def _go_page(self, delta: int) -> None:
        if self._page_data is None or self._loading:
            return
        if delta < 0 and self._page_data.page <= 1:
            return
        if delta > 0 and not self._page_data.has_next:
            return
        self.refresh(self._page_data.page + delta)

    def _render_results(self) -> None:
        if self._results_inner is None:
            return
        for child in self._results_inner.winfo_children():
            child.destroy()
        if not self._records:
            tk.Label(self._results_inner, text="No mods matched that search.", bg=CARD,
                     fg=MUTED, font=("TkDefaultFont", 10)).pack(pady=30)
            return
        for summary in self._records:
            self._result_row(summary)
        try:
            self.results_canvas.yview_moveto(0)
        except tk.TclError:
            pass

    def _result_row(self, summary: ModSummary) -> None:
        row = tk.Frame(self._results_inner, bg=CARD, highlightbackground=STROKE,
                       highlightthickness=1)
        row.pack(fill="x", padx=8, pady=4)
        thumb = tk.Canvas(row, width=112, height=63, bg=CARD_HI, highlightthickness=0, bd=0)
        thumb.pack(side="left", padx=10, pady=10)
        thumb.create_text(56, 31, text="GB", fill=FAINT,
                          font=("TkDefaultFont", 11, "bold"))
        self._load_thumb(summary, thumb)
        text = tk.Frame(row, bg=CARD)
        text.pack(side="left", fill="x", expand=True, pady=8)
        tk.Label(text, text=summary.name, bg=CARD, fg=TEXT, anchor="w",
                 justify="left", wraplength=390,
                 font=("TkDefaultFont", 10, "bold")).pack(anchor="w")
        meta = summary.author or "Unknown author"
        if summary.category:
            meta += f"  ·  {summary.category}"
        tk.Label(text, text=meta, bg=CARD, fg=MUTED, anchor="w",
                 font=("TkDefaultFont", 8)).pack(anchor="w", pady=(2, 0))
        extra = []
        if summary.version:
            extra.append(f"v{summary.version}")
        if summary.likes:
            extra.append(f"♥ {summary.likes}")
        if summary.obsolete:
            extra.append("obsolete")
        if extra:
            tk.Label(text, text="  ·  ".join(extra), bg=CARD, fg=FAINT, anchor="w",
                     font=("TkDefaultFont", 8)).pack(anchor="w", pady=(2, 0))
        actions = tk.Frame(row, bg=CARD)
        actions.pack(side="right", padx=10, pady=10)
        installed = self.store.get(str(summary.id)) is not None
        label = "Reinstall" if installed else "Install"
        self._button(actions, label, lambda: self._install(summary), accent=not installed).pack()
        if installed:
            tk.Label(actions, text="In library", bg=CARD, fg=ACCENT,
                     font=("TkDefaultFont", 7, "bold")).pack(pady=(2, 0))
            self._button(
                actions, "Uninstall",
                lambda: self._remove(str(summary.id), summary.name), danger=True,
            ).pack(pady=(4, 0))

    def _load_thumb(self, summary: ModSummary, canvas: tk.Canvas) -> None:
        if not summary.thumbnail_url:
            return

        def work() -> None:
            data = b""
            try:
                data = self.client.image(summary.thumbnail_url)
            except (GameBananaError, OSError):
                return
            self._inbox.put(("thumb", canvas, data))

        threading.Thread(target=work, daemon=True).start()

    def _apply_thumb(self, canvas: tk.Canvas, data: bytes) -> None:
        try:
            if not canvas.winfo_exists():
                return
            from PIL import Image, ImageTk
        except (ImportError, tk.TclError):
            return
        try:
            with Image.open(io.BytesIO(data)) as source:
                image = source.convert("RGB")
                image.thumbnail((112, 63))
                photo = ImageTk.PhotoImage(image)
            canvas.delete("all")
            canvas.create_image(56, 31, image=photo)
            canvas.image = photo  # keep the Tk image alive
        except (OSError, ValueError, tk.TclError):
            return

    # -- installing -------------------------------------------------------
    def _install(self, summary: ModSummary) -> None:
        if self._installing:
            self._set_status("Another mod is still installing.", True)
            return
        self._installing = True
        self._set_status(f"Downloading {summary.name}…")

        def work() -> None:
            record = None
            error = None
            try:
                with tempfile.TemporaryDirectory(prefix="aquastrap-download-") as temp:
                    downloaded = self.client.download_archive(summary.id, Path(temp))
                    record = self.store.install_archive(
                        downloaded.path,
                        mod_id=summary.id,
                        name=summary.name,
                        author=summary.author,
                        version=summary.version,
                        profile_url=summary.profile_url,
                        thumbnail_url=summary.thumbnail_url,
                    )
            except (GameBananaError, ModError, OSError, ValueError) as exc:
                error = str(exc)
            self._inbox.put(("install", record, error))

        threading.Thread(target=work, daemon=True).start()

    def _installed(self, record, error: str | None) -> None:
        self._installing = False
        if error:
            self._set_status(f"Install failed: {error}", True)
            return
        self._set_status(
            f"Installed {record.name}. Use Uninstall on its card or in Installed Mods below. "
            "Mods are staged when Sober launches."
        )
        self._render_installed()
        self._render_results()

    # -- installed library ------------------------------------------------
    def _render_installed(self) -> None:
        if self._installed_inner is None:
            return
        for child in self._installed_inner.winfo_children():
            child.destroy()
        records = self.store.list()
        if not records:
            tk.Label(self._installed_inner, text="No mods installed yet.", bg=CARD,
                     fg=MUTED, font=("TkDefaultFont", 9)).pack(pady=18)
            return
        for record in records:
            row = tk.Frame(self._installed_inner, bg=CARD)
            row.pack(fill="x", padx=12, pady=4)
            info = tk.Frame(row, bg=CARD)
            info.pack(side="left", fill="x", expand=True)
            title = record.name
            tk.Label(info, text=title, bg=CARD, fg=TEXT, anchor="w",
                     font=("TkDefaultFont", 9, "bold")).pack(anchor="w")
            parts = [record.author or "Unknown author", f"priority {record.priority}"]
            if record.fflags:
                parts.append(f"{len(record.fflags)} FastFlags")
            tk.Label(info, text="  ·  ".join(parts), bg=CARD, fg=FAINT, anchor="w",
                     font=("TkDefaultFont", 8)).pack(anchor="w", pady=(1, 0))
            controls = tk.Frame(row, bg=CARD)
            controls.pack(side="right")
            var = tk.BooleanVar(value=record.enabled)
            Toggle(controls, var, command=lambda rid=record.id, value=var: self._toggle(rid, value)).pack(
                side="left", padx=(0, 8),
            )
            self._small_button(controls, "↑", lambda rid=record.id: self._move(rid, -1)).pack(side="left")
            self._small_button(controls, "↓", lambda rid=record.id: self._move(rid, 1)).pack(
                side="left", padx=(4, 0),
            )
            self._small_button(controls, "Uninstall", lambda rid=record.id, name=title: self._remove(rid, name)).pack(
                side="left", padx=(8, 0),
            )

    def _toggle(self, mod_id: str, value: tk.BooleanVar) -> None:
        try:
            record = self.store.set_enabled(mod_id, value.get())
        except (ModError, OSError) as error:
            self._set_status(str(error), True)
            return
        if record is not None:
            self._set_status(
                f"{record.name} {'enabled' if record.enabled else 'disabled'}; "
                "staged when Sober launches."
            )

    def _move(self, mod_id: str, delta: int) -> None:
        try:
            self.store.move(mod_id, delta)
        except (ModError, OSError) as error:
            self._set_status(str(error), True)
            return
        self._render_installed()

    def _remove(self, mod_id: str, name: str) -> None:
        if not messagebox.askyesno(
            "Uninstall mod",
            f"Uninstall {name} from the local mod library?\n\n"
            "Its asset-overlay files are cleared the next time Sober launches.",
            parent=self,
        ):
            return
        try:
            self.store.remove(mod_id)
        except (ModError, OSError) as error:
            self._set_status(str(error), True)
            return
        self._set_status(
            f"Uninstalled {name}. Its overlay files are cleared the next time Sober launches."
        )
        self._render_installed()
        self._render_results()

    def _drain_inbox(self) -> None:
        self._drain_job = None
        try:
            while True:
                try:
                    kind, first, second = self._inbox.get_nowait()
                except queue.Empty:
                    break
                if kind == "browse":
                    self._show_page(first, second)
                elif kind == "thumb":
                    self._apply_thumb(first, second)
                elif kind == "install":
                    self._installed(first, second)
        except tk.TclError:
            return
        try:
            self._drain_job = self.after(80, self._drain_inbox)
        except tk.TclError:
            self._drain_job = None

    def _close(self) -> None:
        job, self._drain_job = self._drain_job, None
        if job is not None:
            try:
                self.after_cancel(job)
            except tk.TclError:
                pass
        callback = self.on_close
        self.on_close = None
        try:
            self.destroy()
        except tk.TclError:
            pass
        if callback is not None:
            callback()


