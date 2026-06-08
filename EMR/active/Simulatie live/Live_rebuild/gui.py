import tkinter as tk
from tkinter import filedialog
import threading
import customtkinter as ctk
from typing import Any, Dict, List, Optional, Tuple
import statistics
import os
import sys
import importlib

import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg

# Ensure local sibling modules are importable even when launched from another cwd.
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

from simulation import run_simulation


# Configure CustomTkinter theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")
plt.style.use("dark_background")


STATION_NAMES = [
    "Unload&weigh",
    "Initial De-Fab",
    "Probe",
    "Sampling",
    "Grinding",
    "Shot-Blasting",
]

BEAM_TYPES = ["Type_A+", "Type_A", "Type_B", "Type_C"]

DEFAULT_BEAM_COUNTS = {
    "Type_A+": 10,
    "Type_A": 10,
    "Type_B": 10,
    "Type_C": 10,
}

DEFAULT_SERVERS_PER_STATION = {
    "Unload&weigh": 1,
    "Initial De-Fab": 1,
    "Probe": 1,
    "Sampling": 1,
    "Grinding": 1,
    "Shot-Blasting": 1,
}

DEFAULT_PROCESSING_TIMES = {
    "Type_A+": {
        "Unload&weigh": 5.0,
        "Initial De-Fab": 0.0,
        "Probe": 15.0,
        "Sampling": 10.0,
        "Grinding": 0.0,
        "Shot-Blasting": 100.0,
    },
    "Type_A": {
        "Unload&weigh": 5.0,
        "Initial De-Fab": 30.0,
        "Probe": 15.0,
        "Sampling": 10.0,
        "Grinding": 60.0,
        "Shot-Blasting": 100.0,
    },
    "Type_B": {
        "Unload&weigh": 7.0,
        "Initial De-Fab": 60.0,
        "Probe": 25.0,
        "Sampling": 10.0,
        "Grinding": 180.0,
        "Shot-Blasting": 100.0,
    },
    "Type_C": {
        "Unload&weigh": 10.0,
        "Initial De-Fab": 180.0,
        "Probe": 25.0,
        "Sampling": 10.0,
        "Grinding": 240.0,
        "Shot-Blasting": 100.0,
    },
}

QUEUE_COLOR_MAP = {
    "Type_A+": "#52d273",
    "Type_A": "#4A9EFF",
    "Type_B": "#E8A427",
    "Type_C": "#FF6B6B",
}


class App(ctk.CTk):
    """
    AIM-Robotics Factory Simulation GUI
    
    Layout:
    - Left sidebar (220px): Navigation buttons for 4 views
    - Top header: Application title
    - Right content area: Switches between 4 placeholder views
    """
    
    def __init__(self):
        super().__init__()
        
        self.title("AIM-Robotics — Donorstaal Verwerkingssimulatie")
        self.geometry("1400x900")
        self.minsize(1100, 750)
        
        # Define color scheme
        self.color_accent = "#E8A427"
        self.color_bg_dark = "#1e1e1e"
        self.color_bg_sidebar = "#252525"
        self.color_bg_panel = "#2a2a2a"
        self.color_bg_input = "#323232"
        
        # Track current view
        self.current_view = "configuratie"
        self.processing_times_visible = False
        self.server_value_labels: Dict[str, ctk.CTkLabel] = {}
        self.processing_time_entries: Dict[Tuple[str, str], ctk.CTkEntry] = {}
        self.shared_state: Dict[str, Dict[str, Any]] = {}
        self.simulation_thread: Optional[threading.Thread] = None
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()
        self.simulation_running = False
        self.simulation_started = False
        self.simulation_finished = False
        self.simulation_stopped_by_user = False
        self.simulation_error: Optional[str] = None
        self.fast_mode_current_run = False
        self.total_beams_planned = int(sum(DEFAULT_BEAM_COUNTS.values()))
        self.latest_factory = None
        self.latest_run_info: Optional[Dict[str, Any]] = None
        self.results_dirty = False
        self.saved_runs: List[Dict[str, Any]] = []
        self.selected_saved_run_index: Optional[int] = None
        self.saved_run_counter = 1

        self.station_progress_bars: Dict[str, ctk.CTkProgressBar] = {}
        self.station_processed_labels: Dict[str, ctk.CTkLabel] = {}
        self.station_queue_labels: Dict[str, List[ctk.CTkLabel]] = {}
        self.config_controls: List[Any] = []
        self.config_controls_locked = False
        self.start_button: Optional[ctk.CTkButton] = None
        self.results_stations_warning_label: Optional[ctk.CTkLabel] = None
        self.results_profiles_warning_label: Optional[ctk.CTkLabel] = None
        self.results_takt_warning_label: Optional[ctk.CTkLabel] = None
        self.results_stations_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_profiles_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_takt_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_stations_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.results_profiles_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.results_takt_stats_frame: Optional[ctk.CTkFrame] = None
        self.results_stations_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_profiles_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_takt_canvas: Optional[FigureCanvasTkAgg] = None
        self.live_takt_canvas: Optional[FigureCanvasTkAgg] = None
        self.live_takt_chart_frame: Optional[ctk.CTkFrame] = None
        self.compare_runs_scroll: Optional[ctk.CTkScrollableFrame] = None
        self.compare_metric_var = tk.StringVar(value="Bezettingsgraad (%)")
        self.compare_metric_menu: Optional[ctk.CTkOptionMenu] = None
        self.compare_save_button: Optional[ctk.CTkButton] = None
        self.compare_chart_frame: Optional[ctk.CTkFrame] = None
        self.compare_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.compare_empty_label: Optional[ctk.CTkLabel] = None
        self.compare_chart_canvas: Optional[FigureCanvasTkAgg] = None
        self.export_excel_button: Optional[ctk.CTkButton] = None
        self._excel_font_cls: Optional[Any] = None
        self._excel_fill_cls: Optional[Any] = None
        self._excel_get_column_letter: Optional[Any] = None

        self._init_variables()
        
        # Configure main grid layout
        self.grid_rowconfigure(0, weight=0)  # Header
        self.grid_rowconfigure(1, weight=1)  # Content
        self.grid_columnconfigure(0, weight=0)  # Sidebar
        self.grid_columnconfigure(1, weight=1)  # Content
        
        # Build UI components
        self._create_header()
        self._create_sidebar()
        self._create_content_area()

    def _init_variables(self) -> None:
        """Initialize form state for the configuration view."""
        self.scheduling_mode_var = tk.StringVar(value="2 - Vast")
        self.batch_size_var = tk.StringVar(value="5")
        self.batch_interval_var = tk.StringVar(value="0")
        self.sim_duration_var = tk.StringVar(value="100")
        self.sim_speed_var = tk.DoubleVar(value=0.1)
        self.fast_mode_var = tk.BooleanVar(value=False)

        self.beam_count_vars: Dict[str, tk.StringVar] = {
            beam_type: tk.StringVar(value=str(count))
            for beam_type, count in DEFAULT_BEAM_COUNTS.items()
        }
        self.server_vars: Dict[str, tk.IntVar] = {
            station: tk.IntVar(value=count)
            for station, count in DEFAULT_SERVERS_PER_STATION.items()
        }
        self.processing_time_vars: Dict[Tuple[str, str], tk.StringVar] = {
            (beam_type, station): tk.StringVar(
                value=f"{DEFAULT_PROCESSING_TIMES[beam_type][station]:.1f}"
            )
            for beam_type in BEAM_TYPES
            for station in STATION_NAMES
        }
    
    def _create_header(self) -> None:
        """Create top header with application title"""
        header_frame = ctk.CTkFrame(
            self,
            fg_color="#1a1a1a",
            corner_radius=0
        )
        header_frame.grid(
            row=0,
            column=0,
            columnspan=2,
            sticky="ew",
            padx=0,
            pady=0
        )
        header_frame.grid_columnconfigure(0, weight=1)
        
        title_label = ctk.CTkLabel(
            header_frame,
            text="AIM-Robotics — Donorstaal Verwerkingssimulatie",
            font=ctk.CTkFont(size=18, weight="bold"),
            text_color=self.color_accent
        )
        title_label.pack(padx=20, pady=15)
    
    def _create_sidebar(self) -> None:
        """Create left navigation sidebar with 4 view buttons"""
        sidebar_frame = ctk.CTkFrame(
            self,
            fg_color=self.color_bg_sidebar,
            corner_radius=0,
            width=220
        )
        sidebar_frame.grid(
            row=1,
            column=0,
            sticky="ns",
            padx=0,
            pady=0
        )
        sidebar_frame.grid_propagate(False)
        sidebar_frame.grid_rowconfigure(4, weight=1)  # Add spacer before export button
        
        # Navigation items
        nav_items = [
            ("⚙️ Configuratie", "configuratie"),
            ("▶ Simulatie", "simulatie"),
            ("📊 Resultaten", "resultaten"),
            ("🔁 Vergelijken", "vergelijken"),
        ]
        
        # Create navigation buttons
        self.nav_buttons: Dict[str, ctk.CTkButton] = {}
        for idx, (label, view_key) in enumerate(nav_items):
            btn = ctk.CTkButton(
                sidebar_frame,
                text=label,
                font=ctk.CTkFont(size=13),
                fg_color="transparent",
                text_color="#ffffff",
                hover_color="#3a3a3a",
                command=lambda v=view_key: self._switch_view(v),
                corner_radius=8,
                border_width=2,
                border_color=self.color_bg_sidebar
            )
            btn.grid(row=idx, column=0, padx=12, pady=8, sticky="ew")
            self.nav_buttons[view_key] = btn

        self.export_excel_button = ctk.CTkButton(
            sidebar_frame,
            text="📥 Exporteer Excel",
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2d6a2d",
            hover_color="#3a8a3a",
            text_color="#ffffff",
            corner_radius=8,
            state="disabled",
            command=self._export_to_excel,
        )
        self.export_excel_button.grid(row=5, column=0, padx=12, pady=(8, 14), sticky="ew")
        
        # Update button styling for default view
        self._update_nav_buttons()
        self._update_export_button_state()
    
    def _create_content_area(self) -> None:
        """Create the main content area with the configuratie view and 3 placeholders"""
        content_frame = ctk.CTkFrame(
            self,
            fg_color=self.color_bg_dark,
            corner_radius=0
        )
        content_frame.grid(
            row=1,
            column=1,
            sticky="nsew",
            padx=0,
            pady=0
        )
        content_frame.grid_rowconfigure(0, weight=1)
        content_frame.grid_columnconfigure(0, weight=1)
        
        # Dictionary to store all view frames
        self.views: Dict[str, ctk.CTkFrame] = {}

        self.views["configuratie"] = self._create_config_view(content_frame)
        self.views["simulatie"] = self._create_live_view(content_frame)
        self.views["resultaten"] = self._create_results_view(content_frame)
        self.views["vergelijken"] = self._create_compare_view(content_frame)
        
        # Show the default view
        self._show_view("configuratie")
    
    def _create_placeholder_frame(
        self,
        parent: ctk.CTkFrame,
        title: str,
        subtitle: str
    ) -> ctk.CTkFrame:
        """Create a placeholder frame for a view"""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)
        
        # Header label within content area
        content_header = ctk.CTkLabel(
            frame,
            text=title,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.color_accent
        )
        content_header.grid(row=0, column=0, padx=20, pady=15, sticky="w")
        
        # Placeholder box
        placeholder_box = ctk.CTkFrame(
            frame,
            fg_color="#2a2a2a",
            corner_radius=10
        )
        placeholder_box.grid(row=1, column=0, padx=20, pady=20, sticky="nsew")
        placeholder_box.grid_rowconfigure(0, weight=1)
        placeholder_box.grid_columnconfigure(0, weight=1)
        
        # Placeholder text
        placeholder_text = ctk.CTkLabel(
            placeholder_box,
            text=subtitle,
            font=ctk.CTkFont(size=13),
            text_color="#888888"
        )
        placeholder_text.grid(row=0, column=0, padx=20, pady=40)
        
        return frame

    def _create_config_view(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create the complete configuratie view with all input groups."""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        content_header = ctk.CTkLabel(
            frame,
            text="CONFIGURATIE",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.color_accent,
        )
        content_header.grid(row=0, column=0, padx=20, pady=(15, 10), sticky="w")

        scroll_frame = ctk.CTkScrollableFrame(
            frame,
            fg_color="transparent",
            corner_radius=0,
        )
        scroll_frame.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="nsew")
        scroll_frame.grid_columnconfigure(0, weight=1)

        self._create_group_one(scroll_frame).grid(
            row=0, column=0, padx=0, pady=(0, 14), sticky="ew"
        )
        self._create_group_two(scroll_frame).grid(
            row=1, column=0, padx=0, pady=(0, 14), sticky="ew"
        )
        self._create_group_three(scroll_frame).grid(
            row=2, column=0, padx=0, pady=(0, 14), sticky="ew"
        )
        self._create_group_four(scroll_frame).grid(
            row=3, column=0, padx=0, pady=(0, 18), sticky="ew"
        )

        self.start_button = ctk.CTkButton(
            scroll_frame,
            text="▶ Start Simulatie",
            font=ctk.CTkFont(size=16, weight="bold"),
            height=52,
            fg_color=self.color_accent,
            hover_color="#cf9218",
            text_color="#111111",
            corner_radius=12,
            command=self._handle_start_simulation,
        )
        self.start_button.grid(row=4, column=0, padx=0, pady=(0, 10), sticky="ew")

        return frame

    def _create_live_view(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create the live simulation view that polls simulation shared_state."""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)
        frame.grid_rowconfigure(3, weight=0)
        frame.grid_columnconfigure(0, weight=1)

        content_header = ctk.CTkLabel(
            frame,
            text="SIMULATIE",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.color_accent,
        )
        content_header.grid(row=0, column=0, padx=20, pady=(15, 10), sticky="w")

        station_scroll = ctk.CTkScrollableFrame(
            frame,
            fg_color="transparent",
            corner_radius=0,
        )
        station_scroll.grid(row=1, column=0, padx=20, pady=(0, 12), sticky="nsew")
        station_scroll.grid_columnconfigure(0, weight=1)
        self.live_stations_scroll_frame = station_scroll

        for idx, station_name in enumerate(STATION_NAMES):
            station_scroll.grid_rowconfigure(idx, minsize=70)
            block = self._create_live_station_block(station_scroll, station_name)
            block.grid(row=idx, column=0, padx=0, pady=(8, 8), sticky="ew")

        self.live_takt_chart_frame = ctk.CTkFrame(
            frame,
            fg_color="#1e1e1e",
            corner_radius=10,
            border_width=1,
            border_color="#343434",
        )
        self.live_takt_chart_frame.grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")

        footer = ctk.CTkFrame(
            frame,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        footer.grid(row=3, column=0, padx=20, pady=(0, 16), sticky="ew")
        footer.grid_columnconfigure(0, weight=1)

        self.status_label = ctk.CTkLabel(
            footer,
            text="Status: Wachten",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#c8c8c8",
        )
        self.status_label.grid(row=0, column=0, padx=15, pady=(12, 8), sticky="w")

        self.stop_button = ctk.CTkButton(
            footer,
            text="⏹ Stop",
            width=110,
            fg_color="#5a2a2a",
            hover_color="#703333",
            border_width=1,
            border_color="#874545",
            state="disabled",
            command=self._handle_stop_simulation,
        )
        self.stop_button.grid(row=0, column=1, padx=15, pady=(12, 8), sticky="e")

        self.pause_button = ctk.CTkButton(
            footer,
            text="⏸ Pauze",
            width=110,
            fg_color="#2a4a62",
            hover_color="#345d7a",
            border_width=1,
            border_color="#4f7a99",
            state="disabled",
            command=self._handle_pause_resume,
        )
        self.pause_button.grid(row=0, column=2, padx=(0, 15), pady=(12, 8), sticky="e")

        self.global_progress_bar = ctk.CTkProgressBar(
            footer,
            progress_color=self.color_accent,
            fg_color="#3b3b3b",
            height=16,
        )
        self.global_progress_bar.grid(row=1, column=0, padx=15, pady=(0, 8), sticky="ew")
        self.global_progress_bar.set(0.0)

        self.global_progress_label = ctk.CTkLabel(
            footer,
            text="Totaal: 0/0 beams verwerkt",
            font=ctk.CTkFont(size=12),
            text_color="#d0d0d0",
        )
        self.global_progress_label.grid(row=2, column=0, padx=15, pady=(0, 12), sticky="w")

        self.time_progress_label = ctk.CTkLabel(
            footer,
            text="Simulatietijd: 0.0 minuten verstreken",
            font=ctk.CTkFont(size=12),
            text_color="#d0d0d0",
        )
        self.time_progress_label.grid(row=3, column=0, padx=15, pady=(0, 6), sticky="w")

        self.pause_badge_label = ctk.CTkLabel(
            footer,
            text="⏸ GEPAUZEERD",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color="#E8A427",
        )
        self.pause_badge_label.grid(row=3, column=1, columnspan=2, padx=(0, 15), pady=(0, 6), sticky="w")
        self.pause_badge_label.grid_remove()

        self.time_progress_bar = ctk.CTkProgressBar(
            footer,
            progress_color=self.color_accent,
            fg_color="#3b3b3b",
            height=16,
            mode="determinate",
        )
        self.time_progress_bar.grid(row=4, column=0, columnspan=2, padx=15, pady=(0, 12), sticky="ew")
        self.time_progress_bar.set(0.0)

        self._render_live_takt_chart()

        return frame

    def _create_live_station_block(self, parent: ctk.CTkFrame, station_name: str) -> ctk.CTkFrame:
        """Create one station block for the live simulation stack."""
        block = ctk.CTkFrame(
            parent,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        block.grid_columnconfigure(0, weight=1)
        block.grid_columnconfigure(1, weight=1)

        station_label = ctk.CTkLabel(
            block,
            text=station_name,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#f0f0f0",
            anchor="w",
        )
        station_label.grid(row=0, column=0, padx=(10, 10), pady=(8, 2), sticky="w")

        processed_label = ctk.CTkLabel(
            block,
            text="0/0 beams processed",
            font=ctk.CTkFont(size=12),
            text_color="#b8b8b8",
            anchor="e",
        )
        processed_label.grid(row=0, column=1, padx=(10, 10), pady=(8, 2), sticky="e")
        self.station_processed_labels[station_name] = processed_label

        progress_bar = ctk.CTkProgressBar(
            block,
            progress_color=self.color_accent,
            fg_color="#3b3b3b",
            height=15,
        )
        progress_bar.grid(row=1, column=0, columnspan=2, padx=10, pady=(0, 6), sticky="ew")
        progress_bar.set(0.0)
        self.station_progress_bars[station_name] = progress_bar

        queue_frame = ctk.CTkFrame(block, fg_color="transparent")
        queue_frame.grid(row=2, column=0, columnspan=2, padx=5, pady=(0, 8), sticky="w")

        queue_labels: List[ctk.CTkLabel] = []
        for idx in range(5):
            queue_label = ctk.CTkLabel(
                queue_frame,
                text="□",
                font=ctk.CTkFont(size=16, weight="bold"),
                text_color="#666666",
                width=18,
            )
            queue_label.grid(row=0, column=idx, padx=(0, 4), sticky="w")
            queue_labels.append(queue_label)
        self.station_queue_labels[station_name] = queue_labels

        return block

    def _render_live_takt_chart(self) -> None:
        """Render or refresh the live takt-time chart in View 2."""
        if self.live_takt_chart_frame is None:
            return

        meta = self.shared_state.get("_meta", {}) if isinstance(self.shared_state, dict) else {}
        takt_times = list(meta.get("takt_times", []))
        exit_times = list(meta.get("exit_times", []))

        fig = plt.Figure(figsize=(8.2, 2.2), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        ax.set_title("Takttijd verloop (min)", fontsize=10)
        ax.set_xlabel("Profiel nummer", fontsize=9)
        ax.set_ylabel("min", fontsize=9)
        ax.grid(axis="y", alpha=0.25)

        if len(exit_times) < 2 or len(takt_times) == 0:
            ax.text(
                0.5,
                0.5,
                "Wacht op data...",
                transform=ax.transAxes,
                ha="center",
                va="center",
                color="#b0b0b0",
                fontsize=11,
            )
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            x_vals = list(range(1, len(takt_times) + 1))
            ax.plot(x_vals, takt_times, color="#E8A427", linewidth=2)
            rolling_avg = statistics.mean(takt_times)
            ax.axhline(rolling_avg, color="#9a9a9a", linestyle="--", linewidth=1.2)
            ax.set_xlim(1, len(takt_times))

        fig.tight_layout()
        if self.live_takt_canvas is not None:
            self.live_takt_canvas.get_tk_widget().destroy()
        self.live_takt_canvas = FigureCanvasTkAgg(fig, master=self.live_takt_chart_frame)
        self.live_takt_canvas.draw()
        self.live_takt_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

    def _create_results_view(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create View 3 with station/profile/takt result tabs."""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=1)

        content_header = ctk.CTkLabel(
            frame,
            text="RESULTATEN",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.color_accent,
        )
        content_header.grid(row=0, column=0, padx=20, pady=(15, 10), sticky="w")

        tabview = ctk.CTkTabview(
            frame,
            fg_color=self.color_bg_panel,
            segmented_button_selected_color=self.color_accent,
            segmented_button_selected_hover_color="#cf9218",
            segmented_button_unselected_color="#343434",
            segmented_button_unselected_hover_color="#3f3f3f",
            text_color="#f0f0f0",
        )
        tabview.grid(row=1, column=0, padx=20, pady=(0, 16), sticky="nsew")

        tabview.add("Stations")
        tabview.add("Profielen")
        tabview.add("Takttijd")

        stations_tab = tabview.tab("Stations")
        profiles_tab = tabview.tab("Profielen")
        takt_tab = tabview.tab("Takttijd")
        stations_tab.grid_rowconfigure(1, weight=1)
        stations_tab.grid_columnconfigure(0, weight=1)
        profiles_tab.grid_rowconfigure(1, weight=1)
        profiles_tab.grid_columnconfigure(0, weight=1)
        takt_tab.grid_rowconfigure(1, weight=1)
        takt_tab.grid_columnconfigure(0, weight=1)

        self.results_stations_chart_frame = ctk.CTkFrame(
            stations_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_stations_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="ew")
        self.results_stations_table_frame = ctk.CTkScrollableFrame(
            stations_tab,
            fg_color="#262626",
            corner_radius=10,
        )
        self.results_stations_table_frame.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.results_stations_table_frame.grid_columnconfigure(0, weight=1)

        self.results_profiles_chart_frame = ctk.CTkFrame(
            profiles_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_profiles_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="ew")
        self.results_profiles_table_frame = ctk.CTkScrollableFrame(
            profiles_tab,
            fg_color="#262626",
            corner_radius=10,
        )
        self.results_profiles_table_frame.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.results_profiles_table_frame.grid_columnconfigure(0, weight=1)

        self.results_takt_chart_frame = ctk.CTkFrame(
            takt_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_takt_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="nsew")

        self.results_takt_stats_frame = ctk.CTkFrame(
            takt_tab,
            fg_color="#262626",
            corner_radius=10,
        )
        self.results_takt_stats_frame.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="ew")

        self.results_stations_warning_label = ctk.CTkLabel(
            stations_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_stations_warning_label.place(relx=0.5, rely=0.5, anchor="center")

        self.results_profiles_warning_label = ctk.CTkLabel(
            profiles_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_profiles_warning_label.place(relx=0.5, rely=0.5, anchor="center")

        self.results_takt_warning_label = ctk.CTkLabel(
            takt_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_takt_warning_label.place(relx=0.5, rely=0.5, anchor="center")

        self._show_results_no_data()
        return frame

    def _show_results_no_data(self) -> None:
        """Display no-data warning in all results tabs."""
        if self.results_stations_chart_frame is not None:
            self.results_stations_chart_frame.grid_remove()
        if self.results_stations_table_frame is not None:
            self.results_stations_table_frame.grid_remove()
        if self.results_profiles_chart_frame is not None:
            self.results_profiles_chart_frame.grid_remove()
        if self.results_profiles_table_frame is not None:
            self.results_profiles_table_frame.grid_remove()
        if self.results_takt_chart_frame is not None:
            self.results_takt_chart_frame.grid_remove()
        if self.results_takt_stats_frame is not None:
            self.results_takt_stats_frame.grid_remove()
        if self.results_stations_warning_label is not None:
            self.results_stations_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_profiles_warning_label is not None:
            self.results_profiles_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_takt_warning_label is not None:
            self.results_takt_warning_label.place(relx=0.5, rely=0.5, anchor="center")

    def _show_results_content(self) -> None:
        """Display charts and tables in all result tabs."""
        if self.results_stations_warning_label is not None:
            self.results_stations_warning_label.place_forget()
        if self.results_profiles_warning_label is not None:
            self.results_profiles_warning_label.place_forget()
        if self.results_takt_warning_label is not None:
            self.results_takt_warning_label.place_forget()
        if self.results_stations_chart_frame is not None:
            self.results_stations_chart_frame.grid()
        if self.results_stations_table_frame is not None:
            self.results_stations_table_frame.grid()
        if self.results_profiles_chart_frame is not None:
            self.results_profiles_chart_frame.grid()
        if self.results_profiles_table_frame is not None:
            self.results_profiles_table_frame.grid()
        if self.results_takt_chart_frame is not None:
            self.results_takt_chart_frame.grid()
        if self.results_takt_stats_frame is not None:
            self.results_takt_stats_frame.grid()

    def _refresh_results_view(self) -> None:
        """Refresh View 3 charts/tables from the latest simulation object."""
        if self.latest_factory is None:
            self._show_results_no_data()
            return

        self._show_results_content()
        self._render_stations_results()
        self._render_profiles_results()
        self._render_takt_results()

    def _render_stations_results(self) -> None:
        """Render Stations tab chart and table."""
        if self.results_stations_chart_frame is None or self.results_stations_table_frame is None:
            return

        factory = self.latest_factory
        station_names = list(factory.station_sequence)
        occupation = [factory.get_station_occupation(name) for name in station_names]
        avg_wait = [factory.stations[name].get_average_waiting_time() for name in station_names]
        blocked = [factory.stations[name].stats.blocked_time for name in station_names]

        fig = plt.Figure(figsize=(8.5, 3.2), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")

        x_vals = list(range(len(station_names)))
        width = 0.24
        ax.bar([x - width for x in x_vals], occupation, width=width, color="#E8A427", label="Bezettingsgraad (%)")
        ax.bar(x_vals, avg_wait, width=width, color="#4A9EFF", label="Gem. wachttijd (min)")
        ax.bar([x + width for x in x_vals], blocked, width=width, color="#FF6B6B", label="Blokkeer-tijd (min)")

        ax.set_xticks(x_vals)
        ax.set_xticklabels(station_names, rotation=45, ha="right", fontsize=9)
        ax.grid(axis="y", alpha=0.25)
        ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()

        if self.results_stations_canvas is not None:
            self.results_stations_canvas.get_tk_widget().destroy()
        self.results_stations_canvas = FigureCanvasTkAgg(fig, master=self.results_stations_chart_frame)
        self.results_stations_canvas.draw()
        self.results_stations_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        headers = [
            "Station",
            "Servers",
            "Verwerkt",
            "Bezetting%",
            "Gem.wacht (min)",
            "Max queue",
            "Blokkeer-tijd (min)",
        ]
        rows: List[List[str]] = []
        for idx, station_name in enumerate(station_names):
            station = factory.stations[station_name]
            row_values = [
                station_name,
                str(station.num_servers),
                str(station.stats.beams_processed),
                f"{factory.get_station_occupation(station_name):.1f}",
                f"{station.get_average_waiting_time():.2f}",
                str(station.stats.max_queue_length),
                f"{station.stats.blocked_time:.2f}",
            ]
            rows.append(row_values)

        self._build_aligned_results_table(
            self.results_stations_table_frame,
            headers,
            rows,
            [150, 80, 80, 100, 120, 100, 140],
        )

    def _render_profiles_results(self) -> None:
        """Render Profielen tab chart and table."""
        if self.results_profiles_chart_frame is None or self.results_profiles_table_frame is None:
            return

        factory = self.latest_factory
        type_counts: Dict[str, int] = {}
        avg_cycle_times: Dict[str, float] = {}
        for beam_type in BEAM_TYPES:
            beams = factory.beam_stats.get(beam_type, [])
            type_counts[beam_type] = len(beams)
            durations = [
                beam.completion_time - beam.creation_time
                for beam in beams
                if beam.completion_time is not None
            ]
            avg_cycle_times[beam_type] = statistics.mean(durations) if durations else 0.0

        fig = plt.Figure(figsize=(8.0, 3.2), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")

        bar_colors = [QUEUE_COLOR_MAP[beam_type] for beam_type in BEAM_TYPES]
        ax.bar(BEAM_TYPES, [avg_cycle_times[beam_type] for beam_type in BEAM_TYPES], color=bar_colors)
        ax.set_ylabel("Gem. doorlooptijd (min)")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()

        if self.results_profiles_canvas is not None:
            self.results_profiles_canvas.get_tk_widget().destroy()
        self.results_profiles_canvas = FigureCanvasTkAgg(fig, master=self.results_profiles_chart_frame)
        self.results_profiles_canvas.draw()
        self.results_profiles_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        headers = ["Type", "Aantal", "Gem. doorlooptijd (min)"]
        rows: List[List[str]] = []
        for idx, beam_type in enumerate(BEAM_TYPES):
            row_values = [
                beam_type,
                str(type_counts[beam_type]),
                f"{avg_cycle_times[beam_type]:.2f}",
            ]
            rows.append(row_values)

        self._build_aligned_results_table(
            self.results_profiles_table_frame,
            headers,
            rows,
            [150, 100, 200],
        )

    def _render_takt_results(self) -> None:
        """Render Takttijd tab chart and summary boxes."""
        if self.results_takt_chart_frame is None or self.results_takt_stats_frame is None:
            return

        meta = self.shared_state.get("_meta", {}) if isinstance(self.shared_state, dict) else {}
        takt_times = list(meta.get("takt_times", []))

        fig = plt.Figure(figsize=(8.7, 3.8), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        ax.set_title("Takttijd verloop (min)")
        ax.set_xlabel("Profiel nummer")
        ax.set_ylabel("minuten")
        ax.grid(axis="y", alpha=0.25)

        if not takt_times:
            ax.text(
                0.5,
                0.5,
                "Wacht op data...",
                transform=ax.transAxes,
                ha="center",
                va="center",
                color="#b0b0b0",
                fontsize=12,
            )
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            x_vals = list(range(1, len(takt_times) + 1))
            ax.plot(x_vals, takt_times, color="#E8A427", linewidth=2)
            avg_takt = statistics.mean(takt_times)
            ax.axhline(avg_takt, color="#9a9a9a", linestyle="--", linewidth=1.2)
            ax.set_xlim(1, len(takt_times))

        fig.tight_layout()
        if self.results_takt_canvas is not None:
            self.results_takt_canvas.get_tk_widget().destroy()
        self.results_takt_canvas = FigureCanvasTkAgg(fig, master=self.results_takt_chart_frame)
        self.results_takt_canvas.draw()
        self.results_takt_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        for child in self.results_takt_stats_frame.winfo_children():
            child.destroy()

        if takt_times:
            avg_val = statistics.mean(takt_times)
            min_val = min(takt_times)
            max_val = max(takt_times)
        else:
            avg_val = 0.0
            min_val = 0.0
            max_val = 0.0

        stats = [
            f"Gem. takttijd: {avg_val:.1f} min",
            f"Min: {min_val:.1f} min",
            f"Max: {max_val:.1f} min",
        ]
        for idx, label_text in enumerate(stats):
            box = ctk.CTkFrame(
                self.results_takt_stats_frame,
                fg_color="#303030",
                corner_radius=10,
                border_width=1,
                border_color="#3d3d3d",
            )
            box.grid(row=0, column=idx, padx=8, pady=10, sticky="ew")
            self.results_takt_stats_frame.grid_columnconfigure(idx, weight=1)
            label = ctk.CTkLabel(
                box,
                text=label_text,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color="#e8e8e8",
            )
            label.pack(padx=10, pady=10)

    def _build_aligned_results_table(
        self,
        parent: ctk.CTkScrollableFrame,
        headers: List[str],
        rows: List[List[str]],
        min_widths: List[int],
    ) -> None:
        """Build a fixed-column grid table where values align directly under headers."""
        for child in parent.winfo_children():
            child.destroy()

        cell_padx = 8
        for col_idx, min_width in enumerate(min_widths):
            parent.grid_columnconfigure(col_idx, minsize=min_width, weight=1)

        for col_idx, header in enumerate(headers):
            header_label = ctk.CTkLabel(
                parent,
                text=header,
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color="#f0f0f0",
                fg_color="#202020",
                corner_radius=0,
                anchor="w",
            )
            header_label.grid(row=0, column=col_idx, padx=cell_padx, pady=(0, 0), sticky="nsew")

        for row_idx, row_values in enumerate(rows, start=1):
            row_color = "#2b2b2b" if (row_idx - 1) % 2 == 0 else "#333333"
            for col_idx, value in enumerate(row_values):
                cell = ctk.CTkLabel(
                    parent,
                    text=value,
                    font=ctk.CTkFont(size=12),
                    text_color="#e5e5e5",
                    fg_color=row_color,
                    corner_radius=0,
                    anchor="w",
                )
                cell.grid(row=row_idx, column=col_idx, padx=cell_padx, pady=(0, 0), sticky="nsew")

    def _create_compare_view(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create View 4 for comparing saved simulation runs."""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_columnconfigure(0, weight=0)
        frame.grid_columnconfigure(1, weight=1)

        header = ctk.CTkLabel(
            frame,
            text="VERGELIJKEN",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color=self.color_accent,
        )
        header.grid(row=0, column=0, columnspan=2, padx=20, pady=(15, 10), sticky="w")

        left_panel = ctk.CTkFrame(
            frame,
            fg_color=self.color_bg_panel,
            width=220,
            corner_radius=10,
            border_width=1,
            border_color="#3a3a3a",
        )
        left_panel.grid(row=1, column=0, padx=(20, 10), pady=(0, 16), sticky="ns")
        left_panel.grid_propagate(False)
        left_panel.grid_rowconfigure(1, weight=1)
        left_panel.grid_columnconfigure(0, weight=1)

        left_title = ctk.CTkLabel(
            left_panel,
            text="Opgeslagen runs",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color="#f0f0f0",
        )
        left_title.grid(row=0, column=0, padx=10, pady=(10, 8), sticky="w")

        self.compare_runs_scroll = ctk.CTkScrollableFrame(
            left_panel,
            fg_color="#252525",
            corner_radius=8,
        )
        self.compare_runs_scroll.grid(row=1, column=0, padx=10, pady=(0, 10), sticky="nsew")
        self.compare_runs_scroll.grid_columnconfigure(0, weight=1)

        self.compare_save_button = ctk.CTkButton(
            left_panel,
            text="💾 Sla huidige run op",
            fg_color=self.color_accent,
            hover_color="#cf9218",
            text_color="#111111",
            state="disabled",
            command=self._handle_save_current_run,
        )
        self.compare_save_button.grid(row=2, column=0, padx=10, pady=(0, 10), sticky="ew")

        right_panel = ctk.CTkFrame(
            frame,
            fg_color=self.color_bg_panel,
            corner_radius=10,
            border_width=1,
            border_color="#3a3a3a",
        )
        right_panel.grid(row=1, column=1, padx=(10, 20), pady=(0, 16), sticky="nsew")
        right_panel.grid_rowconfigure(2, weight=1)
        right_panel.grid_columnconfigure(0, weight=1)

        self.compare_metric_menu = ctk.CTkOptionMenu(
            right_panel,
            values=[
                "Bezettingsgraad (%)",
                "Gem. wachttijd (min)",
                "Blokkeer-tijd (min)",
                "Gem. doorlooptijd per type",
                "Gem. takttijd (min)",
            ],
            variable=self.compare_metric_var,
            fg_color=self.color_bg_input,
            button_color=self.color_accent,
            button_hover_color="#cf9218",
            dropdown_fg_color="#2f2f2f",
            command=lambda _: self._refresh_compare_view(),
        )
        self.compare_metric_menu.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="w")

        self.compare_chart_frame = ctk.CTkFrame(
            right_panel,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.compare_chart_frame.grid(row=1, column=0, padx=12, pady=(0, 10), sticky="ew")

        self.compare_table_frame = ctk.CTkScrollableFrame(
            right_panel,
            fg_color="#262626",
            corner_radius=10,
        )
        self.compare_table_frame.grid(row=2, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.compare_table_frame.grid_columnconfigure(0, weight=1)

        self.compare_empty_label = ctk.CTkLabel(
            right_panel,
            text="💾 Sla runs op om te vergelijken",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#cfcfcf",
        )
        self.compare_empty_label.place(relx=0.5, rely=0.52, anchor="center")

        self._refresh_saved_runs_list()
        self._refresh_compare_view()
        return frame

    def _refresh_saved_runs_list(self) -> None:
        """Refresh left-panel cards for saved runs in Vergelijken view."""
        if self.compare_runs_scroll is None:
            return

        for child in self.compare_runs_scroll.winfo_children():
            child.destroy()

        if not self.saved_runs:
            empty_label = ctk.CTkLabel(
                self.compare_runs_scroll,
                text="Nog geen runs",
                font=ctk.CTkFont(size=12),
                text_color="#9f9f9f",
            )
            empty_label.grid(row=0, column=0, padx=8, pady=10, sticky="w")
            return

        for idx, run in enumerate(self.saved_runs):
            is_selected = self.selected_saved_run_index == idx
            card = ctk.CTkFrame(
                self.compare_runs_scroll,
                fg_color=self.color_accent if is_selected else "#2f2f2f",
                corner_radius=8,
                border_width=1,
                border_color=self.color_accent if is_selected else "#3d3d3d",
            )
            card.grid(row=idx, column=0, padx=4, pady=6, sticky="ew")
            card.grid_columnconfigure(0, weight=1)

            text_color = "#151515" if is_selected else "#f0f0f0"
            sub_text_color = "#252525" if is_selected else "#bbbbbb"

            title_btn = ctk.CTkButton(
                card,
                text=run["name"],
                fg_color="transparent",
                hover_color="#00000000",
                text_color=text_color,
                anchor="w",
                command=lambda i=idx: self._select_saved_run(i),
            )
            title_btn.grid(row=0, column=0, padx=6, pady=(6, 2), sticky="ew")

            details = ctk.CTkLabel(
                card,
                text=(
                    f"Mode {run['mode']}\n"
                    f"Beams: {run['beam_count']}\n"
                    f"Duur: {run['duration']:.1f} min"
                ),
                font=ctk.CTkFont(size=11),
                text_color=sub_text_color,
                justify="left",
                anchor="w",
            )
            details.grid(row=1, column=0, padx=10, pady=(0, 4), sticky="w")

            delete_btn = ctk.CTkButton(
                card,
                text="🗑 Verwijder",
                height=26,
                fg_color="#5a2a2a",
                hover_color="#703333",
                text_color="#f3d7d7",
                command=lambda i=idx: self._delete_saved_run(i),
            )
            delete_btn.grid(row=2, column=0, padx=8, pady=(0, 8), sticky="ew")

    def _select_saved_run(self, index: int) -> None:
        """Select a run card in the saved-runs list."""
        self.selected_saved_run_index = index
        self._refresh_saved_runs_list()

    def _delete_saved_run(self, index: int) -> None:
        """Delete a saved run and refresh comparison outputs."""
        if index < 0 or index >= len(self.saved_runs):
            return
        self.saved_runs.pop(index)
        if self.selected_saved_run_index is not None:
            if self.selected_saved_run_index == index:
                self.selected_saved_run_index = None
            elif self.selected_saved_run_index > index:
                self.selected_saved_run_index -= 1
        self._refresh_saved_runs_list()
        self._refresh_compare_view()

    def _handle_save_current_run(self) -> None:
        """Save the current run into the Vergelijken run list."""
        if self.latest_factory is None or self.latest_run_info is None:
            return

        dialog = ctk.CTkInputDialog(
            text="Voer een naam in voor deze run:",
            title="Run opslaan",
        )
        run_name = dialog.get_input()
        if run_name is None:
            return
        run_name = run_name.strip()
        if not run_name:
            run_name = f"Run {self.saved_run_counter}"

        self.saved_run_counter += 1
        info = self.latest_run_info
        self.saved_runs.append(
            {
                "name": run_name,
                "factory": self.latest_factory,
                "mode": int(info.get("mode", 2)),
                "beam_count": int(info.get("beam_count", 0)),
                "duration": float(info.get("duration", 0.0)),
                "shared_meta": dict(self.shared_state.get("_meta", {})),
            }
        )
        self.selected_saved_run_index = len(self.saved_runs) - 1
        self._refresh_saved_runs_list()
        self._refresh_compare_view()

    def _get_metric_data_for_run(self, run: Dict[str, Any], metric: str) -> Tuple[List[str], List[float]]:
        """Return comparison categories and values for one run and selected metric."""
        factory = run["factory"]
        if metric == "Bezettingsgraad (%)":
            categories = list(factory.station_sequence)
            values = [factory.get_station_occupation(name) for name in categories]
            return categories, values
        if metric == "Gem. wachttijd (min)":
            categories = list(factory.station_sequence)
            values = [factory.stations[name].get_average_waiting_time() for name in categories]
            return categories, values
        if metric == "Blokkeer-tijd (min)":
            categories = list(factory.station_sequence)
            values = [factory.stations[name].stats.blocked_time for name in categories]
            return categories, values
        if metric == "Gem. doorlooptijd per type":
            categories = list(BEAM_TYPES)
            values: List[float] = []
            for beam_type in categories:
                beams = factory.beam_stats.get(beam_type, [])
                durations = [
                    b.completion_time - b.creation_time
                    for b in beams
                    if b.completion_time is not None
                ]
                values.append(statistics.mean(durations) if durations else 0.0)
            return categories, values

        categories = ["Gem. takttijd"]
        takt_times = list(run.get("shared_meta", {}).get("takt_times", []))
        avg_takt = statistics.mean(takt_times) if takt_times else 0.0
        return categories, [avg_takt]

    def _refresh_compare_view(self) -> None:
        """Refresh comparison chart and table for current saved runs and metric."""
        self._update_export_button_state()
        if self.compare_save_button is not None:
            self.compare_save_button.configure(
                state="normal" if self.latest_factory is not None else "disabled"
            )

        if self.compare_chart_frame is None or self.compare_table_frame is None:
            return

        for child in self.compare_table_frame.winfo_children():
            child.destroy()
        if self.compare_chart_canvas is not None:
            self.compare_chart_canvas.get_tk_widget().destroy()
            self.compare_chart_canvas = None

        if len(self.saved_runs) < 1:
            self.compare_chart_frame.grid_remove()
            self.compare_table_frame.grid_remove()
            if self.compare_empty_label is not None:
                self.compare_empty_label.place(relx=0.5, rely=0.52, anchor="center")
            return

        if self.compare_empty_label is not None:
            self.compare_empty_label.place_forget()
        self.compare_chart_frame.grid()
        self.compare_table_frame.grid()

        metric = self.compare_metric_var.get()
        categories, _ = self._get_metric_data_for_run(self.saved_runs[0], metric)
        run_values = [self._get_metric_data_for_run(run, metric)[1] for run in self.saved_runs]

        fig = plt.Figure(figsize=(8.7, 3.4), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        ax.grid(axis="y", alpha=0.25)

        x_vals = list(range(len(categories)))
        run_count = max(1, len(self.saved_runs))
        bar_width = min(0.8 / run_count, 0.28)
        colors = plt.get_cmap("tab10").colors

        for run_idx, run in enumerate(self.saved_runs):
            offset = (run_idx - (run_count - 1) / 2.0) * bar_width
            positions = [x + offset for x in x_vals]
            ax.bar(
                positions,
                run_values[run_idx],
                width=bar_width,
                label=run["name"],
                color=colors[run_idx % len(colors)],
            )

        ax.set_xticks(x_vals)
        if metric == "Gem. doorlooptijd per type":
            ax.set_xticklabels(categories)
        else:
            ax.set_xticklabels(categories, rotation=45, ha="right")
        ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()

        self.compare_chart_canvas = FigureCanvasTkAgg(fig, master=self.compare_chart_frame)
        self.compare_chart_canvas.draw()
        self.compare_chart_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        table_headers = ["Run"] + categories
        table_rows: List[List[str]] = []
        for run_idx, run in enumerate(self.saved_runs):
            values = [f"{value:.2f}" for value in run_values[run_idx]]
            table_rows.append([run["name"]] + values)

        min_widths = [150] + [120 for _ in categories]
        self._build_aligned_results_table(
            self.compare_table_frame,
            table_headers,
            table_rows,
            min_widths,
        )

    def _update_export_button_state(self) -> None:
        """Enable export only when at least one simulation result is available."""
        if self.export_excel_button is None:
            return
        self.export_excel_button.configure(
            state="normal" if self.latest_factory is not None else "disabled"
        )

    def _show_export_feedback(self, text: str, is_error: bool = False) -> None:
        """Show a small popup with export status feedback."""
        popup = ctk.CTkToplevel(self)
        popup.title("Export")
        popup.geometry("460x120")
        popup.resizable(False, False)
        popup.transient(self)
        popup.grab_set()

        label = ctk.CTkLabel(
            popup,
            text=text,
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#ff7b7b" if is_error else "#52d273",
            wraplength=420,
            justify="center",
        )
        label.pack(padx=14, pady=(20, 10), fill="both", expand=True)

        close_btn = ctk.CTkButton(
            popup,
            text="Sluiten",
            width=110,
            command=popup.destroy,
            fg_color="#3a3a3a",
            hover_color="#4a4a4a",
        )
        close_btn.pack(pady=(0, 10))

    def _style_excel_header(self, sheet: Any, headers: List[str]) -> None:
        """Write header row with bold text and orange background."""
        if self._excel_font_cls is None or self._excel_fill_cls is None:
            return

        fill = self._excel_fill_cls(start_color="E8A427", end_color="E8A427", fill_type="solid")
        for col_idx, header in enumerate(headers, start=1):
            cell = sheet.cell(row=1, column=col_idx, value=header)
            cell.font = self._excel_font_cls(bold=True)
            cell.fill = fill

    def _autofit_excel_columns(self, sheet: Any) -> None:
        """Auto-size columns by content width with a minimum width."""
        if self._excel_get_column_letter is None:
            return

        for column_cells in sheet.columns:
            max_len = 0
            column_index = column_cells[0].column
            for cell in column_cells:
                value = "" if cell.value is None else str(cell.value)
                max_len = max(max_len, len(value))
            sheet.column_dimensions[self._excel_get_column_letter(column_index)].width = max(15, min(max_len + 2, 60))

    def _apply_excel_data_formatting(self, sheet: Any, start_row: int, end_row: int, numeric_columns: List[int]) -> None:
        """Apply alternating row colors and numeric precision for data rows."""
        if self._excel_fill_cls is None:
            return

        fill_white = self._excel_fill_cls(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
        fill_gray = self._excel_fill_cls(start_color="F5F5F5", end_color="F5F5F5", fill_type="solid")

        for row in range(start_row, end_row + 1):
            fill = fill_white if (row - start_row) % 2 == 0 else fill_gray
            for cell in sheet[row]:
                cell.fill = fill

            for col_idx in numeric_columns:
                cell = sheet.cell(row=row, column=col_idx)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = "0.00"

    def _export_to_excel(self) -> None:
        """Export latest simulation and compare data to an Excel workbook."""
        if self.latest_factory is None:
            self._show_export_feedback("❌ Start eerst een simulatie", is_error=True)
            return

        try:
            openpyxl_module = importlib.import_module("openpyxl")
            styles_module = importlib.import_module("openpyxl.styles")
            utils_module = importlib.import_module("openpyxl.utils")
        except ImportError:
            self._show_export_feedback("❌ Installeer openpyxl: pip install openpyxl", is_error=True)
            return

        Workbook = openpyxl_module.Workbook
        Font = styles_module.Font
        PatternFill = styles_module.PatternFill
        self._excel_font_cls = Font
        self._excel_fill_cls = PatternFill
        self._excel_get_column_letter = utils_module.get_column_letter

        filename = filedialog.asksaveasfilename(
            title="Exporteer Excel",
            defaultextension=".xlsx",
            filetypes=[("Excel", "*.xlsx")],
        )
        if not filename:
            return

        factory = self.latest_factory
        meta = self.shared_state.get("_meta", {}) if isinstance(self.shared_state, dict) else {}
        takt_times = list(meta.get("takt_times", []))

        workbook = Workbook()

        sheet1 = workbook.active
        sheet1.title = "Station Statistieken"
        headers1 = [
            "Station",
            "Servers",
            "Beams Verwerkt",
            "Bezettingsgraad (%)",
            "Gem. Wachttijd (min)",
            "Max Queue",
            "Blokkeer-tijd (min)",
        ]
        self._style_excel_header(sheet1, headers1)
        row_idx = 2
        for station_name in factory.station_sequence:
            station = factory.stations[station_name]
            sheet1.cell(row=row_idx, column=1, value=station_name)
            sheet1.cell(row=row_idx, column=2, value=station.num_servers)
            sheet1.cell(row=row_idx, column=3, value=station.stats.beams_processed)
            sheet1.cell(row=row_idx, column=4, value=round(factory.get_station_occupation(station_name), 2))
            sheet1.cell(row=row_idx, column=5, value=round(station.get_average_waiting_time(), 2))
            sheet1.cell(row=row_idx, column=6, value=station.stats.max_queue_length)
            sheet1.cell(row=row_idx, column=7, value=round(station.stats.blocked_time, 2))
            row_idx += 1
        self._apply_excel_data_formatting(sheet1, 2, row_idx - 1, [2, 3, 4, 5, 6, 7])
        self._autofit_excel_columns(sheet1)

        sheet2 = workbook.create_sheet(title="Profiel Doorlooptijden")
        headers2 = ["Type", "Aantal", "Gem. Doorlooptijd (min)"]
        self._style_excel_header(sheet2, headers2)
        row_idx = 2
        for beam_type in BEAM_TYPES:
            beams = factory.beam_stats.get(beam_type, [])
            durations = [
                beam.completion_time - beam.creation_time
                for beam in beams
                if beam.completion_time is not None
            ]
            avg_duration = statistics.mean(durations) if durations else 0.0
            sheet2.cell(row=row_idx, column=1, value=beam_type)
            sheet2.cell(row=row_idx, column=2, value=len(beams))
            sheet2.cell(row=row_idx, column=3, value=round(avg_duration, 2))
            row_idx += 1
        self._apply_excel_data_formatting(sheet2, 2, row_idx - 1, [2, 3])
        self._autofit_excel_columns(sheet2)

        sheet3 = workbook.create_sheet(title="Takttijd Verloop")
        headers3 = ["Profiel Nr.", "Takttijd (min)"]
        self._style_excel_header(sheet3, headers3)
        for idx, takt in enumerate(takt_times, start=2):
            sheet3.cell(row=idx, column=1, value=idx - 1)
            sheet3.cell(row=idx, column=2, value=round(float(takt), 2))

        takt_end_row = max(1, len(takt_times)) + 1
        self._apply_excel_data_formatting(sheet3, 2, takt_end_row, [1, 2])

        summary_start = takt_end_row + 2
        summary_fill = PatternFill(start_color="E8A427", end_color="E8A427", fill_type="solid")
        summary_labels = ["Gem.", "Min", "Max takttijd"]
        if takt_times:
            summary_values = [
                round(statistics.mean(takt_times), 2),
                round(min(takt_times), 2),
                round(max(takt_times), 2),
            ]
        else:
            summary_values = [0.0, 0.0, 0.0]

        for idx, label in enumerate(summary_labels):
            label_cell = sheet3.cell(row=summary_start + idx, column=1, value=label)
            label_cell.font = Font(bold=True)
            label_cell.fill = summary_fill
            value_cell = sheet3.cell(row=summary_start + idx, column=2, value=summary_values[idx])
            value_cell.number_format = "0.00"
        self._autofit_excel_columns(sheet3)

        sheet4 = workbook.create_sheet(title="Runs Vergelijking")
        if self.saved_runs:
            block_headers = [f"Blokkeer {station}" for station in STATION_NAMES]
            cycle_headers = [f"Doorlooptijd {beam_type}" for beam_type in BEAM_TYPES]
            headers4 = ["Run Naam", "Mode", "Beams", "Duur (min)"] + block_headers + cycle_headers
            self._style_excel_header(sheet4, headers4)

            row_idx = 2
            for run in self.saved_runs:
                run_factory = run["factory"]
                row_values: List[Any] = [
                    run.get("name", "Onbekend"),
                    int(run.get("mode", 0)),
                    int(run.get("beam_count", 0)),
                    round(float(run.get("duration", 0.0)), 2),
                ]

                for station in STATION_NAMES:
                    row_values.append(round(run_factory.stations[station].stats.blocked_time, 2))

                for beam_type in BEAM_TYPES:
                    beams = run_factory.beam_stats.get(beam_type, [])
                    durations = [
                        beam.completion_time - beam.creation_time
                        for beam in beams
                        if beam.completion_time is not None
                    ]
                    avg_duration = statistics.mean(durations) if durations else 0.0
                    row_values.append(round(avg_duration, 2))

                for col_idx, value in enumerate(row_values, start=1):
                    sheet4.cell(row=row_idx, column=col_idx, value=value)
                row_idx += 1

            numeric_columns = list(range(2, 4 + len(STATION_NAMES) + len(BEAM_TYPES) + 1))
            self._apply_excel_data_formatting(sheet4, 2, row_idx - 1, numeric_columns)
        else:
            sheet4["A1"] = "Geen opgeslagen runs"
            sheet4["A1"].font = Font(bold=True)

        self._autofit_excel_columns(sheet4)

        try:
            workbook.save(filename)
        except Exception as exc:
            self._show_export_feedback(f"❌ Export mislukt: {exc}", is_error=True)
            return

        self._show_export_feedback(f"✅ Geëxporteerd naar {os.path.basename(filename)}")

    def _create_group_frame(self, parent: ctk.CTkFrame, title: str, subtitle: str) -> ctk.CTkFrame:
        """Create a styled container for a configuration input group."""
        group_frame = ctk.CTkFrame(
            parent,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        group_frame.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            group_frame,
            text=title,
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#ffffff",
        )
        title_label.grid(row=0, column=0, padx=15, pady=(14, 4), sticky="w")

        subtitle_label = ctk.CTkLabel(
            group_frame,
            text=subtitle,
            font=ctk.CTkFont(size=12),
            text_color="#9a9a9a",
        )
        subtitle_label.grid(row=1, column=0, padx=15, pady=(0, 12), sticky="w")

        return group_frame

    def _create_labeled_entry(
        self,
        parent: ctk.CTkFrame,
        row: int,
        column: int,
        label: str,
        variable: tk.StringVar,
    ) -> ctk.CTkEntry:
        """Create a label and entry pair inside a two-column group grid."""
        field_frame = ctk.CTkFrame(parent, fg_color="transparent")
        field_frame.grid(row=row, column=column, padx=10, pady=8, sticky="ew")
        field_frame.grid_columnconfigure(0, weight=1)

        field_label = ctk.CTkLabel(
            field_frame,
            text=label,
            font=ctk.CTkFont(size=13),
            text_color="#d8d8d8",
            anchor="w",
        )
        field_label.grid(row=0, column=0, pady=(0, 6), sticky="w")

        entry = ctk.CTkEntry(
            field_frame,
            textvariable=variable,
            fg_color=self.color_bg_input,
            border_color="#444444",
            height=36,
        )
        entry.grid(row=1, column=0, sticky="ew")
        self._register_config_control(entry)
        return entry

    def _register_config_control(self, control: Any) -> None:
        """Track a configuratie input control so it can be enabled/disabled per run."""
        self.config_controls.append(control)

    def _set_config_controls_running_state(self, is_running: bool) -> None:
        """Disable configuratie controls during a run and restore them afterward."""
        if self.config_controls_locked == is_running:
            return

        self.config_controls_locked = is_running
        state = "disabled" if is_running else "normal"
        for control in self.config_controls:
            control.configure(state=state)

        if self.start_button is not None:
            if is_running:
                self.start_button.configure(state="disabled", text="⏳ Bezig...")
            else:
                self.start_button.configure(state="normal", text="▶ Start Simulatie")

    def _create_group_one(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create scheduling and run-control inputs."""
        group_frame = self._create_group_frame(
            parent,
            "GROUP 1 — Planning & Simulatie",
            "Selecteer de scheduling mode en basisparameters voor de run.",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=5, pady=(0, 10), sticky="ew")
        body.grid_columnconfigure((0, 1), weight=1)

        mode_frame = ctk.CTkFrame(body, fg_color="transparent")
        mode_frame.grid(row=0, column=0, padx=10, pady=8, sticky="ew")
        mode_frame.grid_columnconfigure(0, weight=1)

        mode_label = ctk.CTkLabel(
            mode_frame,
            text="Scheduling mode",
            font=ctk.CTkFont(size=13),
            text_color="#d8d8d8",
            anchor="w",
        )
        mode_label.grid(row=0, column=0, pady=(0, 6), sticky="w")

        mode_dropdown = ctk.CTkOptionMenu(
            mode_frame,
            values=["1 - Willekeurig", "2 - Vast", "3 - Custom"],
            variable=self.scheduling_mode_var,
            fg_color=self.color_bg_input,
            button_color=self.color_accent,
            button_hover_color="#cf9218",
            height=36,
            dropdown_fg_color="#2f2f2f",
        )
        mode_dropdown.grid(row=1, column=0, sticky="ew")
        self._register_config_control(mode_dropdown)

        self._create_labeled_entry(body, 0, 1, "Batch size", self.batch_size_var)
        self._create_labeled_entry(body, 1, 0, "Batch interval", self.batch_interval_var)
        self._create_labeled_entry(body, 1, 1, "Simulatie duur (min)", self.sim_duration_var)

        speed_frame = ctk.CTkFrame(body, fg_color="transparent")
        speed_frame.grid(row=2, column=0, columnspan=2, padx=10, pady=(14, 8), sticky="ew")
        speed_frame.grid_columnconfigure(0, weight=1)

        speed_header = ctk.CTkFrame(speed_frame, fg_color="transparent")
        speed_header.grid(row=0, column=0, sticky="ew")
        speed_header.grid_columnconfigure(0, weight=1)

        speed_label = ctk.CTkLabel(
            speed_header,
            text="Simulatie snelheid",
            font=ctk.CTkFont(size=13),
            text_color="#d8d8d8",
            anchor="w",
        )
        speed_label.grid(row=0, column=0, sticky="w")

        self.sim_speed_value_label = ctk.CTkLabel(
            speed_header,
            text=f"{self.sim_speed_var.get():.2f} sec/sim-min",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.color_accent,
        )
        self.sim_speed_value_label.grid(row=0, column=1, sticky="e")

        speed_slider = ctk.CTkSlider(
            speed_frame,
            from_=0.01,
            to=1.0,
            number_of_steps=99,
            variable=self.sim_speed_var,
            progress_color=self.color_accent,
            button_color=self.color_accent,
            button_hover_color="#cf9218",
            command=self._handle_speed_slider,
        )
        speed_slider.grid(row=1, column=0, pady=(8, 4), sticky="ew")
        self._register_config_control(speed_slider)

        speed_hint = ctk.CTkLabel(
            speed_frame,
            text="0.01 = zeer snel, 1.00 = langzaam / observeerbaar",
            font=ctk.CTkFont(size=11),
            text_color="#8d8d8d",
        )
        speed_hint.grid(row=2, column=0, sticky="w")

        fast_mode_switch = ctk.CTkSwitch(
            body,
            text="Snelle modus (geen animatie)",
            variable=self.fast_mode_var,
            onvalue=True,
            offvalue=False,
            progress_color=self.color_accent,
            button_color="#efefef",
            button_hover_color="#ffffff",
            text_color="#d8d8d8",
            font=ctk.CTkFont(size=13),
        )
        fast_mode_switch.grid(row=3, column=0, columnspan=2, padx=10, pady=(8, 6), sticky="w")
        self._register_config_control(fast_mode_switch)

        return group_frame

    def _create_group_two(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create beam-count inputs per type."""
        group_frame = self._create_group_frame(
            parent,
            "GROUP 2 — Aantallen per Profieltype",
            "Voer het aantal balken per type in voor de simulatie.",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=5, pady=(0, 10), sticky="ew")
        body.grid_columnconfigure((0, 1), weight=1)

        for index, beam_type in enumerate(BEAM_TYPES):
            row = index // 2
            column = index % 2
            self._create_labeled_entry(
                body,
                row,
                column,
                beam_type,
                self.beam_count_vars[beam_type],
            )

        return group_frame

    def _create_group_three(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create server-count sliders for each station."""
        group_frame = self._create_group_frame(
            parent,
            "GROUP 3 — Servers per Station",
            "Stel per station het aantal parallelle servers in (1 t/m 5).",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=15, pady=(0, 12), sticky="ew")
        body.grid_columnconfigure(1, weight=1)

        for row, station_name in enumerate(STATION_NAMES):
            station_label = ctk.CTkLabel(
                body,
                text=station_name,
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                anchor="w",
            )
            station_label.grid(row=row, column=0, padx=(0, 14), pady=8, sticky="w")

            slider = ctk.CTkSlider(
                body,
                from_=1,
                to=5,
                number_of_steps=4,
                variable=self.server_vars[station_name],
                progress_color=self.color_accent,
                button_color=self.color_accent,
                button_hover_color="#cf9218",
                command=lambda value, station=station_name: self._handle_server_slider(station, value),
            )
            slider.grid(row=row, column=1, padx=(0, 14), pady=8, sticky="ew")
            self._register_config_control(slider)

            value_label = ctk.CTkLabel(
                body,
                text=str(self.server_vars[station_name].get()),
                font=ctk.CTkFont(size=13, weight="bold"),
                text_color=self.color_accent,
                width=26,
            )
            value_label.grid(row=row, column=2, pady=8, sticky="e")
            self.server_value_labels[station_name] = value_label

        return group_frame

    def _create_group_four(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create the collapsible processing-times grid."""
        group_frame = ctk.CTkFrame(
            parent,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        group_frame.grid_columnconfigure(0, weight=1)

        header_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
        header_frame.grid(row=0, column=0, padx=15, pady=(12, 8), sticky="ew")
        header_frame.grid_columnconfigure(0, weight=1)

        title_frame = ctk.CTkFrame(header_frame, fg_color="transparent")
        title_frame.grid(row=0, column=0, sticky="w")

        title_label = ctk.CTkLabel(
            title_frame,
            text="GROUP 4 — Verwerkingstijden",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#ffffff",
        )
        title_label.grid(row=0, column=0, sticky="w")

        subtitle_label = ctk.CTkLabel(
            title_frame,
            text="Bewerk de standaard tijden per profieltype en station.",
            font=ctk.CTkFont(size=12),
            text_color="#9a9a9a",
        )
        subtitle_label.grid(row=1, column=0, pady=(4, 0), sticky="w")

        self.processing_toggle_button = ctk.CTkButton(
            header_frame,
            text="Toon tabel",
            width=110,
            fg_color="#383838",
            hover_color="#424242",
            border_width=1,
            border_color="#4a4a4a",
            command=self._toggle_processing_times,
        )
        self.processing_toggle_button.grid(row=0, column=1, rowspan=2, sticky="e")
        self._register_config_control(self.processing_toggle_button)

        self.processing_times_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
        self.processing_times_frame.grid(row=1, column=0, padx=15, pady=(0, 14), sticky="ew")
        self.processing_times_frame.grid_columnconfigure(0, minsize=110)

        for column, station_name in enumerate(STATION_NAMES, start=1):
            self.processing_times_frame.grid_columnconfigure(column, weight=1)
            station_label = ctk.CTkLabel(
                self.processing_times_frame,
                text=station_name,
                font=ctk.CTkFont(size=12, weight="bold"),
                text_color=self.color_accent,
                justify="center",
                wraplength=95,
            )
            station_label.grid(row=0, column=column, padx=6, pady=(0, 10), sticky="ew")

        beam_header = ctk.CTkLabel(
            self.processing_times_frame,
            text="Profieltype",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.color_accent,
        )
        beam_header.grid(row=0, column=0, padx=6, pady=(0, 10), sticky="w")

        for row, beam_type in enumerate(BEAM_TYPES, start=1):
            beam_label = ctk.CTkLabel(
                self.processing_times_frame,
                text=beam_type,
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                anchor="w",
            )
            beam_label.grid(row=row, column=0, padx=6, pady=6, sticky="w")

            for column, station_name in enumerate(STATION_NAMES, start=1):
                entry = ctk.CTkEntry(
                    self.processing_times_frame,
                    width=90,
                    height=34,
                    justify="center",
                    textvariable=self.processing_time_vars[(beam_type, station_name)],
                    fg_color=self.color_bg_input,
                    border_color="#444444",
                )
                entry.grid(row=row, column=column, padx=6, pady=6, sticky="ew")
                self.processing_time_entries[(beam_type, station_name)] = entry
                self._register_config_control(entry)

        self.processing_times_frame.grid_remove()
        return group_frame

    def _handle_speed_slider(self, value: float) -> None:
        """Update the speed label when the simulation speed slider changes."""
        self.sim_speed_value_label.configure(text=f"{float(value):.2f} sec/sim-min")

    def _handle_server_slider(self, station_name: str, value: float) -> None:
        """Round server slider values and update the visible count label."""
        rounded_value = int(round(float(value)))
        self.server_vars[station_name].set(rounded_value)
        self.server_value_labels[station_name].configure(text=str(rounded_value))

    def _toggle_processing_times(self) -> None:
        """Show or hide the processing-times matrix."""
        self.processing_times_visible = not self.processing_times_visible
        if self.processing_times_visible:
            self.processing_times_frame.grid()
            self.processing_toggle_button.configure(text="Verberg tabel")
        else:
            self.processing_times_frame.grid_remove()
            self.processing_toggle_button.configure(text="Toon tabel")

    def _handle_start_simulation(self) -> None:
        """Start simulation on a background thread and switch to live view."""
        if self.simulation_running:
            return

        config = self._collect_simulation_config()
        self.latest_factory = None
        self.latest_run_info = None
        self.total_beams_planned = int(sum(config["beam_counts"].values()))
        self.fast_mode_current_run = bool(config["fast_mode"])
        self.stop_event = threading.Event()
        self.pause_event = threading.Event()
        self.pause_event.set()

        self.shared_state = {
            station: {
                "progress": 0.0,
                "queue": [],
                "beams_processed": 0,
                "total_beams": self.total_beams_planned,
            }
            for station in STATION_NAMES
        }
        self.shared_state["_meta"] = {
            "status": "running",
            "total_beams": self.total_beams_planned,
            "total_time": float(config["sim_duration"]) if config["sim_duration"] > 0 else 0.0,
            "current_time": 0.0,
            "exit_times": [],
            "takt_times": [],
        }

        self.simulation_error = None
        self.simulation_running = True
        self.simulation_started = True
        self.simulation_finished = False
        self.simulation_stopped_by_user = False
        self._set_config_controls_running_state(True)

        for station_name in STATION_NAMES:
            self.station_progress_bars[station_name].set(0.0)
            self.station_processed_labels[station_name].configure(
                text=f"0/{self.total_beams_planned} beams processed"
            )
            for queue_label in self.station_queue_labels[station_name]:
                queue_label.configure(text="□", text_color="#666666")

        self.global_progress_bar.set(0.0)
        self.global_progress_label.configure(
            text=f"Totaal: 0/{self.total_beams_planned} beams verwerkt"
        )
        self.status_label.configure(text="Status: Wachten", text_color="#c8c8c8")
        self.stop_button.configure(state="normal")
        self.pause_button.configure(state="normal", text="⏸ Pauze")
        self.pause_badge_label.grid_remove()
        self.time_progress_bar.stop()
        self.time_progress_bar.configure(mode="determinate", progress_color=self.color_accent)
        self.time_progress_bar.set(0.0)
        if config["sim_duration"] > 0:
            self.time_progress_label.configure(
                text=f"Simulatietijd: 0.0 / {config['sim_duration']:.1f} minuten (0%)"
            )
        else:
            self.time_progress_label.configure(text="Simulatietijd: 0.0 minuten verstreken")
        self._render_live_takt_chart()

        self._switch_view("simulatie")
        self.simulation_thread = threading.Thread(
            target=self._run_simulation_worker,
            args=(config,),
            daemon=True,
        )
        self.simulation_thread.start()
        self._refresh_compare_view()
        self.after(100, self.update_live_view)

    def _collect_simulation_config(self) -> Dict[str, Any]:
        """Build simulation config from configuratie input widgets."""
        scheduling_mode = self._parse_int(self.scheduling_mode_var.get().split("-")[0], 2, minimum=1)
        if scheduling_mode > 3:
            scheduling_mode = 3

        beam_counts = {
            beam_type: self._parse_int(self.beam_count_vars[beam_type].get(), DEFAULT_BEAM_COUNTS[beam_type], minimum=0)
            for beam_type in BEAM_TYPES
        }
        servers_per_station = {
            station: self._parse_int(str(self.server_vars[station].get()), DEFAULT_SERVERS_PER_STATION[station], minimum=1, maximum=5)
            for station in STATION_NAMES
        }
        processing_times = {
            beam_type: {
                station: self._parse_float(
                    self.processing_time_vars[(beam_type, station)].get(),
                    DEFAULT_PROCESSING_TIMES[beam_type][station],
                    minimum=0.0,
                )
                for station in STATION_NAMES
            }
            for beam_type in BEAM_TYPES
        }

        return {
            "scheduling_mode": scheduling_mode,
            "batch_size": self._parse_int(self.batch_size_var.get(), 5, minimum=1),
            "batch_interval": self._parse_float(self.batch_interval_var.get(), 0.0, minimum=0.0),
            "sim_duration": self._parse_float(self.sim_duration_var.get(), 100.0, minimum=0.0),
            "simulation_speed": self._parse_float(str(self.sim_speed_var.get()), 0.1, minimum=0.0),
            "fast_mode": bool(self.fast_mode_var.get()),
            "beam_counts": beam_counts,
            "servers_per_station": servers_per_station,
            "processing_times": processing_times,
        }

    def _handle_stop_simulation(self) -> None:
        """Signal the simulation thread to stop cleanly."""
        if not self.simulation_running:
            return
        self.stop_event.set()
        self.pause_event.set()
        self.stop_button.configure(state="disabled")

    def _handle_pause_resume(self) -> None:
        """Toggle pause/resume for the running simulation."""
        if not self.simulation_running:
            return

        if self.pause_event.is_set():
            self.pause_event.clear()
            self.pause_button.configure(text="▶ Hervat")
            self.status_label.configure(text="Status: ⏸ Gepauzeerd", text_color="#FFDE59")
            self.time_progress_bar.stop()
        else:
            self.pause_event.set()
            self.pause_button.configure(text="⏸ Pauze")

    def _parse_int(self, raw_value: str, default: int, minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
        """Parse int input safely with optional bounds."""
        try:
            value = int(float(raw_value))
        except (TypeError, ValueError):
            value = default

        if minimum is not None:
            value = max(minimum, value)
        if maximum is not None:
            value = min(maximum, value)
        return value

    def _parse_float(self, raw_value: str, default: float, minimum: Optional[float] = None) -> float:
        """Parse float input safely with an optional lower bound."""
        try:
            value = float(raw_value)
        except (TypeError, ValueError):
            value = default

        if minimum is not None:
            value = max(minimum, value)
        return value

    def _run_simulation_worker(self, config: Dict[str, Any]) -> None:
        """Run simulation in a worker thread while shared_state is polled by the GUI."""
        try:
            self.latest_factory = run_simulation(
                scheduling_mode=config["scheduling_mode"],
                beam_counts=config["beam_counts"],
                servers_per_station=config["servers_per_station"],
                processing_times=config["processing_times"],
                batch_size=config["batch_size"],
                batch_interval=config["batch_interval"],
                sim_duration=config["sim_duration"],
                simulation_speed=config["simulation_speed"],
                shared_state=self.shared_state,
                stop_event=self.stop_event,
                pause_event=self.pause_event,
                fast_mode=config["fast_mode"],
            )
            meta = self.shared_state.get("_meta", {})
            sim_time = float(meta.get("simulation_time", meta.get("current_time", 0.0)))
            self.latest_run_info = {
                "mode": int(config["scheduling_mode"]),
                "beam_count": int(sum(config["beam_counts"].values())),
                "duration": sim_time,
            }
            self.results_dirty = True
        except Exception as exc:
            self.simulation_error = str(exc)
            self.latest_factory = None
            self.latest_run_info = None
        finally:
            self.simulation_running = False
            meta = self.shared_state.get("_meta", {})
            self.simulation_stopped_by_user = meta.get("status") == "stopped" or self.stop_event.is_set()
            self.simulation_finished = self.simulation_error is None and not self.simulation_stopped_by_user

    def update_live_view(self) -> None:
        """Poll shared_state and refresh live simulation widgets."""
        if self.fast_mode_current_run and self.simulation_running:
            self.after(100, self.update_live_view)
            return

        self._apply_live_state()
        if self.simulation_running:
            self.after(100, self.update_live_view)

    def _apply_live_state(self) -> None:
        """Map shared_state values to all live-view controls."""
        any_activity = False
        total_completed = 0
        total_beams = self.total_beams_planned
        meta = self.shared_state.get("_meta", {})

        for station_name in STATION_NAMES:
            state = self.shared_state.get(station_name, {})
            progress = float(state.get("progress", 0.0))
            queue = state.get("queue", [])
            beams_processed = int(state.get("beams_processed", 0))
            station_total = int(state.get("total_beams", total_beams))

            self.station_progress_bars[station_name].set(progress)
            self.station_processed_labels[station_name].configure(
                text=f"{beams_processed}/{station_total} beams processed"
            )

            queue_labels = self.station_queue_labels[station_name]
            for idx, queue_label in enumerate(queue_labels):
                if idx < len(queue):
                    beam_type = str(queue[idx])
                    queue_label.configure(
                        text="■",
                        text_color=QUEUE_COLOR_MAP.get(beam_type, "#dddddd"),
                    )
                    any_activity = True
                else:
                    queue_label.configure(text="□", text_color="#666666")

            any_activity = any_activity or progress > 0.0 or beams_processed > 0
            total_completed = beams_processed if station_name == STATION_NAMES[-1] else total_completed
            total_beams = station_total

        if total_beams <= 0:
            global_progress = 0.0
        else:
            global_progress = min(1.0, total_completed / total_beams)

        self.global_progress_bar.set(global_progress)
        self.global_progress_label.configure(
            text=f"Totaal: {total_completed}/{total_beams} beams verwerkt"
        )
        self._render_live_takt_chart()

        current_time = float(meta.get("current_time", 0.0))
        total_time = float(meta.get("total_time", 0.0))
        status_value = str(meta.get("status", "running"))
        is_paused = self.simulation_running and not self.pause_event.is_set()

        if total_time > 0:
            self.time_progress_bar.stop()
            self.time_progress_bar.configure(mode="determinate")
            time_progress = max(0.0, min(1.0, current_time / total_time))
            self.time_progress_bar.set(time_progress)
            self.time_progress_label.configure(
                text=f"Simulatietijd: {current_time:.1f} / {total_time:.1f} minuten ({time_progress * 100:.0f}%)"
            )
        else:
            if self.simulation_running and not self.fast_mode_current_run and not is_paused:
                self.time_progress_bar.configure(mode="indeterminate", progress_color=self.color_accent)
                self.time_progress_bar.start()
            else:
                self.time_progress_bar.stop()
                self.time_progress_bar.configure(mode="determinate")
            self.time_progress_label.configure(text=f"Simulatietijd: {current_time:.1f} minuten verstreken")

        if self.simulation_finished:
            final_time = float(meta.get("simulation_time", current_time))
            self.time_progress_bar.stop()
            self.time_progress_bar.configure(mode="determinate", progress_color="#52d273")
            self.time_progress_bar.set(1.0)
            self.time_progress_label.configure(text=f"✅ Simulatie voltooid in {final_time:.1f} minuten")

        if self.simulation_error:
            self.status_label.configure(
                text=f"Status: Fout ({self.simulation_error})",
                text_color="#FF6B6B",
            )
            self.stop_button.configure(state="disabled")
            self.pause_button.configure(state="disabled", text="⏸ Pauze")
            self.pause_badge_label.grid_remove()
        elif status_value == "stopped" or self.simulation_stopped_by_user:
            self.status_label.configure(text="Status: Gestopt door gebruiker", text_color="#FFB347")
            self.stop_button.configure(state="disabled")
            self.pause_button.configure(state="disabled", text="⏸ Pauze")
            self.pause_badge_label.grid_remove()
        elif self.simulation_finished:
            self.status_label.configure(text="Status: Klaar", text_color="#52d273")
            self.stop_button.configure(state="disabled")
            self.pause_button.configure(state="disabled", text="⏸ Pauze")
            self.pause_badge_label.grid_remove()
        elif is_paused:
            self.status_label.configure(text="Status: ⏸ Gepauzeerd", text_color="#FFDE59")
            self.pause_button.configure(state="normal", text="▶ Hervat")
            self.stop_button.configure(state="normal")
            self.pause_badge_label.grid()
        elif any_activity:
            self.status_label.configure(text="Status: Bezig", text_color=self.color_accent)
            self.stop_button.configure(state="normal")
            self.pause_button.configure(state="normal", text="⏸ Pauze")
            self.pause_badge_label.grid_remove()
        else:
            self.status_label.configure(text="Status: Wachten", text_color="#c8c8c8")
            self.stop_button.configure(state="normal" if self.simulation_running else "disabled")
            self.pause_button.configure(
                state="normal" if self.simulation_running else "disabled",
                text="⏸ Pauze" if self.pause_event.is_set() else "▶ Hervat",
            )
            self.pause_badge_label.grid_remove()

        if not self.simulation_running:
            self._set_config_controls_running_state(False)
            if self.results_dirty:
                self.results_dirty = False
                self._refresh_results_view()
            self._refresh_compare_view()
    
    def _switch_view(self, view_key: str) -> None:
        """Switch to a different view"""
        self.current_view = view_key
        self._update_nav_buttons()
        self._show_view(view_key)
    
    def _update_nav_buttons(self) -> None:
        """Update nav button styling based on current view"""
        for key, btn in self.nav_buttons.items():
            if key == self.current_view:
                # Highlight the active button
                btn.configure(
                    fg_color=self.color_accent,
                    text_color="#000000",
                    border_color=self.color_accent
                )
            else:
                # Inactive button styling
                btn.configure(
                    fg_color="transparent",
                    text_color="#ffffff",
                    border_color=self.color_bg_sidebar
                )
    
    def _show_view(self, view_key: str) -> None:
        """Bring the specified view to the front"""
        for key, frame in self.views.items():
            if key == view_key:
                frame.tkraise()


def main() -> None:
    """Launch the application."""
    app = App()
    try:
        app.mainloop()
    except KeyboardInterrupt:
        # Exit cleanly when interrupted from the terminal.
        app.destroy()


if __name__ == "__main__":
    main()