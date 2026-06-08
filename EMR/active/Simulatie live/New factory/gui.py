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

from simulation import (
    BeamProfile,
    DEFAULT_CONVEYOR_TO_OUTPUT_STORAGE_INTERVAL,
    DEFAULT_INBOUND_TRUCK_CAPACITY,
    DEFAULT_INBOUND_TRUCK_INTERVAL,
    DEFAULT_OUTBOUND_TRUCK_CAPACITY,
    DEFAULT_OUTBOUND_TRUCK_INTERVAL,
    DEFAULT_OUTBOUND_LOADING_TIME_PER_BEAM,
    DEFAULT_PROCESSING_PARAMS,
    DEFAULT_QUEUE_CAPACITIES,
    SUBTYPE_TABLE,
    TYPE_WEIGHTS,
    DEFAULT_TRANSPORT_TIMES,
    run_simulation,
)


# Configure CustomTkinter theme
ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")
plt.style.use("dark_background")


STATION_NAMES = [
    "Initial_Defab",
    "Scanstation",
    "Labelen",
    "Zaagstation",
    "Snijstation",
    "Freesstation",
    "Straalkabine",
    "Scanstation_2",
    "Pickup_Conveyor",
]

BEAM_TYPES = ["A", "B", "C", "D"]

DEFAULT_BEAM_COUNTS = {
    "A": 15,
    "B": 15,
    "C": 15,
    "D": 15,
}

DEFAULT_SERVERS_PER_STATION = {
    "Initial_Defab": 1,
    "Scanstation": 1,
    "Labelen": 1,
    "Zaagstation": 1,
    "Snijstation": 1,
    "Freesstation": 2,
    "Straalkabine": 2,
    "Scanstation_2": 1,
    "Pickup_Conveyor": 1,
}

DEFAULT_PROCESSING_TIMES = {
    "Initial_Defab": 2.0,
    "Scanstation": 2.0,
    "Labelen": 1.0,
    "Zaagstation": 5.0,
    "Snijstation": 132.0 / 60.0,
    "Freesstation": 6.0,
    "Straalkabine": 26.0,
    "Scanstation_2": 2.0,
    "Pickup_Conveyor": 0.0,
}

DEFAULT_STORAGE_CAPACITIES = {
    "Storage_Defab": 24,
    "Storage_ABC": 240,
    "Afkeur_Storage": 24,
    "Output_Storage": 24,
}

DEFAULT_STORAGE_START_CONTENT = {
    "Storage_Defab": 0,
    "Storage_ABC": 0,
    "Afkeur_Storage": 0,
    "Output_Storage": 0,
}

QUEUE_COLOR_MAP = {
    "A": "#52d273",
    "B": "#4A9EFF",
    "C": "#E8A427",
    "D": "#FF6B6B",
}

STORAGE_COLOR_MAP = {
    "Storage_Defab": "#4A9EFF",
    "Storage_ABC": "#52d273",
    "Afkeur_Storage": "#FF6B6B",
    "Output_Storage": "#E8A427",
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
        self.transport_times_visible = False
        self.type_weights_visible = False
        self.server_value_labels: Dict[str, ctk.CTkLabel] = {}
        self.processing_time_entries: Dict[str, ctk.CTkEntry] = {}
        self.transport_time_entries: Dict[Tuple[str, str], ctk.CTkEntry] = {}
        self.storage_progress_bars: Dict[str, ctk.CTkProgressBar] = {}
        self.storage_labels: Dict[str, ctk.CTkLabel] = {}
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
        self.results_transport_warning_label: Optional[ctk.CTkLabel] = None
        self.results_buffers_warning_label: Optional[ctk.CTkLabel] = None
        self.results_stations_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_profiles_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_takt_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_transport_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_buffers_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_service_chart_frame: Optional[ctk.CTkFrame] = None
        self.results_service_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.results_service_warning_label: Optional[ctk.CTkLabel] = None
        self.results_stations_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.results_profiles_table_frame: Optional[ctk.CTkScrollableFrame] = None
        self.results_takt_stats_frame: Optional[ctk.CTkFrame] = None
        self.results_transport_stats_frame: Optional[ctk.CTkFrame] = None
        self.results_stations_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_profiles_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_takt_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_transport_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_buffers_canvas: Optional[FigureCanvasTkAgg] = None
        self.results_service_canvas: Optional[FigureCanvasTkAgg] = None
        self.live_storage_canvas: Optional[FigureCanvasTkAgg] = None
        self.live_storage_chart_frame: Optional[ctk.CTkFrame] = None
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
        self.batch_interval_var = tk.StringVar(value="0")
        self.sim_duration_var = tk.StringVar(value="4800")
        self.sim_speed_var = tk.DoubleVar(value=0.1)
        self.fast_mode_var = tk.BooleanVar(value=True)
        self.total_beams_var = tk.StringVar(value="3000")
        self.scan_feed_interval_var = tk.StringVar(value="5.0")
        self.rejection_pct_var = tk.StringVar(value="3.0")
        self.rejection_pct_scan2_var = tk.StringVar(value="0.5")
        self.inbound_truck_interval_var = tk.StringVar(value=f"{DEFAULT_INBOUND_TRUCK_INTERVAL:.1f}")
        self.inbound_truck_capacity_var = tk.StringVar(value=str(DEFAULT_INBOUND_TRUCK_CAPACITY))
        self.outbound_truck_interval_var = tk.StringVar(value=f"{DEFAULT_OUTBOUND_TRUCK_INTERVAL:.1f}")
        self.outbound_truck_capacity_var = tk.StringVar(value=str(DEFAULT_OUTBOUND_TRUCK_CAPACITY))
        self.outbound_loading_time_var = tk.StringVar(value=f"{DEFAULT_OUTBOUND_LOADING_TIME_PER_BEAM:.1f}")
        self.output_conveyor_empty_interval_var = tk.StringVar(value=f"{DEFAULT_CONVEYOR_TO_OUTPUT_STORAGE_INTERVAL:.1f}")

        self.type_weight_vars: Dict[str, tk.StringVar] = {
            beam_type: tk.StringVar(value=f"{float(TYPE_WEIGHTS[beam_type]):.1f}")
            for beam_type in BEAM_TYPES
        }
        self.subtype_weight_vars: Dict[str, List[tk.StringVar]] = {
            beam_type: [
                tk.StringVar(value=f"{float(option['prob']) * 100.0:.1f}")
                for option in SUBTYPE_TABLE[beam_type]
            ]
            for beam_type in BEAM_TYPES
        }
        self.server_vars: Dict[str, tk.IntVar] = {
            station: tk.IntVar(value=count)
            for station, count in DEFAULT_SERVERS_PER_STATION.items()
        }
        self.processing_time_vars: Dict[str, tk.StringVar] = {
            station: tk.StringVar(value=f"{DEFAULT_PROCESSING_TIMES[station]:.2f}")
            for station in STATION_NAMES
        }
        self.queue_capacity_vars: Dict[str, tk.StringVar] = {
            station: tk.StringVar(value=str(DEFAULT_QUEUE_CAPACITIES[station]))
            for station in STATION_NAMES
        }
        self.transport_time_vars: Dict[Tuple[str, str], tk.StringVar] = {
            leg: tk.StringVar(value=f"{value:.2f}")
            for leg, value in DEFAULT_TRANSPORT_TIMES.items()
        }
        self.zaag_intra_transport_var = tk.StringVar(
            value=f"{float(DEFAULT_PROCESSING_PARAMS['Zaagstation']['intra_transport']):.2f}"
        )
        self.afkeur_empty_interval_var = tk.StringVar(value="180.0")
        self.prefill_storage_vars: Dict[str, tk.StringVar] = {
            storage_name: tk.StringVar(value=str(DEFAULT_STORAGE_START_CONTENT[storage_name]))
            for storage_name in DEFAULT_STORAGE_CAPACITIES.keys()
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
        self._create_group_five(scroll_frame).grid(
            row=4, column=0, padx=0, pady=(0, 14), sticky="ew"
        )
        self._create_group_six(scroll_frame).grid(
            row=5, column=0, padx=0, pady=(0, 18), sticky="ew"
        )
        self._create_group_seven(scroll_frame).grid(
            row=6, column=0, padx=0, pady=(0, 18), sticky="ew"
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
        self.start_button.grid(row=7, column=0, padx=0, pady=(0, 10), sticky="ew")

        return frame

    def _create_live_view(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create the live simulation view that polls simulation shared_state."""
        frame = ctk.CTkFrame(parent, fg_color=self.color_bg_dark)
        frame.grid(row=0, column=0, sticky="nsew")
        frame.grid_rowconfigure(1, weight=1)
        frame.grid_rowconfigure(2, weight=0)
        frame.grid_rowconfigure(3, weight=0)
        frame.grid_rowconfigure(4, weight=0)
        frame.grid_rowconfigure(5, weight=0)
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

        storages_frame = ctk.CTkFrame(
            frame,
            fg_color=self.color_bg_panel,
            corner_radius=10,
            border_width=1,
            border_color="#343434",
        )
        storages_frame.grid(row=2, column=0, padx=20, pady=(0, 12), sticky="ew")
        storages_frame.grid_columnconfigure(0, weight=1)

        for row, storage_name in enumerate(DEFAULT_STORAGE_CAPACITIES.keys()):
            storages_frame.grid_rowconfigure(row, weight=1)
            label = ctk.CTkLabel(
                storages_frame,
                text=f"{storage_name}: 0/{DEFAULT_STORAGE_CAPACITIES[storage_name]}",
                font=ctk.CTkFont(size=12),
                text_color="#d0d0d0",
                anchor="w",
            )
            label.grid(row=row, column=0, padx=10, pady=(6, 2), sticky="w")
            bar = ctk.CTkProgressBar(
                storages_frame,
                progress_color="#4A9EFF",
                fg_color="#3b3b3b",
                height=10,
            )
            bar.grid(row=row, column=1, padx=(8, 10), pady=(6, 2), sticky="ew")
            bar.set(0.0)
            storages_frame.grid_columnconfigure(1, weight=1)
            self.storage_labels[storage_name] = label
            self.storage_progress_bars[storage_name] = bar

        self.live_storage_chart_frame = ctk.CTkFrame(
            frame,
            fg_color="#1e1e1e",
            corner_radius=10,
            border_width=1,
            border_color="#343434",
        )
        self.live_storage_chart_frame.grid(row=3, column=0, padx=20, pady=(0, 12), sticky="ew")

        self.live_takt_chart_frame = ctk.CTkFrame(
            frame,
            fg_color="#1e1e1e",
            corner_radius=10,
            border_width=1,
            border_color="#343434",
        )
        self.live_takt_chart_frame.grid(row=4, column=0, padx=20, pady=(0, 12), sticky="ew")

        footer = ctk.CTkFrame(
            frame,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        footer.grid(row=5, column=0, padx=20, pady=(0, 16), sticky="ew")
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
            text="Totaal: 0/0 profielen verwerkt",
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

        self._render_live_storage_timeline_chart()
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
            text="0/0 profielen verwerkt",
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

    def _get_storage_timeline_data(self) -> Dict[str, List[Tuple[float, int]]]:
        """Return per-storage timeline as sorted (time, value) points."""
        timeline_raw = self.shared_state.get("_storage_timeline", {}) if isinstance(self.shared_state, dict) else {}
        timeline_data: Dict[str, List[Tuple[float, int]]] = {}

        for storage_name in DEFAULT_STORAGE_CAPACITIES.keys():
            series_raw = timeline_raw.get(storage_name, []) if isinstance(timeline_raw, dict) else []
            points: List[Tuple[float, int]] = []
            for item in series_raw:
                if not isinstance(item, dict):
                    continue
                try:
                    t_value = float(item.get("time", 0.0))
                    y_value = int(item.get("value", 0))
                except (TypeError, ValueError):
                    continue
                points.append((max(0.0, t_value), max(0, y_value)))

            if not points:
                points = [(0.0, 0)]

            points.sort(key=lambda pair: pair[0])
            timeline_data[storage_name] = points

        return timeline_data

    def _render_live_storage_timeline_chart(self) -> None:
        """Render live storage fill timeline chart (y=beams, x=time)."""
        if self.live_storage_chart_frame is None:
            return

        timeline_data = self._get_storage_timeline_data()

        fig = plt.Figure(figsize=(8.2, 2.4), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        ax.set_title("Opslag over tijd (beams)", fontsize=10)
        ax.set_xlabel("Tijd (min)", fontsize=9)
        ax.set_ylabel("Aantal beams", fontsize=9)
        ax.grid(axis="y", alpha=0.25)

        has_real_data = any(len(series) > 1 for series in timeline_data.values())
        if not has_real_data:
            ax.text(
                0.5,
                0.5,
                "Wacht op opslag-events...",
                transform=ax.transAxes,
                ha="center",
                va="center",
                color="#b0b0b0",
                fontsize=11,
            )
            ax.set_xticks([])
            ax.set_yticks([])
        else:
            for storage_name, points in timeline_data.items():
                x_vals = [p[0] for p in points]
                y_vals = [p[1] for p in points]
                ax.step(
                    x_vals,
                    y_vals,
                    where="post",
                    linewidth=1.8,
                    label=storage_name,
                    color=STORAGE_COLOR_MAP.get(storage_name, "#c0c0c0"),
                )
            ax.legend(loc="upper left", fontsize=7, ncol=2)

        fig.tight_layout()
        if self.live_storage_canvas is not None:
            self.live_storage_canvas.get_tk_widget().destroy()
        self.live_storage_canvas = FigureCanvasTkAgg(fig, master=self.live_storage_chart_frame)
        self.live_storage_canvas.draw()
        self.live_storage_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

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
        tabview.add("Transport")
        tabview.add("Opslagbuffers")
        tabview.add("Bewerkingstijd")

        stations_tab = tabview.tab("Stations")
        profiles_tab = tabview.tab("Profielen")
        takt_tab = tabview.tab("Takttijd")
        transport_tab = tabview.tab("Transport")
        buffers_tab = tabview.tab("Opslagbuffers")
        service_tab = tabview.tab("Bewerkingstijd")
        stations_tab.grid_rowconfigure(1, weight=1)
        stations_tab.grid_columnconfigure(0, weight=1)
        profiles_tab.grid_rowconfigure(1, weight=1)
        profiles_tab.grid_columnconfigure(0, weight=1)
        takt_tab.grid_rowconfigure(1, weight=1)
        takt_tab.grid_columnconfigure(0, weight=1)
        transport_tab.grid_rowconfigure(1, weight=1)
        transport_tab.grid_columnconfigure(0, weight=1)
        buffers_tab.grid_rowconfigure(0, weight=1)
        buffers_tab.grid_columnconfigure(0, weight=1)
        service_tab.grid_rowconfigure(1, weight=1)
        service_tab.grid_columnconfigure(0, weight=1)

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

        self.results_transport_chart_frame = ctk.CTkFrame(
            transport_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_transport_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="nsew")
        self.results_transport_stats_frame = ctk.CTkScrollableFrame(
            transport_tab,
            fg_color="#262626",
            corner_radius=10,
        )
        self.results_transport_stats_frame.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.results_transport_stats_frame.grid_columnconfigure(0, weight=1)

        self.results_buffers_chart_frame = ctk.CTkFrame(
            buffers_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_buffers_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 12), sticky="nsew")

        self.results_service_chart_frame = ctk.CTkFrame(
            service_tab,
            fg_color="#1e1e1e",
            corner_radius=10,
        )
        self.results_service_chart_frame.grid(row=0, column=0, padx=12, pady=(12, 10), sticky="ew")
        self.results_service_table_frame = ctk.CTkScrollableFrame(
            service_tab,
            fg_color="#262626",
            corner_radius=10,
        )
        self.results_service_table_frame.grid(row=1, column=0, padx=12, pady=(0, 12), sticky="nsew")
        self.results_service_table_frame.grid_columnconfigure(0, weight=1)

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

        self.results_transport_warning_label = ctk.CTkLabel(
            transport_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_transport_warning_label.place(relx=0.5, rely=0.5, anchor="center")

        self.results_buffers_warning_label = ctk.CTkLabel(
            buffers_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_buffers_warning_label.place(relx=0.5, rely=0.5, anchor="center")

        self.results_service_warning_label = ctk.CTkLabel(
            service_tab,
            text="⚠️ Geen resultaten — start eerst een simulatie",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color="#d0d0d0",
        )
        self.results_service_warning_label.place(relx=0.5, rely=0.5, anchor="center")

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
        if self.results_transport_chart_frame is not None:
            self.results_transport_chart_frame.grid_remove()
        if self.results_transport_stats_frame is not None:
            self.results_transport_stats_frame.grid_remove()
        if self.results_buffers_chart_frame is not None:
            self.results_buffers_chart_frame.grid_remove()
        if self.results_service_chart_frame is not None:
            self.results_service_chart_frame.grid_remove()
        if self.results_service_table_frame is not None:
            self.results_service_table_frame.grid_remove()
        if self.results_stations_warning_label is not None:
            self.results_stations_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_profiles_warning_label is not None:
            self.results_profiles_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_takt_warning_label is not None:
            self.results_takt_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_transport_warning_label is not None:
            self.results_transport_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_buffers_warning_label is not None:
            self.results_buffers_warning_label.place(relx=0.5, rely=0.5, anchor="center")
        if self.results_service_warning_label is not None:
            self.results_service_warning_label.place(relx=0.5, rely=0.5, anchor="center")

    def _show_results_content(self) -> None:
        """Display charts and tables in all result tabs."""
        if self.results_stations_warning_label is not None:
            self.results_stations_warning_label.place_forget()
        if self.results_profiles_warning_label is not None:
            self.results_profiles_warning_label.place_forget()
        if self.results_takt_warning_label is not None:
            self.results_takt_warning_label.place_forget()
        if self.results_transport_warning_label is not None:
            self.results_transport_warning_label.place_forget()
        if self.results_buffers_warning_label is not None:
            self.results_buffers_warning_label.place_forget()
        if self.results_service_warning_label is not None:
            self.results_service_warning_label.place_forget()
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
        if self.results_transport_chart_frame is not None:
            self.results_transport_chart_frame.grid()
        if self.results_transport_stats_frame is not None:
            self.results_transport_stats_frame.grid()
        if self.results_buffers_chart_frame is not None:
            self.results_buffers_chart_frame.grid()
        if self.results_service_chart_frame is not None:
            self.results_service_chart_frame.grid()
        if self.results_service_table_frame is not None:
            self.results_service_table_frame.grid()

    def _refresh_results_view(self) -> None:
        """Refresh View 3 charts/tables from the latest simulation object."""
        if self.latest_factory is None:
            self._show_results_no_data()
            return

        self._show_results_content()
        self._render_stations_results()
        self._render_profiles_results()
        self._render_takt_results()
        self._render_transport_results()
        self._render_buffers_results()
        self._render_service_times_results()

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
            "Afgewezen",
            "Bezetting%",
            "Gem.wacht (min)",
            "Max wachtrij",
            "Blokkeer-tijd (min)",
            "Transport tijd (min)",
        ]
        rows: List[List[str]] = []
        for idx, station_name in enumerate(station_names):
            station = factory.stations[station_name]
            row_values = [
                station_name,
                str(station.num_servers),
                str(station.stats.beams_processed),
                str(station.stats.beams_rejected),
                f"{factory.get_station_occupation(station_name):.1f}",
                f"{station.get_average_waiting_time():.2f}",
                str(station.stats.max_queue_length),
                f"{station.stats.blocked_time:.2f}",
                f"{station.stats.transport_time_accumulated:.2f}",
            ]
            rows.append(row_values)

        self._build_aligned_results_table(
            self.results_stations_table_frame,
            headers,
            rows,
            [150, 70, 80, 80, 100, 120, 90, 130, 130],
        )

    def _render_profiles_results(self) -> None:
        """Render Profielen tab chart and table."""
        if self.results_profiles_chart_frame is None or self.results_profiles_table_frame is None:
            return

        factory = self.latest_factory
        subtype_buckets: Dict[str, List[float]] = {}
        for beam in factory.all_beams:
            if beam.completion_time is None:
                continue
            key = f"{beam.original_beam_type}-v{beam.original_version}"
            subtype_buckets.setdefault(key, []).append(beam.completion_time - beam.creation_time)

        fig = plt.Figure(figsize=(8.0, 3.2), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")

        subtype_keys = sorted(subtype_buckets.keys())
        subtype_values = [statistics.mean(subtype_buckets[k]) if subtype_buckets[k] else 0.0 for k in subtype_keys]
        bar_colors = [QUEUE_COLOR_MAP.get(k.split("-")[0], "#aaaaaa") for k in subtype_keys]
        x_vals = list(range(len(subtype_keys)))
        ax.bar(x_vals, subtype_values, color=bar_colors)
        ax.set_xticks(x_vals)
        ax.set_xticklabels(subtype_keys, rotation=40, ha="right")
        ax.set_ylabel("Gem. doorlooptijd (min)")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()

        if self.results_profiles_canvas is not None:
            self.results_profiles_canvas.get_tk_widget().destroy()
        self.results_profiles_canvas = FigureCanvasTkAgg(fig, master=self.results_profiles_chart_frame)
        self.results_profiles_canvas.draw()
        self.results_profiles_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        headers = ["Subtype", "Aantal", "Gem. doorlooptijd (min)"]
        rows: List[List[str]] = []
        for subtype in subtype_keys:
            row_values = [
                subtype,
                str(len(subtype_buckets[subtype])),
                f"{statistics.mean(subtype_buckets[subtype]) if subtype_buckets[subtype] else 0.0:.2f}",
            ]
            rows.append(row_values)

        if getattr(factory, "reclassified_transitions", None):
            rows.append(["--- Reclassificaties ---", "", ""])
            for (source_t, target_t), count in sorted(factory.reclassified_transitions.items()):
                rows.append([f"{source_t} -> {target_t}", str(count), "-"])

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

    def _render_transport_results(self) -> None:
        """Render Transport tab chart and summary metrics."""
        if self.results_transport_chart_frame is None or self.results_transport_stats_frame is None:
            return
        factory = self.latest_factory
        if factory is None:
            return

        station_names = list(factory.station_sequence)
        transport_values = [factory.stations[name].stats.transport_time_accumulated for name in station_names]

        fig = plt.Figure(figsize=(8.6, 3.3), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        x_vals = list(range(len(station_names)))
        ax.bar(x_vals, transport_values, color="#4A9EFF")
        ax.set_ylabel("Transport tijd (min)")
        ax.set_xticks(x_vals)
        ax.set_xticklabels(station_names, rotation=35, ha="right")
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()

        if self.results_transport_canvas is not None:
            self.results_transport_canvas.get_tk_widget().destroy()
        self.results_transport_canvas = FigureCanvasTkAgg(fig, master=self.results_transport_chart_frame)
        self.results_transport_canvas.draw()
        self.results_transport_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        for child in self.results_transport_stats_frame.winfo_children():
            child.destroy()

        meta = self.shared_state.get("_meta", {}) if isinstance(self.shared_state, dict) else {}
        outbound_trucks = list(meta.get("outbound_trucks", []))
        inbound_trucks = list(meta.get("inbound_trucks", []))
        total_transport = sum(transport_values)
        beams_done = max(1, int(getattr(factory, "total_output", 0)))
        avg_per_beam = total_transport / beams_done
        avg_outbound_fill = (
            statistics.mean(float(truck.get("fill_pct", 0.0)) for truck in outbound_trucks)
            if outbound_trucks
            else 0.0
        )
        avg_outbound_duration = (
            statistics.mean(float(truck.get("duration", 0.0)) for truck in outbound_trucks)
            if outbound_trucks
            else 0.0
        )
        stats_texts = [
            f"Totale transporttijd: {total_transport:.2f} min",
            f"Gemiddelde per outputprofiel: {avg_per_beam:.2f} min",
            f"Aanvoertrucks: {len(inbound_trucks)} | Afvoertrucks: {len(outbound_trucks)}",
            f"Gem. vulling afvoertruck: {avg_outbound_fill:.1f}%",
            f"Gem. laadtijd afvoertruck: {avg_outbound_duration:.1f} min",
        ]
        for idx, text in enumerate(stats_texts):
            box = ctk.CTkFrame(self.results_transport_stats_frame, fg_color="#303030", corner_radius=10)
            box.grid(row=0, column=idx, padx=8, pady=10, sticky="ew")
            self.results_transport_stats_frame.grid_columnconfigure(idx, weight=1)
            label = ctk.CTkLabel(box, text=text, font=ctk.CTkFont(size=13, weight="bold"), text_color="#e8e8e8")
            label.pack(padx=10, pady=10)

        section_label = ctk.CTkLabel(
            self.results_transport_stats_frame,
            text="Analyse afvoertrucks",
            font=ctk.CTkFont(size=14, weight="bold"),
            text_color=self.color_accent,
            anchor="w",
        )
        section_label.grid(row=1, column=0, columnspan=len(stats_texts), padx=10, pady=(4, 8), sticky="w")

        truck_table_frame = ctk.CTkFrame(self.results_transport_stats_frame, fg_color="transparent")
        truck_table_frame.grid(row=2, column=0, columnspan=len(stats_texts), padx=4, pady=(0, 8), sticky="ew")

        if outbound_trucks:
            truck_rows = []
            for truck in outbound_trucks:
                cycle_time = truck.get("cycle_time")
                truck_rows.append(
                    [
                        str(truck.get("truck_id", "-")),
                        f"{float(truck.get('arrival_time', 0.0)):.1f}",
                        "-" if cycle_time is None else f"{float(cycle_time):.1f}",
                        f"{float(truck.get('duration', 0.0)):.1f}",
                        str(int(truck.get("beam_count", 0))),
                        str(int(truck.get("capacity", 0))),
                        f"{float(truck.get('fill_pct', 0.0)):.1f}",
                    ]
                )
            self._build_aligned_results_table(
                truck_table_frame,
                ["Truck", "Aankomst (min)", "Sinds vorige (min)", "Laadtijd (min)", "Geladen", "Capaciteit", "Vulling %"],
                truck_rows,
                [70, 120, 130, 110, 90, 90, 90],
            )
        else:
            empty_label = ctk.CTkLabel(
                truck_table_frame,
                text="Nog geen afvoertruck-data beschikbaar.",
                font=ctk.CTkFont(size=12),
                text_color="#b5b5b5",
                anchor="w",
            )
            empty_label.grid(row=0, column=0, padx=10, pady=(0, 8), sticky="w")

    def _render_buffers_results(self) -> None:
        """Render Buffers tab timeline with all storages over time."""
        if self.results_buffers_chart_frame is None:
            return

        timeline_data = self._get_storage_timeline_data()

        fig = plt.Figure(figsize=(8.4, 3.6), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        ax.set_title("Opslag over tijd (alle buffers)", fontsize=11)
        ax.set_xlabel("Tijd (min)")
        ax.set_ylabel("Aantal beams")

        for storage_name, points in timeline_data.items():
            x_vals = [p[0] for p in points]
            y_vals = [p[1] for p in points]
            ax.step(
                x_vals,
                y_vals,
                where="post",
                linewidth=2.0,
                label=storage_name,
                color=STORAGE_COLOR_MAP.get(storage_name, "#c0c0c0"),
            )

        ax.legend(loc="upper left", fontsize=8, ncol=2)
        ax.grid(axis="y", alpha=0.25)
        fig.tight_layout()

        if self.results_buffers_canvas is not None:
            self.results_buffers_canvas.get_tk_widget().destroy()
        self.results_buffers_canvas = FigureCanvasTkAgg(fig, master=self.results_buffers_chart_frame)
        self.results_buffers_canvas.draw()
        self.results_buffers_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

    def _render_service_times_results(self) -> None:
        """Render Bewerkingstijd tab: min/max/avg service time per beam per station."""
        if self.results_service_chart_frame is None or self.results_service_table_frame is None:
            return
        factory = self.latest_factory
        if factory is None:
            return

        station_names = list(factory.station_sequence)
        avg_vals: List[float] = []
        min_vals: List[float] = []
        max_vals: List[float] = []
        for name in station_names:
            times = factory.stations[name].stats.service_times
            if times:
                avg_vals.append(statistics.mean(times))
                min_vals.append(min(times))
                max_vals.append(max(times))
            else:
                avg_vals.append(0.0)
                min_vals.append(0.0)
                max_vals.append(0.0)

        fig = plt.Figure(figsize=(8.5, 3.4), dpi=100)
        fig.patch.set_facecolor("#1e1e1e")
        ax = fig.add_subplot(111)
        ax.set_facecolor("#1e1e1e")
        x_vals = list(range(len(station_names)))
        width = 0.24
        ax.bar([x - width for x in x_vals], min_vals, width=width, color="#4A9EFF", label="Min (min)")
        ax.bar(x_vals, avg_vals, width=width, color="#E8A427", label="Gem. (min)")
        ax.bar([x + width for x in x_vals], max_vals, width=width, color="#FF6B6B", label="Max (min)")
        ax.set_xticks(x_vals)
        ax.set_xticklabels(station_names, rotation=45, ha="right", fontsize=9)
        ax.set_ylabel("Bewerkingstijd per balk (min)")
        ax.grid(axis="y", alpha=0.25)
        ax.legend(loc="upper right", fontsize=8)
        fig.tight_layout()

        if self.results_service_canvas is not None:
            self.results_service_canvas.get_tk_widget().destroy()
        self.results_service_canvas = FigureCanvasTkAgg(fig, master=self.results_service_chart_frame)
        self.results_service_canvas.draw()
        self.results_service_canvas.get_tk_widget().pack(fill="both", expand=True, padx=8, pady=8)

        headers = ["Station", "Verwerkt", "Min (min)", "Gem. (min)", "Max (min)"]
        rows: List[List[str]] = []
        for idx, name in enumerate(station_names):
            times = factory.stations[name].stats.service_times
            count = len(times)
            rows.append([
                name,
                str(count),
                f"{min_vals[idx]:.2f}",
                f"{avg_vals[idx]:.2f}",
                f"{max_vals[idx]:.2f}",
            ])

        self._build_aligned_results_table(
            self.results_service_table_frame,
            headers,
            rows,
            [160, 80, 100, 110, 100],
        )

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
                "Totaal verwerkte profielen",
                "Gem. bewerkingstijd per station (min)",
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
                    f"Modus {run['mode']}\n"
                    f"Profielen: {run['beam_count']}\n"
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
        if metric == "Totaal verwerkte profielen":
            categories = ["Verwerkte profielen"]
            return categories, [float(getattr(factory, "total_output", 0))]
        if metric == "Gem. bewerkingstijd per station (min)":
            categories = list(factory.station_sequence)
            svc_values: List[float] = []
            for name in categories:
                times = factory.stations[name].stats.service_times
                svc_values.append(statistics.mean(times) if times else 0.0)
            return categories, svc_values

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
            "Profielen Verwerkt",
            "Afgewezen",
            "Bezettingsgraad (%)",
            "Gem. Wachttijd (min)",
            "Max Wachtrij",
            "Blokkeer-tijd (min)",
            "Transport tijd (min)",
        ]
        self._style_excel_header(sheet1, headers1)
        row_idx = 2
        for station_name in factory.station_sequence:
            station = factory.stations[station_name]
            sheet1.cell(row=row_idx, column=1, value=station_name)
            sheet1.cell(row=row_idx, column=2, value=station.num_servers)
            sheet1.cell(row=row_idx, column=3, value=station.stats.beams_processed)
            sheet1.cell(row=row_idx, column=4, value=station.stats.beams_rejected)
            sheet1.cell(row=row_idx, column=5, value=round(factory.get_station_occupation(station_name), 2))
            sheet1.cell(row=row_idx, column=6, value=round(station.get_average_waiting_time(), 2))
            sheet1.cell(row=row_idx, column=7, value=station.stats.max_queue_length)
            sheet1.cell(row=row_idx, column=8, value=round(station.stats.blocked_time, 2))
            sheet1.cell(row=row_idx, column=9, value=round(station.stats.transport_time_accumulated, 2))
            row_idx += 1
        self._apply_excel_data_formatting(sheet1, 2, row_idx - 1, [2, 3, 4, 5, 6, 7, 8, 9])
        self._autofit_excel_columns(sheet1)

        sheet2 = workbook.create_sheet(title="Subtype Doorlooptijden")
        headers2 = ["Subtype", "Aantal", "Gem. Doorlooptijd (min)"]
        self._style_excel_header(sheet2, headers2)
        subtype_buckets: Dict[str, List[float]] = {}
        for beam in factory.all_beams:
            if beam.completion_time is None:
                continue
            subtype = f"{beam.original_beam_type}-v{beam.original_version}"
            subtype_buckets.setdefault(subtype, []).append(beam.completion_time - beam.creation_time)
        row_idx = 2
        for subtype in sorted(subtype_buckets.keys()):
            durations = subtype_buckets[subtype]
            avg_duration = statistics.mean(durations) if durations else 0.0
            sheet2.cell(row=row_idx, column=1, value=subtype)
            sheet2.cell(row=row_idx, column=2, value=len(durations))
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

        sheet5 = workbook.create_sheet(title="Transport Tijden")
        headers5 = ["Station", "Transport tijd (min)"]
        self._style_excel_header(sheet5, headers5)
        row_idx = 2
        for station_name in factory.station_sequence:
            station = factory.stations[station_name]
            sheet5.cell(row=row_idx, column=1, value=station_name)
            sheet5.cell(row=row_idx, column=2, value=round(station.stats.transport_time_accumulated, 2))
            row_idx += 1
        self._apply_excel_data_formatting(sheet5, 2, row_idx - 1, [2])
        self._autofit_excel_columns(sheet5)

        sheet6 = workbook.create_sheet(title="Afvoer Trucks")
        headers6 = ["Truck", "Aankomst (min)", "Sinds vorige (min)", "Laadtijd (min)", "Geladen", "Capaciteit", "Vulling (%)"]
        self._style_excel_header(sheet6, headers6)
        outbound_trucks = list(meta.get("outbound_trucks", []))
        row_idx = 2
        for truck in outbound_trucks:
            cycle_time = truck.get("cycle_time")
            sheet6.cell(row=row_idx, column=1, value=int(truck.get("truck_id", row_idx - 1)))
            sheet6.cell(row=row_idx, column=2, value=round(float(truck.get("arrival_time", 0.0)), 2))
            sheet6.cell(row=row_idx, column=3, value=None if cycle_time is None else round(float(cycle_time), 2))
            sheet6.cell(row=row_idx, column=4, value=round(float(truck.get("duration", 0.0)), 2))
            sheet6.cell(row=row_idx, column=5, value=int(truck.get("beam_count", 0)))
            sheet6.cell(row=row_idx, column=6, value=int(truck.get("capacity", 0)))
            sheet6.cell(row=row_idx, column=7, value=round(float(truck.get("fill_pct", 0.0)), 2))
            row_idx += 1
        if row_idx > 2:
            self._apply_excel_data_formatting(sheet6, 2, row_idx - 1, [1, 2, 3, 4, 5, 6, 7])
        self._autofit_excel_columns(sheet6)

        sheet7 = workbook.create_sheet(title="Buffer Peaks")
        headers7 = ["Opslag", "Huidig", "Piek", "Capaciteit"]
        self._style_excel_header(sheet7, headers7)
        storages = self.shared_state.get("_storages", {}) if isinstance(self.shared_state, dict) else {}
        row_idx = 2
        for storage_name in DEFAULT_STORAGE_CAPACITIES.keys():
            info = storages.get(storage_name, {})
            sheet7.cell(row=row_idx, column=1, value=storage_name)
            sheet7.cell(row=row_idx, column=2, value=int(info.get("current", 0)))
            sheet7.cell(row=row_idx, column=3, value=int(info.get("peak", 0)))
            sheet7.cell(row=row_idx, column=4, value=int(info.get("capacity", DEFAULT_STORAGE_CAPACITIES[storage_name])))
            row_idx += 1
        self._apply_excel_data_formatting(sheet7, 2, row_idx - 1, [2, 3, 4])
        self._autofit_excel_columns(sheet7)

        sheet8 = workbook.create_sheet(title="Buffer Timeline")
        storage_names = list(DEFAULT_STORAGE_CAPACITIES.keys())
        headers8 = ["Tijd (min)"] + storage_names
        self._style_excel_header(sheet8, headers8)

        timeline_data = self._get_storage_timeline_data()
        all_times = sorted({point[0] for series in timeline_data.values() for point in series})
        if not all_times:
            all_times = [0.0]

        indices = {name: 0 for name in storage_names}
        current_values = {name: 0 for name in storage_names}

        row_idx = 2
        for t_val in all_times:
            sheet8.cell(row=row_idx, column=1, value=round(float(t_val), 4))
            for col_offset, storage_name in enumerate(storage_names, start=2):
                series = timeline_data.get(storage_name, [(0.0, 0)])
                series_index = indices[storage_name]
                while series_index < len(series) and float(series[series_index][0]) <= float(t_val):
                    current_values[storage_name] = int(series[series_index][1])
                    series_index += 1
                indices[storage_name] = series_index
                sheet8.cell(row=row_idx, column=col_offset, value=current_values[storage_name])
            row_idx += 1

        if row_idx > 2:
            self._apply_excel_data_formatting(sheet8, 2, row_idx - 1, list(range(1, len(headers8) + 1)))
        self._autofit_excel_columns(sheet8)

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
        """Create run-control inputs."""
        group_frame = self._create_group_frame(
            parent,
            "GROEP 1 — Planning, Simulatie & Trucks",
            "Stel simulatietijd en aanvoer/afvoertruck-parameters in voor de run.",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=5, pady=(0, 10), sticky="ew")
        body.grid_columnconfigure((0, 1), weight=1)

        self._create_labeled_entry(body, 0, 0, "Aanvoertruck arriveert elke (min)", self.inbound_truck_interval_var)
        self._create_labeled_entry(body, 0, 1, "Simulatie duur (min)", self.sim_duration_var)
        self._create_labeled_entry(body, 1, 0, "Aanvoertruck capaciteit (beams)", self.inbound_truck_capacity_var)
        self._create_labeled_entry(body, 1, 1, "Lostijd per beam vanaf aanvoertruck (min)", self.scan_feed_interval_var)
        self._create_labeled_entry(body, 2, 0, "Afvoertruck arriveert elke (min)", self.outbound_truck_interval_var)
        self._create_labeled_entry(body, 2, 1, "Afvoertruck capaciteit (beams)", self.outbound_truck_capacity_var)
        self._create_labeled_entry(body, 3, 0, "Laadtijd per beam op afvoertruck (min)", self.outbound_loading_time_var)

        speed_frame = ctk.CTkFrame(body, fg_color="transparent")
        speed_frame.grid(row=4, column=0, columnspan=2, padx=10, pady=(14, 8), sticky="ew")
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
        fast_mode_switch.grid(row=5, column=0, columnspan=2, padx=10, pady=(8, 6), sticky="w")
        self._register_config_control(fast_mode_switch)

        return group_frame

    def _create_group_two(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create single total beam-count input."""
        group_frame = self._create_group_frame(
            parent,
            "GROEP 2 — Totaal Aantal Balken",
            "Voer het totale aantal balken in voor de simulatie.",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=5, pady=(0, 10), sticky="ew")
        body.grid_columnconfigure(0, weight=1)

        self._create_labeled_entry(
            body,
            0,
            0,
            "Totaal aantal balken",
            self.total_beams_var,
        )

        return group_frame

    def _create_group_three(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create server-count sliders for each station."""
        group_frame = self._create_group_frame(
            parent,
            "GROEP 3 — Servers per Station",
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
        """Create the collapsible processing/base-parameter table."""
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
            text="GROEP 4 — Verwerkingstijden",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#ffffff",
        )
        title_label.grid(row=0, column=0, sticky="w")

        subtitle_label = ctk.CTkLabel(
            title_frame,
            text="Bewerk basisparameters en wachtrijcapaciteiten per station.",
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
        self.processing_times_frame.grid_columnconfigure(0, minsize=150)
        self.processing_times_frame.grid_columnconfigure(1, weight=1)
        self.processing_times_frame.grid_columnconfigure(2, minsize=150)

        station_header = ctk.CTkLabel(
            self.processing_times_frame,
            text="Station",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.color_accent,
        )
        station_header.grid(row=0, column=0, padx=6, pady=(0, 10), sticky="w")

        processing_header = ctk.CTkLabel(
            self.processing_times_frame,
            text="Basis tijd/parameter",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.color_accent,
        )
        processing_header.grid(row=0, column=1, padx=6, pady=(0, 10), sticky="w")

        queue_header = ctk.CTkLabel(
            self.processing_times_frame,
            text="Wachtrijcapaciteit",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=self.color_accent,
        )
        queue_header.grid(row=0, column=2, padx=6, pady=(0, 10), sticky="w")

        for row, station_name in enumerate(STATION_NAMES, start=1):
            station_label = ctk.CTkLabel(
                self.processing_times_frame,
                text=station_name,
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                anchor="w",
            )
            station_label.grid(row=row, column=0, padx=6, pady=6, sticky="w")

            proc_entry = ctk.CTkEntry(
                self.processing_times_frame,
                height=34,
                justify="center",
                textvariable=self.processing_time_vars[station_name],
                fg_color=self.color_bg_input,
                border_color="#444444",
            )
            proc_entry.grid(row=row, column=1, padx=6, pady=6, sticky="ew")
            self.processing_time_entries[station_name] = proc_entry
            self._register_config_control(proc_entry)

            queue_entry = ctk.CTkEntry(
                self.processing_times_frame,
                height=34,
                justify="center",
                textvariable=self.queue_capacity_vars[station_name],
                fg_color=self.color_bg_input,
                border_color="#444444",
                width=120,
            )
            queue_entry.grid(row=row, column=2, padx=6, pady=6, sticky="ew")
            self._register_config_control(queue_entry)

        self.processing_times_frame.grid_remove()
        return group_frame

    def _create_group_five(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create collapsible transport-times table per transport leg."""
        group_frame = ctk.CTkFrame(
            parent,
            fg_color=self.color_bg_panel,
            corner_radius=12,
            border_width=1,
            border_color="#3a3a3a",
        )
        group_frame.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(group_frame, fg_color="transparent")
        header.grid(row=0, column=0, padx=15, pady=(12, 8), sticky="ew")
        header.grid_columnconfigure(0, weight=1)

        title = ctk.CTkLabel(
            header,
            text="GROEP 5 — Transporttijden",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#ffffff",
        )
        title.grid(row=0, column=0, sticky="w")

        self.transport_toggle_button = ctk.CTkButton(
            header,
            text="Toon tabel",
            width=110,
            fg_color="#383838",
            hover_color="#424242",
            border_width=1,
            border_color="#4a4a4a",
            command=self._toggle_transport_times,
        )
        self.transport_toggle_button.grid(row=0, column=1, sticky="e")
        self._register_config_control(self.transport_toggle_button)

        self.transport_times_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
        self.transport_times_frame.grid(row=1, column=0, padx=15, pady=(0, 14), sticky="ew")
        self.transport_times_frame.grid_columnconfigure(0, weight=1)
        self.transport_times_frame.grid_columnconfigure(1, minsize=120)

        for row, leg in enumerate(DEFAULT_TRANSPORT_TIMES.keys(), start=0):
            from_name, to_name = leg
            label = ctk.CTkLabel(
                self.transport_times_frame,
                text=f"{from_name} -> {to_name}",
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                anchor="w",
            )
            label.grid(row=row, column=0, padx=6, pady=6, sticky="w")

            entry = ctk.CTkEntry(
                self.transport_times_frame,
                height=34,
                justify="center",
                textvariable=self.transport_time_vars[leg],
                fg_color=self.color_bg_input,
                border_color="#444444",
                width=120,
            )
            entry.grid(row=row, column=1, padx=6, pady=6, sticky="ew")
            self.transport_time_entries[leg] = entry
            self._register_config_control(entry)

        self.transport_times_frame.grid_remove()
        return group_frame

    def _create_group_six(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create settings for scan rejection and storage handling."""
        group_frame = self._create_group_frame(
            parent,
            "GROEP 6 — Scan & Opslag",
            "Stel scan-afkeur, zaagtransport, opslaglediging en startvoorraden in.",
        )

        body = ctk.CTkFrame(group_frame, fg_color="transparent")
        body.grid(row=2, column=0, padx=5, pady=(0, 10), sticky="ew")
        body.grid_columnconfigure((0, 1), weight=1)

        self._create_labeled_entry(
            body,
            0,
            0,
            "Zaag intra-transport (min)",
            self.zaag_intra_transport_var,
        )
        self._create_labeled_entry(
            body,
            1,
            0,
            "Afkeurkans scanstation 1 (%)",
            self.rejection_pct_var,
        )
        self._create_labeled_entry(
            body,
            1,
            1,
            "Afkeurkans scanstation 2 (%)",
            self.rejection_pct_scan2_var,
        )
        rejection_hint = ctk.CTkLabel(
            body,
            text="Afgekeurde beams gaan naar Afkeur_Storage.",
            font=ctk.CTkFont(size=11),
            text_color="#8d8d8d",
            anchor="w",
        )
        rejection_hint.grid(row=2, column=0, columnspan=2, padx=10, pady=(0, 6), sticky="w")

        self._create_labeled_entry(
            body,
            3,
            0,
            "Afkeur ledigen elke (min)",
            self.afkeur_empty_interval_var,
        )
        self._create_labeled_entry(
            body,
            3,
            1,
            "Output conveyer -> storage interval (min)",
            self.output_conveyor_empty_interval_var,
        )

        prefill_title = ctk.CTkLabel(
            body,
            text="Prefill opslag bij start",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=self.color_accent,
            anchor="w",
        )
        prefill_title.grid(row=4, column=0, columnspan=2, padx=10, pady=(10, 6), sticky="w")

        self._create_labeled_entry(
            body,
            5,
            0,
            "Storage_Defab startinhoud",
            self.prefill_storage_vars["Storage_Defab"],
        )
        self._create_labeled_entry(
            body,
            5,
            1,
            "Storage_ABC startinhoud",
            self.prefill_storage_vars["Storage_ABC"],
        )
        self._create_labeled_entry(
            body,
            6,
            0,
            "Afkeur_Storage startinhoud",
            self.prefill_storage_vars["Afkeur_Storage"],
        )
        self._create_labeled_entry(
            body,
            6,
            1,
            "Output_Storage startinhoud",
            self.prefill_storage_vars["Output_Storage"],
        )

        return group_frame

    def _create_group_seven(self, parent: ctk.CTkFrame) -> ctk.CTkFrame:
        """Create collapsible type and subtype probability settings."""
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

        title_label = ctk.CTkLabel(
            header_frame,
            text="Kans per profieltype (%)",
            font=ctk.CTkFont(size=16, weight="bold"),
            text_color="#ffffff",
        )
        title_label.grid(row=0, column=0, sticky="w")

        self.type_weights_toggle_button = ctk.CTkButton(
            header_frame,
            text="Toon tabel",
            width=110,
            fg_color="#383838",
            hover_color="#424242",
            border_width=1,
            border_color="#4a4a4a",
            command=self._toggle_type_weights,
        )
        self.type_weights_toggle_button.grid(row=0, column=1, sticky="e")
        self._register_config_control(self.type_weights_toggle_button)

        self.type_weights_frame = ctk.CTkFrame(group_frame, fg_color="transparent")
        self.type_weights_frame.grid(row=1, column=0, padx=15, pady=(0, 14), sticky="ew")
        self.type_weights_frame.grid_columnconfigure(0, minsize=190)
        self.type_weights_frame.grid_columnconfigure(1, weight=1)

        row_idx = 0
        for beam_type in BEAM_TYPES:
            label = ctk.CTkLabel(
                self.type_weights_frame,
                text=f"Type {beam_type}",
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                anchor="w",
            )
            label.grid(row=row_idx, column=0, padx=6, pady=6, sticky="w")

            entry = ctk.CTkEntry(
                self.type_weights_frame,
                height=34,
                justify="center",
                textvariable=self.type_weight_vars[beam_type],
                fg_color=self.color_bg_input,
                border_color="#444444",
                width=120,
            )
            entry.grid(row=row_idx, column=1, padx=6, pady=6, sticky="w")
            self._register_config_control(entry)
            row_idx += 1

        type_hint = ctk.CTkLabel(
            self.type_weights_frame,
            text="Waarden worden automatisch genormaliseerd",
            font=ctk.CTkFont(size=11),
            text_color="#8d8d8d",
            anchor="w",
        )
        type_hint.grid(row=row_idx, column=0, columnspan=2, padx=6, pady=(2, 10), sticky="w")
        row_idx += 1

        subtype_title = ctk.CTkLabel(
            self.type_weights_frame,
            text="Kans per subtype (%)",
            font=ctk.CTkFont(size=13, weight="bold"),
            text_color=self.color_accent,
            anchor="w",
        )
        subtype_title.grid(row=row_idx, column=0, columnspan=2, padx=6, pady=(4, 8), sticky="w")
        row_idx += 1

        for beam_type in BEAM_TYPES:
            row_frame = ctk.CTkFrame(self.type_weights_frame, fg_color="transparent")
            row_frame.grid(row=row_idx, column=0, columnspan=2, padx=0, pady=4, sticky="ew")

            type_label = ctk.CTkLabel(
                row_frame,
                text=f"Type {beam_type}",
                font=ctk.CTkFont(size=13),
                text_color="#d8d8d8",
                width=90,
                anchor="w",
            )
            type_label.grid(row=0, column=0, padx=(6, 8), pady=2, sticky="w")

            for version_idx, var in enumerate(self.subtype_weight_vars[beam_type], start=1):
                version_label = ctk.CTkLabel(
                    row_frame,
                    text=f"v{version_idx}",
                    font=ctk.CTkFont(size=12),
                    text_color="#bbbbbb",
                )
                version_label.grid(row=0, column=(version_idx - 1) * 2 + 1, padx=(2, 4), pady=2, sticky="w")

                entry = ctk.CTkEntry(
                    row_frame,
                    height=30,
                    width=70,
                    justify="center",
                    textvariable=var,
                    fg_color=self.color_bg_input,
                    border_color="#444444",
                )
                entry.grid(row=0, column=(version_idx - 1) * 2 + 2, padx=(0, 8), pady=2, sticky="w")
                self._register_config_control(entry)

            row_idx += 1

        subtype_hint = ctk.CTkLabel(
            self.type_weights_frame,
            text="Waarden per type worden automatisch genormaliseerd",
            font=ctk.CTkFont(size=11),
            text_color="#8d8d8d",
            anchor="w",
        )
        subtype_hint.grid(row=row_idx, column=0, columnspan=2, padx=6, pady=(6, 0), sticky="w")

        self.type_weights_frame.grid_remove()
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

    def _toggle_transport_times(self) -> None:
        """Show or hide the transport-times table."""
        self.transport_times_visible = not self.transport_times_visible
        if self.transport_times_visible:
            self.transport_times_frame.grid()
            self.transport_toggle_button.configure(text="Verberg tabel")
        else:
            self.transport_times_frame.grid_remove()
            self.transport_toggle_button.configure(text="Toon tabel")

    def _toggle_type_weights(self) -> None:
        """Show or hide the type/subtype probability tables."""
        self.type_weights_visible = not self.type_weights_visible
        if self.type_weights_visible:
            self.type_weights_frame.grid()
            self.type_weights_toggle_button.configure(text="Verberg tabel")
        else:
            self.type_weights_frame.grid_remove()
            self.type_weights_toggle_button.configure(text="Toon tabel")

    def _handle_start_simulation(self) -> None:
        """Start simulation on a background thread and switch to live view."""
        if self.simulation_running:
            return

        config = self._collect_simulation_config()
        self.latest_factory = None
        self.latest_run_info = None
        self.total_beams_planned = (
            int(sum(config["beam_counts"].values()))
            + int(config["prefill_counts"].get("Storage_Defab", 0))
            + int(config["prefill_counts"].get("Storage_ABC", 0))
        )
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
        self.shared_state["_storages"] = {
            name: {"current": 0, "peak": 0, "capacity": cap}
            for name, cap in DEFAULT_STORAGE_CAPACITIES.items()
        }
        self.shared_state["_storage_timeline"] = {
            name: [{"time": 0.0, "value": 0}]
            for name in DEFAULT_STORAGE_CAPACITIES.keys()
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
                text=f"0/{self.total_beams_planned} profielen verwerkt"
            )
            for queue_label in self.station_queue_labels[station_name]:
                queue_label.configure(text="□", text_color="#666666")

        self.global_progress_bar.set(0.0)
        self.global_progress_label.configure(
            text=f"Totaal: 0/{self.total_beams_planned} profielen verwerkt"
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
        self._render_live_storage_timeline_chart()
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
        total = self._parse_int(self.total_beams_var.get(), 3000, minimum=1)
        beam_counts = {"A": total, "B": 0, "C": 0, "D": 0}
        servers_per_station = {
            station: self._parse_int(str(self.server_vars[station].get()), DEFAULT_SERVERS_PER_STATION[station], minimum=1, maximum=5)
            for station in STATION_NAMES
        }
        queue_capacities = {
            station: self._parse_int(
                self.queue_capacity_vars[station].get(),
                DEFAULT_QUEUE_CAPACITIES[station],
                minimum=1,
            )
            for station in STATION_NAMES
        }
        processing_base = {
            station: self._parse_float(
                self.processing_time_vars[station].get(),
                DEFAULT_PROCESSING_TIMES[station],
                minimum=0.0,
            )
            for station in STATION_NAMES
        }
        transport_times = {
            leg: self._parse_float(
                self.transport_time_vars[leg].get(),
                DEFAULT_TRANSPORT_TIMES[leg],
                minimum=0.0,
            )
            for leg in DEFAULT_TRANSPORT_TIMES.keys()
        }

        processing_params = {
            "Initial_Defab": {
                "kopplaat_time": processing_base["Initial_Defab"],
                "aangelaste_time_sec": float(DEFAULT_PROCESSING_PARAMS["Initial_Defab"]["aangelaste_time_sec"]),
            },
            "Scanstation": {
                "base": processing_base["Scanstation"],
                "rejection_pct": self._parse_float(self.rejection_pct_var.get(), 3.0, minimum=0.0),
            },
            "Scanstation_2": {
                "base": processing_base["Scanstation_2"],
                "rejection_pct": self._parse_float(self.rejection_pct_scan2_var.get(), 0.5, minimum=0.0),
            },
            "Labelen": {"base": processing_base["Labelen"]},
            "Zaagstation": {
                "base": processing_base["Zaagstation"],
                "intra_transport": self._parse_float(self.zaag_intra_transport_var.get(), 1.0, minimum=0.0),
            },
            "Snijstation": {
                "tussenschotjes_time_sec": processing_base["Snijstation"] * 60.0,
            },
            "Freesstation": {
                "per_leftover_min": processing_base["Freesstation"],
                "min_time": float(DEFAULT_PROCESSING_PARAMS["Freesstation"]["min_time"]),
            },
            "Straalkabine": {"base": processing_base["Straalkabine"]},
            "Pickup_Conveyor": {"base": processing_base["Pickup_Conveyor"]},
        }

        emptying_intervals = {
            "Afkeur_Storage": self._parse_float(self.afkeur_empty_interval_var.get(), 180.0, minimum=0.0),
        }
        prefill_counts = {
            storage_name: self._parse_int(
                variable.get(),
                0,
                minimum=0,
                maximum=DEFAULT_STORAGE_CAPACITIES[storage_name],
            )
            for storage_name, variable in self.prefill_storage_vars.items()
        }

        return {
            "scan_feed_interval": self._parse_float(
                self.scan_feed_interval_var.get(), 5.0, minimum=0.0
            ),
            "sim_duration": self._parse_float(self.sim_duration_var.get(), 4800.0, minimum=0.0),
            "simulation_speed": self._parse_float(str(self.sim_speed_var.get()), 0.1, minimum=0.0),
            "fast_mode": bool(self.fast_mode_var.get()),
            "beam_counts": beam_counts,
            "servers_per_station": servers_per_station,
            "queue_capacities": queue_capacities,
            "processing_params": processing_params,
            "transport_times": transport_times,
            "rejection_pct": self._parse_float(self.rejection_pct_var.get(), 3.0, minimum=0.0),
            "rejection_pct_scan2": self._parse_float(self.rejection_pct_scan2_var.get(), 0.5, minimum=0.0),
            "inbound_truck_interval": self._parse_float(self.inbound_truck_interval_var.get(), DEFAULT_INBOUND_TRUCK_INTERVAL, minimum=0.0),
            "inbound_truck_capacity": self._parse_int(self.inbound_truck_capacity_var.get(), DEFAULT_INBOUND_TRUCK_CAPACITY, minimum=1),
            "outbound_truck_interval": self._parse_float(self.outbound_truck_interval_var.get(), DEFAULT_OUTBOUND_TRUCK_INTERVAL, minimum=0.0),
            "outbound_truck_capacity": self._parse_int(self.outbound_truck_capacity_var.get(), DEFAULT_OUTBOUND_TRUCK_CAPACITY, minimum=0),
            "outbound_loading_time_per_beam": self._parse_float(self.outbound_loading_time_var.get(), DEFAULT_OUTBOUND_LOADING_TIME_PER_BEAM, minimum=0.0),
            "output_conveyor_empty_interval": self._parse_float(self.output_conveyor_empty_interval_var.get(), 120.0, minimum=0.0),
            "prefill_counts": prefill_counts,
            "type_weights": {
                t: self._parse_float(
                    self.type_weight_vars[t].get(),
                    {"A": 45.0, "B": 41.0, "C": 38.0, "D": 34.0}[t],
                    minimum=0.1,
                )
                for t in ["A", "B", "C", "D"]
            },
            "subtype_weights": {
                t: [
                    self._parse_float(v.get(), 1.0, minimum=0.0)
                    for v in self.subtype_weight_vars[t]
                ]
                for t in ["A", "B", "C", "D"]
            },
            "intra_zaag_transport": self._parse_float(self.zaag_intra_transport_var.get(), 1.0, minimum=0.0),
            "emptying_intervals": emptying_intervals,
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
                beam_counts=config["beam_counts"],
                servers_per_station=config["servers_per_station"],
                queue_capacities=config["queue_capacities"],
                processing_params=config["processing_params"],
                transport_times=config["transport_times"],
                batch_interval=config["scan_feed_interval"],
                sim_duration=config["sim_duration"],
                simulation_speed=config["simulation_speed"],
                shared_state=self.shared_state,
                stop_event=self.stop_event,
                pause_event=self.pause_event,
                fast_mode=config["fast_mode"],
                intra_zaag_transport=config["intra_zaag_transport"],
                emptying_intervals=config["emptying_intervals"],
                prefill_counts=config["prefill_counts"],
                inbound_truck_interval=config["inbound_truck_interval"],
                inbound_truck_capacity=config["inbound_truck_capacity"],
                outbound_truck_interval=config["outbound_truck_interval"],
                outbound_truck_capacity=config["outbound_truck_capacity"],
                outbound_loading_time_per_beam=config["outbound_loading_time_per_beam"],
                conveyor_to_output_storage_interval=config["output_conveyor_empty_interval"],
                type_weights=config["type_weights"],
                subtype_weights=config["subtype_weights"],
            )
            meta = self.shared_state.get("_meta", {})
            sim_time = float(meta.get("simulation_time", meta.get("current_time", 0.0)))
            self.latest_run_info = {
                "mode": 0,
                "beam_count": int(meta.get("total_beams", self.total_beams_planned)),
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
                text=f"{beams_processed}/{station_total} profielen verwerkt"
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
            text=f"Totaal: {total_completed}/{total_beams} profielen verwerkt"
        )

        storages_state = self.shared_state.get("_storages", {})
        for storage_name, label in self.storage_labels.items():
            info = storages_state.get(storage_name, {})
            current = int(info.get("current", 0))
            capacity = max(1, int(info.get("capacity", DEFAULT_STORAGE_CAPACITIES.get(storage_name, 24))))
            peak = int(info.get("peak", 0))
            label.configure(text=f"{storage_name}: {current}/{capacity} (piek {peak})")
            if storage_name in self.storage_progress_bars:
                self.storage_progress_bars[storage_name].set(max(0.0, min(1.0, current / capacity)))

        self._render_live_storage_timeline_chart()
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