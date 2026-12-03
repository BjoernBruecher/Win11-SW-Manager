"""Tkinter presentation layer for the Windows software manager."""

# pylint: disable=too-many-lines

import sys
import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import ttk
from typing import (
    Any,
    Callable,
    Dict,
    List,
    Literal,
    NamedTuple,
    Optional,
    Sequence,
    Tuple,
    cast
)

from .localization import (
    detect_system_language,
    translate
)
from .program_repository import format_install_date, format_size
from .program_versions import (
    get_program_version_status,
    has_safe_download_link
)
from .table_status_cells import (
    create_status_cell,
    format_status_text,
    make_status_link_callback,
    open_status_link,
    position_status_cells,
    set_table_scroll,
    status_cell_color
)
from .rounded_widgets import (
    RoundedButton,
    RoundedButtonStyle,
    RoundedPanel,
    RoundedPanelStyle
)
from .version import APP_VERSION
from .software_manager_style import configure_style
from .software_manager_view_helpers import (
    SortValue,
    program_sort_value,
    update_program_stats,
)


class _InterfaceWidgets(NamedTuple):
    """Widgets returned together by the interface builder."""

    tree: ttk.Treeview
    driver_tree: ttk.Treeview
    notebook: ttk.Notebook
    status: ttk.Label
    list_progress: ttk.Progressbar


@dataclass
class _DriverInventory:
    """Keep the original and filtered driver rows together."""

    programs: List[Dict[str, Any]] = field(default_factory=list)
    filtered: List[Dict[str, Any]] = field(default_factory=list)


class SoftwareManagerView:
    """Own the application widgets and the visible program-table state."""

    COLUMN_TITLES: Dict[str, str] = {
        "name": "column_name",
        "version": "column_version",
        "publisher": "column_publisher",
        "install_date": "column_install_date",
        "estimated_size": "column_estimated_size",
        "update_status": "column_update_status"
    }

    def __init__(
        self,
        root: tk.Tk,
        on_refresh: Callable[[], None],
        on_export: Callable[[], None],
        on_import: Callable[[], None],
        on_uninstall: Callable[[], None],
        *,
        on_download_update: Callable[[], None],
        on_open_driver_support: Callable[[str], None]
    ) -> None:
        """Create the window, controls, and empty program table."""
        self.root: tk.Tk = root
        self.programs: List[Dict[str, Any]] = []
        self.filtered: List[Dict[str, Any]] = []
        self._driver_inventory = _DriverInventory()
        self.downloads_in_progress: bool = False
        self.program_icons: Dict[str, tk.PhotoImage] = {}
        self.widgets: Dict[str, Dict[str, Any]] = {
            "summary_values": {},
            "labels": {},
            "action_buttons": {},
            "icons": {},
            "status_cells": {},
            "driver_status_cells": {},
            "callbacks": {
                "open_driver_support": on_open_driver_support
            },
            "footer": {}
        }
        self.variables: Dict[str, tk.StringVar] = {
            "search": tk.StringVar(master=self.root),
            "language": tk.StringVar(
                master=self.root,
                value=detect_system_language()
            )
        }
        self.status_key: str = "status_ready"
        self.status_values: Dict[str, object] = {}
        self.root.title(self._text("window_title"))
        bundle_directory = Path(getattr(
            sys,
            "_MEIPASS",
            Path(__file__).resolve().parent.parent
        ))
        asset_directory = bundle_directory / "assets"
        if sys.platform == "win32":
            iconbitmap = cast(
                Callable[[str], object],
                getattr(self.root, "iconbitmap")
            )
            iconbitmap(str(
                asset_directory / "program.ico"
            ))
        self.widgets["icons"]["application"] = tk.PhotoImage(
            master=self.root,
            file=str(asset_directory / "program.png")
        )
        window_height = min(
            800,
            max(600, self.root.winfo_screenheight() - 100)
        )
        self.root.geometry(f"1200x{window_height}")
        self.root.minsize(950, min(700, window_height))
        configure_style(self.root)
        self._interface_widgets = _InterfaceWidgets(
            *self._create_interface(
                on_refresh,
                on_export,
                on_import,
                on_uninstall,
                on_download_update=on_download_update
            )
        )
        self._update_sort_indicators("name", False)
        self._update_driver_sort_indicators("name", False)
        self.tree.bind(
            "<Button-1>",
            lambda event: open_status_link(
                self.tree,
                event,
                self.filtered,
                on_selection_change=self.update_selection_count,
                on_open=on_download_update
            ),
            add=True
        )
        self.widgets["icons"]["default_program"] = (
            self._create_default_program_icon()
        )
        self.apply_language()

    @property
    def tree(self) -> ttk.Treeview:
        """Return the program table widget."""
        return self._interface_widgets.tree

    @property
    def _driver_tree(self) -> ttk.Treeview:
        """Return the driver table widget."""
        return self._interface_widgets.driver_tree

    @property
    def _notebook(self) -> ttk.Notebook:
        """Return the inventory tabs."""
        return self._interface_widgets.notebook

    @property
    def status(self) -> ttk.Label:
        """Return the footer status label."""
        return self._interface_widgets.status

    @property
    def list_progress(self) -> ttk.Progressbar:
        """Return the inventory progress bar."""
        return self._interface_widgets.list_progress

    @property
    def summary_values(self) -> Dict[str, ttk.Label]:
        """Return the summary value labels."""
        return self.widgets["summary_values"]

    @property
    def labels(self) -> Dict[str, ttk.Label]:
        """Return the translated text labels."""
        return self.widgets["labels"]

    @property
    def action_buttons(self) -> Dict[str, RoundedButton]:
        """Return the action buttons that need language updates."""
        return self.widgets["action_buttons"]

    @property
    def search(self) -> tk.StringVar:
        """Return the search text variable."""
        return self.variables["search"]

    @property
    def language(self) -> tk.StringVar:
        """Return the selected language variable."""
        return self.variables["language"]

    def _create_interface(
        self,
        on_refresh: Callable[[], None],
        on_export: Callable[[], None],
        on_import: Callable[[], None],
        on_uninstall: Callable[[], None],
        *,
        on_download_update: Callable[[], None]
    ) -> Tuple[
        ttk.Treeview, ttk.Treeview, ttk.Notebook, ttk.Label, ttk.Progressbar
    ]:
        """Build the branded header, action bar, table, and footer."""
        self.root.configure(bg="#0b1120")
        header = ttk.Frame(self.root, padding=(22, 18, 22, 13))
        header.pack(fill="x")
        tk.Label(
            header,
            image=self.widgets["icons"]["application"],
            background="#0b1120",
            borderwidth=0
        ).pack(side="left", padx=(0, 12))

        title_block = ttk.Frame(header)
        title_block.pack(side="left", anchor="center")
        title_label = ttk.Label(
            title_block,
            text=self._text("window_title"),
            style="Header.TLabel"
        )
        title_label.pack(anchor="w")
        self.labels["window_title"] = title_label
        subtitle_label = ttk.Label(
            title_block,
            text=self._text("subtitle"),
            style="Subheader.TLabel"
        )
        subtitle_label.pack(anchor="w", pady=(3, 0))
        self.labels["subtitle"] = subtitle_label
        self._create_language_selector(header)

        summary = ttk.Frame(self.root, padding=(18, 0, 18, 13))
        summary.pack(fill="x")
        for column in range(4):
            summary.columnconfigure(column, weight=1)
        self._create_summary_cards(summary)

        toolbar_panel = RoundedPanel(
            self.root,
            RoundedPanelStyle(
                fill="#121d31",
                background="#0b1120",
                outline="#263752",
                radius=16,
                inset=5
            )
        )
        toolbar_panel.pack(fill="x", padx=18)
        toolbar = toolbar_panel.content
        self._create_toolbar_buttons(
            toolbar, on_refresh, on_export, on_import
        )
        self._create_search(toolbar)

        status, list_progress = self._create_footer(
            on_uninstall, on_download_update
        )
        content = ttk.Frame(self.root, padding=(18, 11, 18, 0))
        content.pack(fill="both", expand=True)
        notebook = ttk.Notebook(content, style="Inventory.TNotebook")
        notebook.pack(fill="both", expand=True)
        applications_tab = ttk.Frame(notebook, style="TFrame")
        drivers_tab = ttk.Frame(notebook, style="TFrame")
        notebook.add(applications_tab, text=self._text("tab_apps"))
        notebook.add(drivers_tab, text=self._text("tab_drivers"))
        self.widgets["tabs"] = {
            "applications": applications_tab,
            "drivers": drivers_tab
        }
        applications_card = self._create_table_card(applications_tab)
        drivers_card = self._create_table_card(drivers_tab)
        tree = self._create_table(applications_card, "application")
        driver_tree = self._create_table(drivers_card, "driver")
        self.widgets["tables"] = {
            "applications": tree,
            "drivers": driver_tree
        }
        driver_tree.bind("<<TreeviewSelect>>", self.update_selection_count)
        notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)
        return tree, driver_tree, notebook, status, list_progress

    @staticmethod
    def _create_table_card(parent: tk.Misc) -> tk.Misc:
        """Place a square-edged Treeview inside the shared rounded table frame."""
        card = RoundedPanel(
            parent,
            RoundedPanelStyle(
                fill="#121d31",
                background="#0b1120",
                outline="#263752",
                radius=15,
                inset=7
            )
        )
        card.pack(fill="both", expand=True, pady=(8, 0))
        return card.content

    def _create_summary_cards(self, parent: tk.Misc) -> None:
        """Create the four live inventory and selection counters."""
        cards = (
            ("installed", "summary_installed"),
            ("visible", "summary_visible"),
            ("selected", "summary_selected"),
            ("publishers", "summary_publishers")
        )
        for column, (key, title_key) in enumerate(cards):
            card = RoundedPanel(
                parent,
                RoundedPanelStyle(
                    fill="#17243a",
                    background="#0b1120",
                    outline="#2a3b59",
                    radius=13,
                    inset=5
                )
            )
            right_padding = 8 if column < len(cards) - 1 else 0
            card.grid(
                row=0, column=column, sticky="ew",
                padx=(0, right_padding)
            )
            title = ttk.Label(
                card.content,
                text=self._text(title_key),
                style="CardTitle.TLabel"
            )
            title.pack(anchor="w", padx=9, pady=(5, 0))
            self.labels[title_key] = title
            value = ttk.Label(
                card.content, text="0", style="CardValue.TLabel"
            )
            value.pack(anchor="w", padx=9, pady=(3, 5))
            self.summary_values[key] = value

    def _create_toolbar_buttons(
        self,
        parent: tk.Misc,
        on_refresh: Callable[[], None],
        on_export: Callable[[], None],
        on_import: Callable[[], None]
    ) -> None:
        """Add inventory actions to the toolbar."""
        self._make_button(
            parent, "refresh", on_refresh, "Accent.TButton"
        )
        self._make_button(parent, "select_all", self._select_all)
        self._make_button(parent, "clear_selection", self._clear_selection)
        self._make_button(
            parent, "import_json", on_import, "Import.TButton"
        )
        self._make_button(
            parent, "export_json", on_export, "Export.TButton"
        )

    def _create_search(self, parent: tk.Misc) -> None:
        """Add the search field and bind it to table filtering."""
        search_frame = ttk.Frame(parent, style="Toolbar.TFrame")
        search_frame.pack(side="right", padx=(10, 0))
        search_label = ttk.Label(
            search_frame, text=self._text("search"), style="Toolbar.TLabel"
        )
        search_label.pack(side="left", padx=(2, 8))
        self.labels["search"] = search_label
        search_panel = RoundedPanel(
            search_frame,
            RoundedPanelStyle(
                fill="#0e192c",
                background="#121d31",
                outline="#344966",
                radius=14,
                inset=3
            )
        )
        search_panel.pack(side="left")
        tk.Entry(
            search_panel.content,
            textvariable=self.search,
            width=20,
            background="#0e192c",
            foreground="#e8eefb",
            insertbackground="#e8eefb",
            relief="flat",
            borderwidth=0,
            highlightthickness=0,
            font=("Segoe UI", 10)
        ).pack(padx=8, pady=5)
        self.search.trace_add("write", self._filter_active_inventory)

    def _create_language_selector(self, parent: tk.Misc) -> None:
        """Add a rounded radio option for each supported locale."""
        selector = RoundedPanel(
            parent,
            RoundedPanelStyle(
                fill="#121d31",
                background="#0b1120",
                outline="#263752",
                radius=12,
                inset=3
            )
        )
        selector.pack(side="right")
        for language in ("DE", "US", "FR", "IT"):
            ttk.Radiobutton(
                selector.content,
                text=language,
                variable=self.language,
                value=language,
                style="Language.TRadiobutton",
                command=self.apply_language
            ).pack(side="left", padx=4)

    def _text(self, key: str, **values: object) -> str:
        """Return a translated string for the currently selected language."""
        return translate(self.language.get(), key, **values)

    def apply_language(self) -> None:
        """Refresh all visible GUI text after a language change."""
        for key, label in self.labels.items():
            label.config(text=self._text(key))
        for key, button in self.action_buttons.items():
            button.set_text(self._text(key))
        self._notebook.tab(
            self.widgets["tabs"]["applications"],
            text=self._text("tab_apps")
        )
        self._notebook.tab(
            self.widgets["tabs"]["drivers"],
            text=self._text("tab_drivers")
        )
        self.root.title(self._text("window_title"))
        column, reverse = self._active_sort()
        self._update_sort_indicators(column, reverse)
        driver_column, driver_reverse = self._active_driver_sort()
        self._update_driver_sort_indicators(driver_column, driver_reverse)
        self._populate_program_table(self._selected_applications())
        self._populate_driver_table(self._selected_drivers())
        self.status.config(
            text=self._text(
                self.status_key,
                **self.status_values
            )
        )
        self._refresh_update_notice()
        self._on_tab_changed()

    def set_update_available(
        self, version: str, on_open_release: Callable[[], None]
    ) -> None:
        """Show a localized link when a newer release is available."""
        footer = self.widgets["footer"]
        footer["update_version"] = version
        footer["open_release"] = on_open_release
        self._refresh_update_notice()
        footer["update_notice"].pack(side="left", padx=(8, 0))

    def _refresh_update_notice(self) -> None:
        footer = self.widgets["footer"]
        version = footer.get("update_version")
        if version is None:
            return
        footer["update_notice"].config(
            text=self._text(
                "update_available",
                version=version
            )
        )

    def _open_latest_release(self, _event: Optional[tk.Event] = None) -> str:
        on_open_release = self.widgets["footer"].get("open_release")
        if on_open_release is not None:
            on_open_release()
        return "break"

    def _create_table(
        self, parent: tk.Misc, table_kind: str = "application"
    ) -> ttk.Treeview:
        """Create the sortable table and its vertical scrollbar."""
        columns = tuple(self.COLUMN_TITLES)
        is_driver_table = table_kind == "driver"
        status_cells: Dict[str, ttk.Label] = (
            self.widgets["driver_status_cells"]
            if is_driver_table
            else self.widgets["status_cells"]
        )
        title_keys = (
            {
                "name": "driver_column_name",
                "version": "column_version",
                "publisher": "driver_column_publisher",
                "install_date": "driver_column_date",
                "estimated_size": "driver_column_inf",
                "update_status": "column_update_status"
            }
            if is_driver_table else self.COLUMN_TITLES
        )
        tree = ttk.Treeview(
            parent, columns=columns, show="tree headings",
            selectmode="extended"
        )
        tree.heading("#0", text="")
        for column, _title in title_keys.items():
            sort_command = (
                (lambda selected=column: self._sort_drivers(selected))
                if is_driver_table
                else (lambda selected=column: self._sort_programs(selected))
            )
            tree.heading(
                column,
                text="",
                command=sort_command
            )
        tree.column(
            "#0", width=42, minwidth=42, stretch=False, anchor="center"
        )
        tree.column("name", width=270, minwidth=180)
        tree.column("version", width=105, minwidth=80)
        tree.column("publisher", width=225, minwidth=120)
        tree.column(
            "install_date", width=125, minwidth=105, anchor="center"
        )
        tree.column(
            "estimated_size", width=105, minwidth=85, anchor="e"
        )
        tree.column("update_status", width=120, minwidth=100)
        if not is_driver_table:
            tree.bind("<<TreeviewSelect>>", self.update_selection_count)

        scrollbar = ttk.Scrollbar(
            parent,
            orient="vertical",
            command=tree.yview,
            style="Vertical.TScrollbar"
        )
        tree.configure(
            yscrollcommand=lambda first, last: set_table_scroll(
                scrollbar, tree, status_cells, str(first), str(last)
            )
        )
        tree.bind(
            "<Configure>", lambda _event: position_status_cells(
                tree, status_cells
            ), add=True
        )
        tree.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        return tree

    def _create_footer(
        self,
        on_uninstall: Callable[[], None],
        on_download_update: Callable[[], None]
    ) -> Tuple[ttk.Label, ttk.Progressbar]:
        """Add status, uninstall action, version, and copyright notice."""
        copyright_footer = ttk.Frame(self.root, padding=(22, 0, 22, 9))
        copyright_footer.pack(side="bottom", fill="x")
        ttk.Label(
            copyright_footer,
            text=f"v{APP_VERSION}",
            style="Subheader.TLabel"
        ).pack(side="left")
        update_notice = ttk.Label(
            copyright_footer,
            text="",
            style="UpdateLink.Subheader.TLabel",
            cursor="hand2",
            takefocus=True
        )
        self.widgets["footer"]["update_notice"] = update_notice
        update_notice.bind("<Button-1>", self._open_latest_release)
        update_notice.bind("<Return>", self._open_latest_release)
        update_notice.bind("<space>", self._open_latest_release)
        ttk.Label(
            copyright_footer,
            text="Copyright (C) 2026 Bjoern Bruecher",
            style="Subheader.TLabel"
        ).pack(side="right")

        footer_panel = RoundedPanel(
            self.root,
            RoundedPanelStyle(
                fill="#121d31",
                background="#0b1120",
                outline="#263752",
                radius=13,
                inset=12
            )
        )
        footer_panel.pack(
            side="bottom", fill="x", padx=18, pady=(8, 0)
        )
        footer = footer_panel.content
        status = ttk.Label(
            footer,
            text=self._text(self.status_key),
            style="Status.TLabel"
        )
        status.pack(side="left")
        self.action_buttons["download_update"] = RoundedButton(
            footer,
            text=self._text("download_update"),
            command=on_download_update,
            style=RoundedButtonStyle(
                background="#3478e5",
                foreground="#ffffff",
                hover_background="#2867cc",
                border="#4386f0",
                canvas_background="#121d31",
                font=("Segoe UI", 9, "bold"),
                padx=14,
                pady=8,
                radius=12
            )
        )
        self.action_buttons["download_update"].pack(
            side="right", padx=(0, 8)
        )
        self.action_buttons["download_update"].set_enabled(False)
        list_progress = ttk.Progressbar(
            footer,
            mode="indeterminate",
            style="Horizontal.TProgressbar"
        )
        download_progress_frame = tk.Frame(
            footer, background="#121d31", height=18, highlightthickness=0
        )
        download_progress_frame.pack_propagate(False)
        download_progress = ttk.Progressbar(
            download_progress_frame, mode="indeterminate",
            style="Horizontal.TProgressbar"
        )
        download_progress.pack(fill="both", expand=True)
        download_progress_label = tk.Label(
            download_progress_frame, text="", background="#0e192c",
            foreground="#f1f5ff", font=("Segoe UI", 8, "bold"),
            borderwidth=0, padx=3
        )
        download_progress_label.place(relx=0.5, rely=0.5, anchor="center")
        self.widgets["footer"].update({
            "progress": download_progress,
            "progress_frame": download_progress_frame,
            "progress_label": download_progress_label
        })
        button_spacer = tk.Frame(
            footer,
            width=16,
            height=1,
            background="#121d31",
            highlightthickness=0
        )
        button_spacer.pack(side="right")
        self.action_buttons["uninstall_button"] = RoundedButton(
            footer,
            text=self._text("uninstall_button"),
            command=on_uninstall,
            style=RoundedButtonStyle(
                background="#b83d50",
                foreground="#ffffff",
                hover_background="#9d3041",
                border="#cb5262",
                canvas_background="#121d31",
                font=("Segoe UI", 9, "bold"),
                padx=14,
                pady=8,
                radius=12
            )
        )
        self.action_buttons["uninstall_button"].pack(side="right")
        self.action_buttons["uninstall_button"].set_enabled(False)

        return status, list_progress

    def _make_button(
        self,
        parent: tk.Misc,
        key: str,
        command: Callable[[], object],
        style: str = "TButton"
    ) -> None:
        """Add a pill-shaped button using the requested color variant."""
        variants = {
            "TButton": RoundedButtonStyle(),
            "Accent.TButton": RoundedButtonStyle(
                background="#3478e5",
                foreground="#ffffff",
                hover_background="#2867cc",
                border="#4386f0"
            ),
            "Export.TButton": RoundedButtonStyle(),
            "Import.TButton": RoundedButtonStyle()
        }
        button = RoundedButton(
            parent,
            self._text(key),
            command,
            style=variants[style]
        )
        button.pack(side="left", padx=4)
        self.action_buttons[key] = button

    def _create_default_program_icon(self) -> tk.PhotoImage:
        """Create a generic icon for programs without a registered icon."""
        image = tk.PhotoImage(master=self.root, width=24, height=24)
        image.put("#2563eb", to=(2, 2, 22, 22))
        image.put("#bfdbfe", to=(5, 5, 19, 8))
        image.put("#eff6ff", to=(5, 11, 19, 13))
        image.put("#eff6ff", to=(5, 16, 15, 18))
        return image

    def set_programs(
        self,
        programs: List[Dict[str, Any]],
        program_icons: Dict[str, tk.PhotoImage]
    ) -> None:
        """Replace the inventory and render it using the supplied icons."""
        self.programs = programs
        self.program_icons = program_icons
        self._filter_programs()

    def set_drivers(self, drivers: List[Dict[str, Any]]) -> None:
        """Replace the installed device-driver inventory."""
        self._driver_inventory.programs = drivers
        self._filter_drivers()

    def _driver_tab_active(self) -> bool:
        if not hasattr(self, "_interface_widgets") or not hasattr(
            self._interface_widgets, "notebook"
        ):
            return False
        return (
            self._notebook.select()
            == str(self.widgets["tabs"]["drivers"])
        )

    def _on_tab_changed(self, _event: Optional[tk.Event] = None) -> None:
        """Switch the shared toolbar and counters to the active inventory."""
        if not hasattr(self, "_interface_widgets"):
            return
        drivers_active = self._driver_tab_active()
        self.labels["summary_installed"].config(
            text=self._text(
                "summary_drivers" if drivers_active else "summary_installed"
            )
        )
        self.action_buttons["uninstall_button"].set_text(
            self._text(
                "uninstall_drivers" if drivers_active else "uninstall_button"
            )
        )
        self._filter_active_inventory()

    def _filter_active_inventory(self, *_: object) -> None:
        """Filter whichever inventory tab is currently visible."""
        if not hasattr(self, "_interface_widgets"):
            return
        if self._driver_tab_active():
            self._filter_drivers()
        else:
            self._filter_programs()

    def _filter_drivers(self) -> None:
        term = self.search.get().casefold()
        self._driver_inventory.filtered = [
            driver for driver in self._driver_inventory.programs
            if any(
                term in str(driver.get(key, "")).casefold()
                for key in ("name", "publisher", "inf_name", "update_status")
            )
        ]
        self._sort_filtered_drivers()
        self._populate_driver_table()

    def _sort_drivers(self, column: str) -> None:
        active_column, active_reverse = self._active_driver_sort()
        reverse = not active_reverse if active_column == column else False
        selected = self._selected_drivers()
        self._sort_filtered_drivers(column, reverse)
        self._populate_driver_table(selected)
        self._update_driver_sort_indicators(column, reverse)

    def _active_driver_sort(self) -> Tuple[str, bool]:
        for column in self.COLUMN_TITLES:
            title = self._driver_tree.heading(column, "text")
            if title.endswith(" ▲"):
                return column, False
            if title.endswith(" ▼"):
                return column, True
        return "name", False

    def _sort_filtered_drivers(
        self,
        column: Optional[str] = None,
        reverse: Optional[bool] = None
    ) -> None:
        if column is None or reverse is None:
            column, reverse = self._active_driver_sort()
        sortable: List[Tuple[SortValue, Dict[str, Any]]] = []
        missing: List[Dict[str, Any]] = []
        for driver in self._driver_inventory.filtered:
            value = (
                str(driver.get(
                    "inf_name" if column == "estimated_size"
                    else "update_status", ""
                )).casefold() or None
                if column in ("estimated_size", "update_status")
                else program_sort_value(driver, column)
            )
            if value is None:
                missing.append(driver)
            else:
                sortable.append((value, driver))
        sortable.sort(key=lambda item: item[0], reverse=reverse)
        self._driver_inventory.filtered = [
            driver for _, driver in sortable
        ] + missing

    def _populate_driver_table(
        self, selected_drivers: Sequence[Dict[str, Any]] = ()
    ) -> None:
        """Render filtered device drivers using the shared table structure."""
        for label in self.widgets["driver_status_cells"].values():
            label.destroy()
        self.widgets["driver_status_cells"].clear()
        selected_ids = {id(driver) for driver in selected_drivers}
        self._driver_tree.delete(*self._driver_tree.get_children())
        for index, driver in enumerate(self._driver_inventory.filtered):
            self._driver_tree.insert(
                "",
                "end",
                iid=str(index),
                text="",
                image=self.widgets["icons"].get(
                    "default_program", ""
                ),
                values=(
                    driver["name"],
                    driver.get("version", ""),
                    driver.get("publisher", ""),
                    format_install_date(
                        driver.get("install_date"), self.language.get()
                    ),
                    driver.get("inf_name", ""),
                    ""
                )
            )
            update_url = str(driver.get("update_url", "")).strip()
            vendor = str(driver.get("update_vendor", "")).strip()
            if update_url and vendor:
                create_status_cell(
                    self._driver_tree,
                    self.widgets["driver_status_cells"],
                    str(index),
                    self._text("driver_update_status", vendor=vendor),
                    "#60a5fa",
                    on_activate=lambda item_id, url=update_url: (
                        self._open_driver_update_page(item_id, url)
                    )
                )
            if id(driver) in selected_ids:
                self._driver_tree.selection_add(str(index))
        self.root.after_idle(
            position_status_cells,
            self._driver_tree,
            self.widgets["driver_status_cells"]
        )
        if self._driver_tab_active():
            self.summary_values["installed"].config(
                text=str(len(self._driver_inventory.programs))
            )
            self.summary_values["visible"].config(
                text=str(len(self._driver_inventory.filtered))
            )
            publishers = {
                str(driver.get("publisher", "")).strip().casefold()
                for driver in self._driver_inventory.programs
                if str(driver.get("publisher", "")).strip()
            }
            self.summary_values["publishers"].config(
                text=str(len(publishers))
            )
            self.update_selection_count()

    def _update_driver_sort_indicators(
        self, column: str, reverse: bool
    ) -> None:
        title_keys = {
            "name": "driver_column_name",
            "version": "column_version",
            "publisher": "driver_column_publisher",
            "install_date": "driver_column_date",
            "estimated_size": "driver_column_inf",
            "update_status": "column_update_status"
        }
        for heading_column, title_key in title_keys.items():
            indicator = ""
            if heading_column == column:
                indicator = " ▼" if reverse else " ▲"
            self._driver_tree.heading(
                heading_column,
                text=self._text(title_key) + indicator
            )

    def _open_driver_update_page(self, item_id: str, url: str) -> None:
        """Select a driver and open its official vendor update page."""
        self._driver_tree.selection_set(item_id)
        self._driver_tree.focus(item_id)
        self.update_selection_count()
        self.widgets["callbacks"]["open_driver_support"](url)

    def set_latest_versions(
        self,
        versions: List[str],
        *,
        package_ids: Optional[List[str]] = None,
        updates: Optional[List[bool]] = None,
        download_urls: Optional[List[str]] = None
    ) -> None:
        """Update version metadata while preserving the active table state."""
        selected = self._selected_applications()
        ids = package_ids or []
        update_flags = updates or []
        urls = download_urls or []
        for index, (program, version) in enumerate(
            zip(self.programs, versions)
        ):
            program["latest_version"] = version
            program["winget_id"] = (
                ids[index] if index < len(ids) else ""
            )
            program["update_available"] = (
                update_flags[index] if index < len(update_flags) else False
            )
            program["download_url"] = (
                urls[index] if index < len(urls) else ""
            )
            program["update_status"] = get_program_version_status(program)
        column, reverse = self._active_sort()
        if column == "update_status":
            self._sort_filtered_programs(column, reverse)
        self._populate_program_table(selected)

    def set_status(self, key: str, **values: object) -> None:
        """Store and show a translated status message."""
        self.status_key = key
        self.status_values = dict(values)
        self.status.unbind("<Button-1>")
        self.status.config(
            text=self._text(key, **values),
            style="Status.TLabel",
            cursor=""
        )

    def set_status_link(
        self,
        key: str,
        command: Callable[[], None],
        **values: object
    ) -> None:
        """Show a translated, clickable status message."""
        self.set_status(key, **values)
        self.status.config(style="StatusLink.TLabel", cursor="hand2")
        self.status.bind("<Button-1>", lambda _event: command())

    def show_list_progress(
        self,
        mode: Literal["determinate", "indeterminate"] = "indeterminate",
        maximum: int = 100
    ) -> None:
        """Show registry-read or table-update progress in the footer."""
        self.list_progress.stop()
        self.list_progress.configure(
            mode=mode,
            maximum=max(maximum, 1),
            value=0
        )
        if not self.list_progress.winfo_manager():
            self.list_progress.pack(
                side="left", fill="x", expand=True, padx=14
            )
        if mode == "indeterminate":
            self.list_progress.start(12)

    def hide_list_progress(self) -> None:
        """Stop and hide the list progress indicator."""
        self.list_progress.stop()
        self.list_progress.pack_forget()

    def show_progress(self, style: str, maximum: Optional[int] = None) -> None:
        """Show shared footer progress for downloads or batch uninstall."""
        footer = self.widgets["footer"]
        progress = footer["progress"]
        progress_frame = footer["progress_frame"]
        mode = "determinate" if maximum is not None else "indeterminate"
        progress.stop()
        progress.configure(
            style=style, mode=mode,
            maximum=maximum if maximum is not None else 100,
            value=0
        )
        footer["progress_label"].config(
            text="0%" if maximum is not None else "", background="#0e192c"
        )
        if not progress_frame.winfo_manager():
            progress_frame.pack(
                side="left", fill="x", expand=True, padx=14
            )
        if mode == "indeterminate":
            progress.start(12)

    def update_progress(
        self,
        progress_value: int,
        total: Optional[int],
        fill_color: str = "#3478e5"
    ) -> None:
        """Update shared progress, animating when the total is unknown."""
        footer = self.widgets["footer"]
        progress = footer["progress"]
        label = footer["progress_label"]
        if total is None or total <= 0:
            label.config(text="")
            if str(progress.cget("mode")) != "indeterminate":
                progress.stop()
                progress.configure(mode="indeterminate", value=0)
                progress.start(12)
            return

        if str(progress.cget("mode")) != "determinate":
            progress.stop()
            progress.configure(mode="determinate")
        percentage = min(progress_value * 100 // total, 100)
        progress.configure(
            maximum=total,
            value=min(progress_value, total)
        )
        label.config(
            text=f"{percentage}%",
            background=fill_color if percentage >= 50 else "#0e192c"
        )

    def hide_progress(self) -> None:
        """Stop and hide the shared footer progress indicator."""
        footer = self.widgets["footer"]
        progress = footer["progress"]
        progress.stop()
        footer["progress_label"].config(text="")
        footer["progress_frame"].pack_forget()

    def _scroll_treeview(
        self, *args: str
    ) -> Optional[Tuple[float, float]]:
        """Forward scrollbar requests to the Tkinter tree view."""
        yview = cast(
            Callable[..., Optional[Tuple[float, float]]],
            getattr(self.tree, "yview")
        )
        return yview(*args)

    def selected_programs(self) -> List[Dict[str, Any]]:
        """Return records selected in the currently visible inventory."""
        if self._driver_tab_active():
            return self._selected_drivers()
        return self._selected_applications()

    def _selected_applications(self) -> List[Dict[str, Any]]:
        """Return application records selected in the applications table."""
        return [
            self.filtered[int(item_id)]
            for item_id in self.tree.selection()
        ]

    def _selected_drivers(self) -> List[Dict[str, Any]]:
        """Return driver records selected in the drivers table."""
        return [
            self._driver_inventory.filtered[int(item_id)]
            for item_id in self._driver_tree.selection()
        ]

    def _filter_programs(self, *_: object) -> None:
        """Rebuild the table with programs matching the search field."""
        term = self.search.get().lower()
        self.filtered = [
            program for program in self.programs
            if term in program["name"].lower()
            or term in str(program.get("publisher", "")).lower()
        ]
        self._sort_filtered_programs()
        self._populate_program_table()

    def _sort_programs(self, column: str) -> None:
        """Sort visible programs by a column and toggle its direction."""
        active_column, active_reverse = self._active_sort()
        reverse = not active_reverse if active_column == column else False
        selected = self._selected_applications()
        self._sort_filtered_programs(column, reverse)
        self._populate_program_table(selected)
        self._update_sort_indicators(column, reverse)

    def _active_sort(self) -> Tuple[str, bool]:
        """Read the active column and direction from its heading indicator."""
        for column in self.COLUMN_TITLES:
            title = self.tree.heading(column, "text")
            if title.endswith(" ▲"):
                return column, False
            if title.endswith(" ▼"):
                return column, True
        return "name", False

    def _sort_filtered_programs(
        self,
        column: Optional[str] = None,
        reverse: Optional[bool] = None
    ) -> None:
        """Sort valid values while keeping missing values at the end."""
        if column is None or reverse is None:
            column, reverse = self._active_sort()

        sortable: List[
            Tuple[SortValue, Dict[str, Any]]
        ] = []
        missing: List[Dict[str, Any]] = []
        for program in self.filtered:
            value = program_sort_value(program, column)
            if value is None:
                missing.append(program)
            else:
                sortable.append((value, program))
        sortable.sort(
            key=lambda item: item[0],
            reverse=reverse
        )
        self.filtered = [program for _, program in sortable] + missing

    def _populate_program_table(
        self, selected_programs: Sequence[Dict[str, Any]] = ()
    ) -> None:
        """Render the currently filtered and sorted programs."""
        for label in self.widgets["status_cells"].values():
            label.destroy()
        self.widgets["status_cells"].clear()
        selected_ids = {id(program) for program in selected_programs}
        self.tree.delete(*self.tree.get_children())
        total = len(self.filtered)
        show_progress = (
            self.list_progress.winfo_manager() == "pack"
            and str(self.list_progress.cget("mode")) == "determinate"
        )
        for index, program in enumerate(self.filtered):
            icon_path = str(program.get("display_icon", "")).strip()
            self.tree.insert(
                "",
                "end",
                iid=str(index),
                text="",
                image=self.program_icons.get(
                    icon_path, self.widgets["icons"]["default_program"]
                ),
                values=(
                    program["name"],
                    program.get("version", ""),
                    program.get("publisher", ""),
                    format_install_date(
                        program.get("install_date"), self.language.get()
                    ),
                    format_size(program.get("estimated_size")),
                    ""
                )
            )
            version_status = get_program_version_status(program)
            if version_status:
                create_status_cell(
                    self.tree,
                    self.widgets["status_cells"],
                    str(index),
                    format_status_text(program, self._text),
                    status_cell_color(program, version_status),
                    on_activate=(
                        make_status_link_callback(
                            self.tree,
                            self.filtered,
                            self.update_selection_count,
                            self.action_buttons["download_update"].invoke
                        )
                        if has_safe_download_link(program) else None
                    )
                )
            if id(program) in selected_ids:
                self.tree.selection_add(str(index))
            if show_progress:
                self.list_progress.configure(value=index + 1)
                if index % 10 == 0 or index + 1 == total:
                    self.root.update_idletasks()
        if not self._driver_tab_active():
            update_program_stats(
                self.programs, self.filtered, self.summary_values
            )
            self.update_selection_count()
        self.root.after_idle(position_status_cells, self.tree,
                             self.widgets["status_cells"])

    def _update_sort_indicators(
        self, column: str, reverse: bool
    ) -> None:
        """Show the active sort column and direction in its heading."""
        for heading_column, title_key in self.COLUMN_TITLES.items():
            indicator = ""
            if heading_column == column:
                indicator = " ▼" if reverse else " ▲"
            self.tree.heading(
                heading_column,
                text=self._text(title_key) + indicator
            )

    def update_selection_count(self, event: Optional[tk.Event] = None) -> None:
        """Update the displayed count of selected programs."""
        tree = cast(
            ttk.Treeview,
            event.widget if event else self.tree
        )
        self.summary_values["selected"].config(text=str(len(tree.selection())))
        selected = self.selected_programs()
        self.action_buttons["download_update"].set_enabled(
            not self._driver_tab_active()
            and not self.downloads_in_progress
            and any(has_safe_download_link(program) for program in selected)
        )
        self.action_buttons["uninstall_button"].set_enabled(bool(selected))
        if not self._driver_tab_active():
            position_status_cells(self.tree, self.widgets["status_cells"])
        else:
            position_status_cells(
                self._driver_tree, self.widgets["driver_status_cells"]
            )

    def set_downloads_in_progress(self, in_progress: bool) -> None:
        """Disable batch download actions while selected updates are running."""
        self.downloads_in_progress = in_progress
        self.update_selection_count()

    def mark_update_downloaded(self, program: Dict[str, Any]) -> None:
        """Mark a completed update download and refresh its status color."""
        if not any(item is program for item in self.programs):
            return
        program["update_downloaded"] = True
        self._populate_program_table(self.selected_programs())

    def _select_all(self) -> None:
        """Select all rows in the currently visible inventory."""
        tree = self._driver_tree if self._driver_tab_active() else self.tree
        tree.selection_set(tree.get_children())

    def _clear_selection(self) -> None:
        """Clear the current inventory's table selection."""
        tree = self._driver_tree if self._driver_tab_active() else self.tree
        tree.selection_remove(tree.selection())
