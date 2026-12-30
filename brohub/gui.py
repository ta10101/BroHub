"""The BroHub window. Docker work runs on threads; only the main thread touches widgets."""
from __future__ import annotations

import queue
import sys
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Any, Callable

from . import APP_NAME, __version__, config, nodes
from .unyt import KeyProblem, parse_public_key, shorten

GREEN, AMBER, RED, GREY = "#15803d", "#b45309", "#b91c1c", "#6b7280"
REFRESH_MS = 6000
DOCKER_URL = "https://docs.docker.com/get-started/get-docker/"

TUNNEL_WARNING = (
    "Wind Tunnel lets the Holochain team run performance tests on this computer.\n\n"
    "To do that it needs what is effectively full (root) access to the system Docker runs on. "
    "Holochain recommends a dedicated computer with nothing else in Docker, "
    "not one holding personal or work files.\n\n"
    "Your node name, and your Unyt public key if you added one, will be visible on a public status page."
)


TERMS_INTRO = (
    "Running Wind Tunnel makes this computer available to the Holochain Foundation for testing. "
    "The Foundation runs a programme that pays HoloFuel for this, under its own terms."
)
PAYMENT_NOTICE = (
    "Payment is not confirmed for BroHub. This is a community app, and the terms describe nodes that run "
    "Holo's own software. The Foundation decides who is paid."
)


class TermsDialog(tk.Toplevel):
    """Asks for acceptance of the Wind Tunnel terms. `accepted` is True only after an explicit yes."""

    def __init__(self, parent: tk.Tk, key: str):
        super().__init__(parent)
        self.accepted = False
        self.title("Wind Tunnel terms")
        self.transient(parent)
        self.resizable(False, False)
        wrap = int(500 * max(parent.winfo_fpixels("1i") / 96, 1))
        box = ttk.Frame(self, padding=20)
        box.pack(fill="both", expand=True)

        def text(content: str, **kw) -> None:
            ttk.Label(box, text=content, wraplength=wrap, justify="left", **kw).pack(anchor="w", pady=(0, 12))

        text(TERMS_INTRO)
        text(PAYMENT_NOTICE, foreground=AMBER)
        if key:
            text(f"Your payment address:\n{key}\nIt must be your HoloFuel address from Unyt. Payments to a wrong address cannot be reversed.")
        else:
            text("You have not saved a Unyt key, so nothing can be paid to you.")
        links = ttk.Frame(box)
        links.pack(anchor="w", pady=(0, 12))
        for label, url in ((f"Read the Wind Tunnel terms (version {config.TUNNEL_TERMS_VERSION})", config.TUNNEL_TERMS_URL),
                           ("Read the HoloFuel terms", config.PLATFORM_TERMS_URL)):
            ttk.Button(links, text=label, command=lambda u=url: webbrowser.open(u)).pack(side="left", padx=(0, 8))
        text("By accepting you confirm that you are 18 or over and have read and accept both sets of terms"
             + (", and that the payment address is yours." if key else "."))
        self.choice = tk.BooleanVar(self, value=False)
        ttk.Checkbutton(box, text="I accept", variable=self.choice, command=self._changed).pack(anchor="w", pady=(0, 14))
        row = ttk.Frame(box)
        row.pack(anchor="e")
        self.go = ttk.Button(row, text="Continue", command=self._accept)
        self.go.state(["disabled"])
        self.go.pack(side="left", padx=(0, 8))
        cancel = ttk.Button(row, text="Cancel", command=self.destroy)
        cancel.pack(side="left")
        self.bind("<Escape>", lambda _e: self.destroy())
        self.update_idletasks()
        x = parent.winfo_rootx() + (parent.winfo_width() - self.winfo_reqwidth()) // 2
        self.geometry(f"+{max(x, 0)}+{max(parent.winfo_rooty(), 0)}")
        self.wait_visibility()
        self.grab_set()
        cancel.focus_set()

    def _changed(self) -> None:
        self.go.state(["!disabled" if self.choice.get() else "disabled"])

    def _accept(self) -> None:
        if self.choice.get():
            self.accepted = True
            self.destroy()


class App:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.docker = nodes.Docker()
        self.settings = config.load()
        self.results: queue.Queue[Callable[[], None]] = queue.Queue()
        self.busy = False
        self.refreshing = False
        self.docker_ok = False
        self.running = {nodes.EDGE: False, nodes.TUNNEL: False}

        root.title(APP_NAME)
        try:
            self.icon = tk.PhotoImage(file=Path(__file__).parent.parent / "assets" / "icon.png")
            root.iconphoto(True, self.icon)
        except tk.TclError:
            pass  # the icon is only decoration
        # Sizes are for a 96 dpi screen; scale them so nothing is cut off on high-dpi displays.
        scale = max(root.winfo_fpixels("1i") / 96, 1)
        width = min(int(700 * scale), root.winfo_screenwidth())
        height = min(int(640 * scale), int(root.winfo_screenheight() * 0.88))
        root.geometry(f"{width}x{height}")
        root.minsize(min(int(620 * scale), width), min(int(620 * scale), height))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._build()
        self._show_key()
        self._update_buttons()
        root.after(50, self._drain)
        root.after(100, self._refresh_loop)

    # ---- layout -------------------------------------------------------------
    def _build(self) -> None:
        head = ttk.Frame(self.root, padding=(16, 12, 16, 4))
        head.pack(fill="x")
        ttk.Label(head, text=APP_NAME, font=("TkDefaultFont", 18, "bold")).pack(side="left")
        self.docker_label = ttk.Label(head, text="Checking Docker…", foreground=GREY)
        self.docker_label.pack(side="right")
        self.docker_button = ttk.Button(head, text="Get Docker", command=lambda: webbrowser.open(DOCKER_URL))

        self.activity = ttk.Label(self.root, text="Ready", padding=(16, 6))
        self.activity.pack(side="bottom", fill="x")
        self.progress = ttk.Progressbar(self.root, mode="indeterminate")

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=12, pady=6)
        home, advanced, log = (ttk.Frame(self.tabs, padding=12) for _ in range(3))
        self.tabs.add(home, text="My nodes")
        self.tabs.add(advanced, text="Advanced")
        self.tabs.add(log, text="Activity")
        self._build_home(home)
        self._build_advanced(advanced)

        self.log_text = tk.Text(log, wrap="word", state="disabled", height=10, relief="flat")
        bar = ttk.Scrollbar(log, command=self.log_text.yview)
        self.log_text.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.log_text.pack(fill="both", expand=True)

    def _text(self, parent, text: str, **kw) -> ttk.Label:
        label = ttk.Label(parent, text=text, justify="left", **kw)
        label.pack(anchor="w", fill="x", pady=(0, 6))
        label.bind("<Configure>", lambda e: label.configure(wraplength=max(e.width - 4, 200)))
        return label

    def _card(self, parent, title: str) -> ttk.LabelFrame:
        card = ttk.LabelFrame(parent, text=title, padding=12)
        card.pack(fill="x", pady=(0, 10))
        return card

    def _build_home(self, tab) -> None:
        card = self._card(tab, "1. Your Unyt account (optional)")
        self._text(card, "Paste your Unyt public key so your nodes are linked to you. "
                         "Never paste a password, private key or recovery phrase.")
        row = ttk.Frame(card)
        row.pack(fill="x")
        self.key_var = tk.StringVar()
        self.key_entry = ttk.Entry(row, textvariable=self.key_var)
        self.key_entry.pack(side="left", fill="x", expand=True)
        self.key_entry.bind("<Return>", lambda _e: self.save_key())
        self.save_key_button = ttk.Button(row, text="Save key", command=self.save_key)
        self.save_key_button.pack(side="left", padx=(8, 0))
        self.remove_key_button = ttk.Button(row, text="Remove", command=self.remove_key)
        self.remove_key_button.pack(side="left", padx=(8, 0))
        self.key_label = self._text(card, "")
        self.key_label.pack_configure(pady=(6, 0))

        card = self._card(tab, "2. Edge node")
        self._text(card, "Hosts Holochain apps. Runs in its own container, without special access to your computer.")
        self.edge_label = self._text(card, "Not running", foreground=GREY)
        row = ttk.Frame(card)
        row.pack(fill="x")
        self.edge_start = ttk.Button(row, text="Start edge node", command=self.start_edge)
        self.edge_stop = ttk.Button(row, text="Stop", command=lambda: self.stop(nodes.EDGE, "edge node"))
        self.edge_logs = ttk.Button(row, text="Show log", command=lambda: self.show_logs(nodes.EDGE))
        for button in (self.edge_start, self.edge_stop, self.edge_logs):
            button.pack(side="left", padx=(0, 8))

        card = self._card(tab, "3. Wind Tunnel (dedicated computers only)")
        self._text(card, "Lends this computer to Holochain's performance tests. It needs full access to the system "
                         "Docker runs on, so do not use it on a computer with personal or work files.")
        self._text(card, "Payment to your Unyt account is not confirmed for nodes started with BroHub.",
                   foreground=AMBER)
        self.tunnel_label = self._text(card, "Not running", foreground=GREY)
        row = ttk.Frame(card)
        row.pack(fill="x")
        self.tunnel_start = ttk.Button(row, text="Start Wind Tunnel…", command=self.start_tunnel)
        self.tunnel_stop = ttk.Button(row, text="Stop", command=lambda: self.stop(nodes.TUNNEL, "Wind Tunnel"))
        self.tunnel_logs = ttk.Button(row, text="Show log", command=lambda: self.show_logs(nodes.TUNNEL))
        self.tunnel_page = ttk.Button(
            row, text="Status page", command=lambda: webbrowser.open(nodes.status_url(self.settings.hostname)))
        for button in (self.tunnel_start, self.tunnel_stop, self.tunnel_logs, self.tunnel_page):
            button.pack(side="left", padx=(0, 8))

    def _build_advanced(self, tab) -> None:
        self._text(tab, "Most people can leave these alone. Changes apply the next time you start a node.")
        s = self.settings
        self.fields: dict[str, tk.StringVar] = {}
        for name, label, value in (
            ("hostname", "Node name (public on the Wind Tunnel page)", s.hostname),
            ("collector_url", "Unyt log collector address, from Unyt or Holo (https://…)", s.collector_url),
            ("edge_image", "Edge node image", s.edge_image),
            ("tunnel_image", "Wind Tunnel image", s.tunnel_image),
        ):
            ttk.Label(tab, text=label).pack(anchor="w")
            self.fields[name] = tk.StringVar(value=value)
            ttk.Entry(tab, textvariable=self.fields[name]).pack(fill="x", pady=(2, 10))
        self.autostart_var = tk.BooleanVar(value=s.edge_autostart)
        ttk.Checkbutton(tab, text="Start the edge node again when Docker starts",
                        variable=self.autostart_var).pack(anchor="w", pady=(0, 10))
        ttk.Button(tab, text="Save changes", command=self.save_advanced).pack(anchor="w")
        ttk.Separator(tab).pack(fill="x", pady=14)
        row = ttk.Frame(tab)
        row.pack(fill="x")
        self.update_button = ttk.Button(row, text="Update edge node…", command=self.update_edge)
        self.update_button.pack(side="left")
        self.delete_button = ttk.Button(row, text="Delete edge node and data…", command=self.delete_edge)
        self.delete_button.pack(side="left", padx=8)
        ttk.Label(tab, text=f"Version {__version__}. Community project, not made by Holo, Holochain or Unyt.",
                  foreground=GREY).pack(side="bottom", anchor="w")

    # ---- background work ----------------------------------------------------
    def _drain(self) -> None:
        while True:
            try:
                self.results.get_nowait()()
            except queue.Empty:
                break
        self.root.after(50, self._drain)

    def _thread(self, work: Callable[[], Any], done: Callable[[Any, Exception | None], None]) -> None:
        def run() -> None:
            try:
                value, error = work(), None
            except Exception as err:  # reported in the window by done()
                value, error = None, err
            self.results.put(lambda: done(value, error))

        threading.Thread(target=run, daemon=True).start()

    def log(self, message: str) -> None:
        """Safe to call from any thread."""
        self.results.put(lambda: self._write_log(message))

    def _write_log(self, message: str) -> None:
        self.log_text.configure(state="normal")
        self.log_text.insert("end", message.rstrip() + "\n")
        self.log_text.delete("1.0", "end-2000l")
        self.log_text.configure(state="disabled")
        self.log_text.see("end")

    def action(self, title: str, work: Callable[[], Any], after: Callable[[Any], None] | None = None) -> None:
        if self.busy:
            return
        self.busy = True
        self.activity.configure(text=f"{title}…", foreground="")
        self.progress.pack(side="bottom", fill="x", padx=16)
        self.progress.start(12)
        self._update_buttons()

        def done(value: Any, error: Exception | None) -> None:
            self.busy = False
            self.progress.stop()
            self.progress.pack_forget()
            if error:
                self.activity.configure(text=f"{title}: did not work", foreground=RED)
                self._write_log(f"{title}: {error}")
                messagebox.showerror(APP_NAME, str(error), parent=self.root)
            else:
                self.activity.configure(text=f"{title}: done", foreground=GREEN)
                if after:
                    after(value)
            self._update_buttons()
            self.refresh()

        self._thread(work, done)

    # ---- status -------------------------------------------------------------
    def _refresh_loop(self) -> None:
        self.refresh()
        self.root.after(REFRESH_MS, self._refresh_loop)

    def refresh(self) -> None:
        if self.refreshing:
            return
        self.refreshing = True
        hostname = self.settings.hostname

        def work() -> dict:
            out: dict = {"docker": self.docker.version()}
            out["edge"] = edge = self.docker.state(nodes.EDGE)
            out["tunnel"] = tunnel = self.docker.state(nodes.TUNNEL)
            if edge.running:
                try:
                    out["details"] = self.docker.edge_details()
                except nodes.NodeError:
                    out["details"] = None  # still starting
            if tunnel.running:
                try:
                    out["page"] = nodes.fetch_status(hostname)
                except (OSError, ValueError):
                    out["page"] = None
            return out

        self._thread(work, self._show_status)

    def _show_status(self, info: dict | None, error: Exception | None) -> None:
        self.refreshing = False
        self.docker_ok = error is None
        if error or not info:
            self.docker_label.configure(text="Docker is not ready", foreground=RED)
            self.docker_button.pack(side="right", padx=8)
            self.running = dict.fromkeys(self.running, False)
            for label in (self.edge_label, self.tunnel_label):
                label.configure(text=str(error), foreground=RED)
            self._update_buttons()
            return
        self.docker_button.pack_forget()
        self.docker_label.configure(text=f"Docker {info['docker']} is ready", foreground=GREEN)
        self.running = {nodes.EDGE: info["edge"].running, nodes.TUNNEL: info["tunnel"].running}

        if not info["edge"].running:
            self.edge_label.configure(text="Not running", foreground=GREY)
        elif not info.get("details") or not info["details"][1]:
            self.edge_label.configure(text="Starting…", foreground=AMBER)
        else:
            version, _, online = info["details"]
            text = f"Running Holochain {version}. "
            text += "Online." if online else "Ready."
            self.edge_label.configure(text=text, foreground=GREEN)

        if not info["tunnel"].running:
            self.tunnel_label.configure(text="Not running", foreground=GREY)
        elif not info.get("page") or not info["page"][0]:
            self.tunnel_label.configure(text="Running. The status page could not be checked.", foreground=AMBER)
        else:
            status, agent = info["page"]
            linked = self.settings.unyt_key and agent == self.settings.unyt_key
            text = f"Running as {self.settings.hostname}. Holochain reports: {status}."
            text += " Linked to your Unyt key." if linked else ""
            self.tunnel_label.configure(text=text, foreground=GREEN if status == "Ready" else AMBER)
        self._update_buttons()

    def _update_buttons(self) -> None:
        def enable(button, on: bool) -> None:
            button.state(["!disabled" if on else "disabled"])

        ready = self.docker_ok and not self.busy
        edge, tunnel = self.running[nodes.EDGE], self.running[nodes.TUNNEL]
        enable(self.edge_start, ready and not edge)
        enable(self.edge_stop, ready and edge)
        enable(self.edge_logs, ready and edge)
        enable(self.tunnel_start, ready and not tunnel)
        enable(self.tunnel_stop, ready and tunnel)
        enable(self.tunnel_logs, ready and tunnel)
        enable(self.tunnel_page, tunnel)
        enable(self.update_button, ready)
        enable(self.delete_button, ready)
        enable(self.save_key_button, not self.busy)
        enable(self.remove_key_button, not self.busy and bool(self.settings.unyt_key))

    # ---- settings -----------------------------------------------------------
    def _save(self, **changes) -> bool:
        updated = config.Settings(**{**vars(self.settings), **changes})
        try:
            config.save(updated)
        except OSError as err:
            messagebox.showerror(APP_NAME, f"Could not save your settings: {err}", parent=self.root)
            return False
        self.settings = updated
        return True

    def _restart_hint(self) -> str:
        return " Stop and start your running node to use it." if any(self.running.values()) else ""

    def _show_key(self) -> None:
        key = self.settings.unyt_key
        self.key_label.configure(text=f"Saved: {shorten(key)}" if key else "No key saved. Nodes work without one.",
                                 foreground=GREEN if key else GREY)

    def save_key(self) -> None:
        text = self.key_var.get()
        self.key_var.set("")  # whatever was pasted does not stay on screen
        try:
            key = parse_public_key(text)
        except KeyProblem as err:
            self.key_label.configure(text=str(err), foreground=RED)
            return
        if self._save(unyt_key=key):
            self._show_key()
            self.activity.configure(text="Unyt key saved." + self._restart_hint(), foreground=GREEN)
            self._update_buttons()

    def remove_key(self) -> None:
        if self._save(unyt_key=""):
            self._show_key()
            self.activity.configure(text="Unyt key removed." + self._restart_hint(), foreground="")
            self._update_buttons()

    def save_advanced(self) -> None:
        try:
            changes = {
                "hostname": config.check_hostname(self.fields["hostname"].get()),
                "collector_url": config.check_collector(self.fields["collector_url"].get()),
                "edge_image": config.check_image(self.fields["edge_image"].get()),
                "tunnel_image": config.check_image(self.fields["tunnel_image"].get()),
                "edge_autostart": self.autostart_var.get(),
            }
        except ValueError as err:
            messagebox.showerror(APP_NAME, str(err), parent=self.root)
            return
        if self._save(**changes):
            self.activity.configure(text="Changes saved." + self._restart_hint(), foreground=GREEN)

    # ---- node actions -------------------------------------------------------
    def _confirm(self, text: str) -> bool:
        return messagebox.askyesno(APP_NAME, text, icon="warning", default="no", parent=self.root)

    def start_edge(self) -> None:
        settings = self.settings
        self.action("Starting edge node", lambda: self.docker.start_edge(settings, self.log))

    def update_edge(self) -> None:
        if self._confirm("Download the newest version of the edge node image and restart the node?\n\n"
                         "A new Holochain version may not be able to read data from an older one."):
            settings = self.settings
            self.action("Updating edge node", lambda: self.docker.start_edge(settings, self.log, update=True))

    def delete_edge(self) -> None:
        if self._confirm("Permanently delete the edge node, its installed apps and all its data?\n\n"
                         "This cannot be undone."):
            self.action("Deleting edge node", self.docker.delete_edge_data)

    def accept_terms(self) -> bool:
        if self.settings.terms_accepted():
            return True
        key = self.settings.unyt_key
        dialog = TermsDialog(self.root, key)
        self.root.wait_window(dialog)
        return dialog.accepted and self._save(**config.acceptance(key))

    def start_tunnel(self) -> None:
        if not self.accept_terms():
            return

        def ask(others: list[str]) -> None:
            text = TUNNEL_WARNING
            if self.running[nodes.EDGE]:
                text += "\n\nYour edge node is running here too, and the tests may affect it."
            if others:
                text += "\n\nOther containers are running on this computer: " + ", ".join(others[:5]) + "."
            if self._confirm(text + "\n\nStart Wind Tunnel on this computer?"):
                settings = self.settings
                self.action("Starting Wind Tunnel", lambda: self.docker.start_tunnel(settings, self.log))

        self.action("Checking this computer", self.docker.other_running, ask)

    def stop(self, name: str, title: str) -> None:
        self.action(f"Stopping {title}", lambda: self.docker.remove(name))

    def show_logs(self, name: str) -> None:
        def show(text: str) -> None:
            self._write_log(f"--- {name} ---\n{text}")
            self.tabs.select(2)

        self.action("Reading log", lambda: self.docker.logs(name), show)

    def close(self) -> None:
        if self.busy and not self._confirm("Something is still in progress. Close anyway?"):
            return
        self.root.destroy()


def main() -> None:
    if sys.platform == "win32":
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # sharp text on scaled screens
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    app = App(root)
    if "--self-test" in sys.argv:  # used by the build to prove that the packaged app opens
        root.after(3000, app.close)
    root.mainloop()
