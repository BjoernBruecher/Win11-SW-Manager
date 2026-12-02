"""Configure shared styles for the software-manager window."""

import tkinter as tk
from tkinter import ttk


def configure_style(root: tk.Tk) -> None:
    """Configure the application's ttk widget styles."""
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure("TFrame", background="#0b1120")
    style.configure(
        "Toolbar.TFrame",
        background="#121d31"
    )
    style.configure(
        "Inventory.TNotebook",
        background="#0b1120",
        borderwidth=0,
        tabmargins=(0, 0, 8, 0)
    )
    style.configure(
        "Inventory.TNotebook.Tab",
        background="#121d31",
        foreground="#95a7c7",
        borderwidth=0,
        padding=(16, 9),
        font=("Segoe UI", 9, "bold")
    )
    style.map(
        "Inventory.TNotebook.Tab",
        background=[("selected", "#253858"), ("active", "#202f49")],
        foreground=[("selected", "#f1f5ff"), ("active", "#e5efff")]
    )
    style.configure(
        "Header.TLabel",
        background="#0b1120",
        foreground="#f1f5ff",
        font=("Segoe UI", 21, "bold")
    )
    style.configure(
        "Subheader.TLabel",
        background="#0b1120",
        foreground="#95a7c7",
        font=("Segoe UI", 10)
    )
    style.configure(
        "UpdateLink.Subheader.TLabel",
        background="#0b1120",
        foreground="#60a5fa",
        font=("Segoe UI", 10, "underline")
    )
    style.map(
        "UpdateLink.Subheader.TLabel",
        foreground=[("active", "#93c5fd")]
    )
    style.configure(
        "CardTitle.TLabel",
        background="#17243a",
        foreground="#95a7c7",
        font=("Segoe UI", 8, "bold")
    )
    style.configure(
        "CardValue.TLabel",
        background="#17243a",
        foreground="#f1f5ff",
        font=("Segoe UI", 17, "bold")
    )
    style.configure(
        "Toolbar.TLabel",
        background="#121d31",
        foreground="#c5d2e8",
        font=("Segoe UI", 10)
    )
    style.configure(
        "Language.TRadiobutton",
        background="#121d31",
        foreground="#95a7c7",
        font=("Segoe UI", 9, "bold"),
        padding=(5, 3)
    )
    style.map(
        "Language.TRadiobutton",
        background=[("active", "#121d31")],
        foreground=[("selected", "#f1f5ff")]
    )
    style.configure(
        "Status.TLabel",
        background="#121d31",
        foreground="#95a7c7",
        font=("Segoe UI", 10)
    )
    style.configure(
        "StatusLink.TLabel",
        background="#121d31",
        foreground="#60a5fa",
        font=("Segoe UI", 10, "underline")
    )
    style.configure(
        "Horizontal.TProgressbar",
        background="#3478e5",
        troughcolor="#0e192c",
        bordercolor="#263752",
        lightcolor="#3478e5",
        darkcolor="#3478e5",
        thickness=12
    )
    style.configure(
        "Uninstall.Horizontal.TProgressbar",
        background="#b83d50",
        troughcolor="#0e192c",
        bordercolor="#263752",
        lightcolor="#b83d50",
        darkcolor="#b83d50",
        thickness=12
    )
    style.configure(
        "TEntry",
        fieldbackground="#0e192c",
        foreground="#e8eefb",
        insertcolor="#e8eefb",
        padding=(9, 7)
    )
    style.configure(
        "Treeview",
        background="#17243a",
        foreground="#e5ecfa",
        fieldbackground="#17243a",
        borderwidth=0,
        relief="flat",
        rowheight=38,
        font=("Segoe UI", 9)
    )
    style.layout(
        "Treeview",
        [
            ("Treeview.padding", {
                "sticky": "nswe",
                "children": [
                    ("Treeview.treearea", {"sticky": "nswe"})
                ]
            })
        ]
    )
    style.configure(
        "Treeview.Heading",
        background="#17243a",
        foreground="#c7d4eb",
        borderwidth=0,
        relief="flat",
        padding=(11, 12),
        font=("Segoe UI", 9, "bold")
    )
    style.map(
        "Treeview",
        background=[("selected", "#2c65b8")],
        foreground=[("selected", "white")]
    )
    style.map(
        "Treeview.Heading",
        background=[("active", "#202f49")],
        relief=[("pressed", "flat"), ("active", "flat")]
    )
    style.configure(
        "Vertical.TScrollbar",
        background="#24344e",
        troughcolor="#121d31",
        bordercolor="#121d31",
        arrowcolor="#9baccc"
    )
