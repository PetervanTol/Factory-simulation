"""Factory simulation with finite queues, split input streams, and blocking behavior."""

from __future__ import annotations

import random
import statistics
import threading
import time
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Tuple

import simpy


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

MAIN_CHAIN_STATIONS = [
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
    # GUI compatibility: values are only summed for total_beams.
    # Type distribution is always sampled probabilistically via TYPE_WEIGHTS.
    "A": 15,
    "B": 15,
    "C": 15,
    "D": 15,
}

DEFAULT_QUEUE_CAPACITIES = {
    "Initial_Defab": 24,
    "Scanstation": 10,
    "Labelen": 1,
    "Zaagstation": 1,
    "Snijstation": 1,
    "Freesstation": 10,
    "Straalkabine": 1,
    "Scanstation_2": 1,
    "Pickup_Conveyor": 16,
}

DEFAULT_TRANSPORT_TIMES: Dict[Tuple[str, str], float] = {
    ("Storage_Defab", "Initial_Defab"): 1.0,
    ("Initial_Defab", "Storage_ABC"): 1.5,
    ("Storage_ABC", "Scanstation"): 1.0,
    ("Scanstation", "Labelen"): 0.5,
    ("Labelen", "Zaagstation"): 2.0,
    ("Zaagstation", "Snijstation"): 1.0,
    ("Snijstation", "Freesstation"): 1.5,
    ("Freesstation", "Straalkabine"): 1.5,
    ("Straalkabine", "Scanstation_2"): 0.8,
    ("Scanstation_2", "Pickup_Conveyor"): 0.5,
    ("Pickup_Conveyor", "Output_Storage"): 1.0,
}

DEFAULT_PROCESSING_PARAMS = {
    "Initial_Defab": {
        "kopplaat_time": 2.0,
        "aangelaste_time_sec": 56.0,
    },
    "Scanstation": {"base": 2.0, "rejection_pct": 3.0},
    "Scanstation_2": {"base": 2.0, "rejection_pct": 0.5},
    "Labelen": {"base": 1.0},
    "Zaagstation": {"base": 5.0, "intra_transport": 1.0},
    "Snijstation": {"tussenschotjes_time_sec": 132.0},
    "Freesstation": {"per_leftover_min": 6.0, "min_time": 1.0},
    "Straalkabine": {"base": 26.0},
    "Pickup_Conveyor": {"base": 0.0},
}

DEFAULT_STORAGE_CAPACITIES = {
    "Storage_Defab": 24,
    "Storage_ABC": 240,
    "Afkeur_Storage": 24,
    "Output_Storage": 24,
}

DEFAULT_EMPTYING_INTERVALS = {
    "Afkeur_Storage": 180.0,
    "Output_Storage": 60.0,
}

DEFAULT_INBOUND_TRUCK_INTERVAL = 150.0
DEFAULT_INBOUND_TRUCK_CAPACITY = 24
DEFAULT_OUTBOUND_TRUCK_INTERVAL = 150.0
DEFAULT_OUTBOUND_TRUCK_CAPACITY = 24
DEFAULT_OUTBOUND_LOADING_TIME_PER_BEAM = 3.0
DEFAULT_CONVEYOR_TO_OUTPUT_STORAGE_INTERVAL = 120.0


SUBTYPE_TABLE: Dict[str, List[Dict[str, float]]] = {
    "A": [
        {"version": 1, "kopplaat": 0, "tussenschotjes": 0, "aangelaste_onderdelen": 0, "prob": 0.40},
        {"version": 2, "kopplaat": 0, "tussenschotjes": 0, "aangelaste_onderdelen": 0, "prob": 0.60},
    ],
    "B": [
        {"version": 1, "kopplaat": 0, "tussenschotjes": 0, "aangelaste_onderdelen": 0, "prob": 0.40},
        {"version": 2, "kopplaat": 1, "tussenschotjes": 0, "aangelaste_onderdelen": 0, "prob": 0.60},
    ],
    "C": [
        {"version": 1, "kopplaat": 0, "tussenschotjes": 1, "aangelaste_onderdelen": 0, "prob": 0.60},
        {"version": 2, "kopplaat": 1, "tussenschotjes": 2, "aangelaste_onderdelen": 0, "prob": 0.40},
    ],
    "D": [
        {"version": 1, "kopplaat": 0, "tussenschotjes": 1, "aangelaste_onderdelen": 3, "prob": 0.10},
        {"version": 2, "kopplaat": 1, "tussenschotjes": 2, "aangelaste_onderdelen": 4, "prob": 0.20},
        {"version": 3, "kopplaat": 0, "tussenschotjes": 1, "aangelaste_onderdelen": 5, "prob": 0.40},
        {"version": 4, "kopplaat": 1, "tussenschotjes": 2, "aangelaste_onderdelen": 6, "prob": 0.20},
        {"version": 5, "kopplaat": 0, "tussenschotjes": 1, "aangelaste_onderdelen": 7, "prob": 0.10},
    ],
}

TYPE_WEIGHTS = {"A": 45.0, "B": 41.0, "C": 38.0, "D": 34.0}


@dataclass
class BeamProfile:
    beam_type: str
    version: int
    kopplaat: int
    tussenschotjes: int
    aangelaste_onderdelen: int


@dataclass
class Beam:
    beam_id: int
    beam_type: str
    profile: BeamProfile
    original_kopplaat: int
    original_tussenschotjes: int
    original_aangelaste: int
    original_version: int
    creation_time: float
    completion_time: Optional[float] = None
    rejected: bool = False
    reclassified: bool = False
    original_beam_type: str = ""


@dataclass
class StationStats:
    busy_time: float = 0.0
    waiting_times: List[float] = field(default_factory=list)
    service_times: List[float] = field(default_factory=list)
    beams_processed: int = 0
    max_queue_length: int = 0
    blocked_time: float = 0.0
    beams_rejected: int = 0
    transport_time_accumulated: float = 0.0


class Station:
    def __init__(
        self,
        env: simpy.Environment,
        name: str,
        processing_time_func: Callable[[Beam], float],
        next_station: Optional["Station"] = None,
        queue_capacity: int = 5,
        num_servers: int = 1,
        shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
        total_beams: int = 0,
        simulation_speed: float = 0.0,
        stop_event: Optional[threading.Event] = None,
        pause_event: Optional[threading.Event] = None,
        fast_mode: bool = False,
        transport_times: Optional[Dict[Tuple[str, str], float]] = None,
        processing_params: Optional[Dict[str, Dict[str, float]]] = None,
        factory: Optional["FactorySimulation"] = None,
    ):
        self.env = env
        self.name = name
        self.processing_time_func = processing_time_func
        self.next_station = next_station
        self.queue_capacity = queue_capacity
        self.num_servers = num_servers
        self.shared_state = shared_state
        self.total_beams = total_beams
        self.simulation_speed = simulation_speed
        self.stop_event = stop_event
        self.pause_event = pause_event
        self.fast_mode = fast_mode
        self.transport_times = transport_times or {}
        self.processing_params = processing_params or DEFAULT_PROCESSING_PARAMS
        self.factory = factory

        self.input_queue = simpy.Store(env, capacity=queue_capacity)
        self.servers = simpy.Resource(env, capacity=num_servers)
        self.stats = StationStats()

        if self.shared_state is not None:
            self.shared_state[self.name] = {
                "progress": 0.0,
                "queue": [],
                "beams_processed": 0,
                "total_beams": int(total_beams),
            }

        for _ in range(num_servers):
            env.process(self._process_beams())

    def _stop_requested(self) -> bool:
        return self.stop_event is not None and self.stop_event.is_set()

    def _pause_requested(self) -> bool:
        return self.pause_event is not None and not self.pause_event.is_set()

    def _sleep_realtime(self, sim_minutes: float) -> None:
        if not self.fast_mode and self.simulation_speed > 0.0 and sim_minutes > 0.0:
            time.sleep(sim_minutes * self.simulation_speed)

    def _tick(self, tick: float) -> simpy.events.Event:
        return self.env.timeout(tick)

    def _timed_wait(self, duration: float):
        if duration <= 0.0:
            return
        if self.fast_mode:
            yield self._tick(duration)
            return

        elapsed = 0.0
        while elapsed < duration:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self._tick(0.1)
            tick = min(1.0, duration - elapsed)
            yield self._tick(tick)
            elapsed += tick
            self._sleep_realtime(tick)

    def _record_takt_event(self, event_time: float) -> None:
        if self.shared_state is None:
            return
        meta = self.shared_state.setdefault("_meta", {})
        exit_times = meta.setdefault("exit_times", [])
        takt_times = meta.setdefault("takt_times", [])
        exit_times.append(float(event_time))
        if len(exit_times) >= 2:
            takt_times.append(float(exit_times[-1] - exit_times[-2]))

    def _update_shared_state(self, progress: Optional[float] = None) -> None:
        if self.fast_mode:
            return
        if self.shared_state is None or self.name not in self.shared_state:
            return
        state = self.shared_state[self.name]
        if progress is not None:
            state["progress"] = max(0.0, min(1.0, float(progress)))
        state["queue"] = [beam.profile.beam_type for beam in self.input_queue.items]
        state["beams_processed"] = int(self.stats.beams_processed)
        state["total_beams"] = int(self.total_beams)
        if "_meta" in self.shared_state:
            self.shared_state["_meta"]["current_time"] = float(self.env.now)

    def _process_beams(self):
        while True:
            if self._stop_requested():
                break

            self._update_shared_state(progress=0.0)
            queue_arrival = self.env.now

            while not self.input_queue.items:
                if self._stop_requested():
                    return
                if self._pause_requested():
                    while not self.pause_event.is_set():
                        if self._stop_requested():
                            return
                        yield self._tick(0.1)
                yield self._tick(0.1)
                self._sleep_realtime(0.1)
                self._update_shared_state(progress=0.0)

            beam = yield self.input_queue.get()
            self._update_shared_state(progress=0.0)

            wait_time = self.env.now - queue_arrival
            self.stats.waiting_times.append(wait_time)
            self.stats.max_queue_length = max(self.stats.max_queue_length, len(self.input_queue.items))

            with self.servers.request() as server_request:
                yield server_request
                if self._stop_requested():
                    return

                if self.name == "Zaagstation":
                    base = max(0.0, float(self.processing_params.get("Zaagstation", {}).get("base", 5.0)))
                    cut_part = base / 2.0
                    yield from self._timed_wait(cut_part)
                    intra = max(
                        0.0,
                        float(self.processing_params.get("Zaagstation", {}).get("intra_transport", 1.0)),
                    )
                    yield from self._timed_wait(intra)
                    yield from self._timed_wait(cut_part)
                    processing_duration = base + intra
                else:
                    processing_duration = max(0.0, float(self.processing_time_func(beam)))
                    if processing_duration <= 0.0:
                        self._update_shared_state(progress=1.0)
                    else:
                        if self.fast_mode:
                            yield self._tick(processing_duration)
                        else:
                            elapsed = 0.0
                            while elapsed < processing_duration:
                                if self._stop_requested():
                                    return
                                if self._pause_requested():
                                    while not self.pause_event.is_set():
                                        if self._stop_requested():
                                            return
                                        yield self._tick(0.1)
                                tick = min(1.0, processing_duration - elapsed)
                                yield self._tick(tick)
                                elapsed += tick
                                self._sleep_realtime(tick)
                                self._update_shared_state(progress=elapsed / processing_duration)

                self.stats.busy_time += processing_duration
                self.stats.service_times.append(processing_duration)
                self.stats.beams_processed += 1
                self._update_shared_state(progress=1.0)

            if self.name == "Initial_Defab":
                beam.profile.kopplaat = 0
                beam.profile.aangelaste_onderdelen = 0
                beam.reclassified = True
                if beam.profile.tussenschotjes == 0:
                    beam.profile.beam_type = "A"
                else:
                    beam.profile.beam_type = "C"
                beam.profile.version = 0
                beam.beam_type = beam.profile.beam_type
                if self.factory is not None:
                    yield self.env.process(self.factory.send_to_storage_abc_from_defab(beam, self))
                    if self._stop_requested():
                        return
            elif self.name in ("Scanstation", "Scanstation_2"):
                rejection_pct = float(self.processing_params.get(self.name, {}).get("rejection_pct", 3.0))
                rejection_prob = max(0.0, min(1.0, rejection_pct / 100.0))

                # Takt time is defined at completion of the last scan station.
                if self.name == "Scanstation_2":
                    self._record_takt_event(self.env.now)

                if random.random() < rejection_prob:
                    beam.rejected = True
                    self.stats.beams_rejected += 1
                    if self.factory is not None:
                        yield self.env.process(self.factory.send_to_afkeur_storage(beam))
                    self._update_shared_state(progress=0.0)
                    continue
                if self.next_station is not None:
                    yield self.env.process(self._send_to_next_station(beam))
                    if self._stop_requested():
                        return
            elif self.name == "Pickup_Conveyor":
                if self.factory is not None:
                    yield self.env.process(self.factory.dispatch_from_pickup_conveyor(beam, self))
            elif self.next_station is not None:
                yield self.env.process(self._send_to_next_station(beam))
                if self._stop_requested():
                    return
            else:
                beam.completion_time = self.env.now

            self._update_shared_state(progress=0.0)

    def _send_to_next_station(self, beam: Beam):
        if self.next_station is None:
            return

        transport_leg = (self.name, self.next_station.name)
        transport_time = max(0.0, float(self.transport_times.get(transport_leg, 0.0)))
        if transport_time > 0.0:
            yield from self._timed_wait(transport_time)
            self.stats.transport_time_accumulated += transport_time

        while len(self.next_station.input_queue.items) >= self.next_station.queue_capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self._tick(0.1)
            yield self._tick(0.1)
            self._sleep_realtime(0.1)
            self.stats.blocked_time += 0.1
            self._update_shared_state()
            self.next_station._update_shared_state()

        yield self.next_station.input_queue.put(beam)
        self._update_shared_state()
        self.next_station._update_shared_state()

    def put_beam(self, beam: Beam):
        event = self.input_queue.put(beam)
        self._update_shared_state()
        return event

    def get_average_waiting_time(self) -> float:
        if not self.stats.waiting_times:
            return 0.0
        return statistics.mean(self.stats.waiting_times)


class FactorySimulation:
    def __init__(
        self,
        env: simpy.Environment,
        shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
        total_beams: int = 0,
        simulation_speed: float = 0.0,
        stop_event: Optional[threading.Event] = None,
        pause_event: Optional[threading.Event] = None,
        fast_mode: bool = False,
        transport_times: Optional[Dict[Tuple[str, str], float]] = None,
        processing_params: Optional[Dict[str, Dict[str, float]]] = None,
        storage_capacities: Optional[Dict[str, int]] = None,
    ):
        self.env = env
        self.stations: Dict[str, Station] = {}
        self.station_sequence: List[str] = []
        self.beam_stats: Dict[str, List[Beam]] = defaultdict(list)
        self.all_beams: List[Beam] = []
        self.total_simulation_time: float = 0.0
        self.shared_state = shared_state if shared_state is not None else {}
        self.total_beams = total_beams
        self.simulation_speed = simulation_speed
        self.stop_event = stop_event
        self.pause_event = pause_event
        self.fast_mode = fast_mode
        self.transport_times = transport_times or dict(DEFAULT_TRANSPORT_TIMES)
        self.processing_params = processing_params or dict(DEFAULT_PROCESSING_PARAMS)
        self.storage_capacities = dict(DEFAULT_STORAGE_CAPACITIES)
        if storage_capacities:
            self.storage_capacities.update({k: int(v) for k, v in storage_capacities.items()})

        self.storage_defab = simpy.Store(env, capacity=int(self.storage_capacities["Storage_Defab"]))
        self.storage_abc = simpy.Store(env, capacity=int(self.storage_capacities["Storage_ABC"]))
        self.afkeur_storage = simpy.Store(env, capacity=int(self.storage_capacities["Afkeur_Storage"]))
        self.output_storage = simpy.Store(env, capacity=int(self.storage_capacities["Output_Storage"]))
        self.output_conveyor = simpy.Store(env, capacity=int(DEFAULT_QUEUE_CAPACITIES["Pickup_Conveyor"]))

        self.storage_peaks = {name: 0 for name in self.storage_capacities}
        self.total_rejected = 0
        self.total_output = 0
        self.total_trucked = 0
        self.outbound_truck_interval = 0.0
        self.outbound_truck_capacity = 0
        self.outbound_loading_time_per_beam = 0.0
        self.conveyor_to_output_storage_interval = DEFAULT_CONVEYOR_TO_OUTPUT_STORAGE_INTERVAL
        self.inbound_truck_history: List[Dict[str, Any]] = []
        self.outbound_truck_history: List[Dict[str, Any]] = []
        self.reclassified_transitions: Dict[Tuple[str, str], int] = defaultdict(int)

        self._init_shared_storages()

    def _stop_requested(self) -> bool:
        return self.stop_event is not None and self.stop_event.is_set()

    def _pause_requested(self) -> bool:
        return self.pause_event is not None and not self.pause_event.is_set()

    def _timed_wait(self, duration: float):
        if duration <= 0.0:
            return
        if self.fast_mode:
            yield self.env.timeout(duration)
            return

        elapsed = 0.0
        while elapsed < duration:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            tick = min(1.0, duration - elapsed)
            yield self.env.timeout(tick)
            elapsed += tick
            if self.simulation_speed > 0.0:
                time.sleep(tick * self.simulation_speed)

    def _init_shared_storages(self) -> None:
        if self.shared_state is None:
            return
        self.shared_state["_storages"] = {
            name: {
                "current": 0,
                "peak": 0,
                "capacity": int(capacity),
            }
            for name, capacity in self.storage_capacities.items()
        }
        self.shared_state["_storage_timeline"] = {
            name: [{"time": 0.0, "value": 0}]
            for name in self.storage_capacities.keys()
        }

    def _update_storage_shared(self, storage_name: str, current: int) -> None:
        current_int = max(0, int(current))
        self.storage_peaks[storage_name] = max(self.storage_peaks[storage_name], current_int)

        if self.shared_state is None:
            return
        storages = self.shared_state.setdefault("_storages", {})
        if storage_name not in storages:
            storages[storage_name] = {
                "current": current_int,
                "peak": self.storage_peaks[storage_name],
                "capacity": int(self.storage_capacities.get(storage_name, 24)),
            }
        else:
            storages[storage_name]["current"] = current_int
            storages[storage_name]["peak"] = int(self.storage_peaks[storage_name])

        timeline = self.shared_state.setdefault("_storage_timeline", {})
        series = timeline.setdefault(storage_name, [])
        event_time = float(self.env.now)
        if (
            not series
            or int(series[-1].get("value", -1)) != current_int
            or float(series[-1].get("time", -1.0)) != event_time
        ):
            series.append({"time": event_time, "value": current_int})

    def _track_storage_after_put(self, storage_name: str, store: simpy.Store) -> None:
        self._update_storage_shared(storage_name, len(store.items))

    def _track_storage_after_get(self, storage_name: str, store: simpy.Store) -> None:
        self._update_storage_shared(storage_name, len(store.items))

    def add_station(
        self,
        station_name: str,
        processing_time_func: Callable[[Beam], float],
        queue_capacity: int = 5,
        num_servers: int = 1,
    ) -> None:
        previous_station: Optional[Station] = None
        if self.station_sequence and station_name != "Initial_Defab":
            prev_name = self.station_sequence[-1]
            if prev_name in MAIN_CHAIN_STATIONS and station_name in MAIN_CHAIN_STATIONS:
                previous_station = self.stations[prev_name]

        station = Station(
            self.env,
            station_name,
            processing_time_func,
            next_station=None,
            queue_capacity=queue_capacity,
            num_servers=num_servers,
            shared_state=self.shared_state,
            total_beams=self.total_beams,
            simulation_speed=self.simulation_speed,
            stop_event=self.stop_event,
            pause_event=self.pause_event,
            fast_mode=self.fast_mode,
            transport_times=self.transport_times,
            processing_params=self.processing_params,
            factory=self,
        )

        if previous_station is not None:
            previous_station.next_station = station

        self.stations[station_name] = station
        self.station_sequence.append(station_name)

    def should_route_defab(self, beam: Beam) -> bool:
        return beam.profile.kopplaat >= 1 or beam.profile.aangelaste_onderdelen >= 1

    def ingest_beam(self, beam: Beam):
        if self.should_route_defab(beam):
            yield self.storage_defab.put(beam)
            self._track_storage_after_put("Storage_Defab", self.storage_defab)
        else:
            yield self.storage_abc.put(beam)
            self._track_storage_after_put("Storage_ABC", self.storage_abc)

        self.beam_stats[beam.original_beam_type].append(beam)
        self.all_beams.append(beam)

    def send_to_storage_abc_from_defab(self, beam: Beam, station: Station):
        leg = ("Initial_Defab", "Storage_ABC")
        transport_time = max(0.0, float(self.transport_times.get(leg, 0.0)))
        if transport_time > 0.0:
            yield from self._timed_wait(transport_time)
            station.stats.transport_time_accumulated += transport_time

        while len(self.storage_abc.items) >= self.storage_abc.capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            yield self.env.timeout(0.1)
            station.stats.blocked_time += 0.1

        yield self.storage_abc.put(beam)
        self._track_storage_after_put("Storage_ABC", self.storage_abc)

        self.reclassified_transitions[(beam.original_beam_type, beam.profile.beam_type)] += 1

    def send_to_output_storage(self, beam: Beam, station: Station):
        leg = (station.name, "Output_Storage")
        transport_time = max(0.0, float(self.transport_times.get(leg, 0.0)))
        if transport_time > 0.0:
            yield from self._timed_wait(transport_time)
            station.stats.transport_time_accumulated += transport_time

        while len(self.output_storage.items) >= self.output_storage.capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            yield self.env.timeout(0.1)
            station.stats.blocked_time += 0.1

        yield self.output_storage.put(beam)
        self.total_output += 1
        self._track_storage_after_put("Output_Storage", self.output_storage)

    def _record_beam_exit(self, beam: Beam) -> None:
        beam.completion_time = float(self.env.now)

    def configure_conveyor_transfer(self, interval: float) -> None:
        self.conveyor_to_output_storage_interval = max(0.0, float(interval))
        self.env.process(self.periodic_conveyor_to_output_storage())

    def periodic_conveyor_to_output_storage(self):
        pickup_station = self.stations.get("Pickup_Conveyor")
        if pickup_station is None:
            return
        while True:
            if self._stop_requested():
                return
            wait_interval = max(0.1, self.conveyor_to_output_storage_interval)
            yield from self._timed_wait(wait_interval)
            if self._stop_requested():
                return
            while self.output_conveyor.items and len(self.output_storage.items) < self.output_storage.capacity:
                beam = yield self.output_conveyor.get()
                yield self.env.process(self.send_to_output_storage(beam, pickup_station))
                if beam.completion_time is None:
                    self._record_beam_exit(beam)

    def record_inbound_truck_trip(self, arrival_time: float, departure_time: float, beam_count: int, capacity: int) -> None:
        trip_index = len(self.inbound_truck_history) + 1
        load_pct = (float(beam_count) / float(capacity) * 100.0) if capacity > 0 else 0.0
        self.inbound_truck_history.append(
            {
                "truck_id": trip_index,
                "arrival_time": float(arrival_time),
                "departure_time": float(departure_time),
                "duration": max(0.0, float(departure_time) - float(arrival_time)),
                "beam_count": int(beam_count),
                "capacity": int(capacity),
                "fill_pct": load_pct,
            }
        )

    def configure_outbound_truck_dispatch(self, interval: float, capacity: int, loading_time_per_beam: float) -> None:
        self.outbound_truck_interval = max(0.0, float(interval))
        self.outbound_truck_capacity = max(0, int(capacity))
        self.outbound_loading_time_per_beam = max(0.0, float(loading_time_per_beam))
        if self.outbound_truck_interval > 0.0 and self.outbound_truck_capacity > 0:
            self.env.process(self.periodic_outbound_truck_arrival())

    def periodic_outbound_truck_arrival(self):
        while True:
            if self._stop_requested():
                return
            yield from self._timed_wait(self.outbound_truck_interval)
            if self._stop_requested():
                return
            arrival_time = float(self.env.now)
            loaded_count = 0

            while loaded_count < self.outbound_truck_capacity and self.output_conveyor.items:
                beam = yield self.output_conveyor.get()
                self.total_trucked += 1
                loaded_count += 1
                if self.outbound_loading_time_per_beam > 0.0:
                    yield from self._timed_wait(self.outbound_loading_time_per_beam)
                if beam.completion_time is None:
                    self._record_beam_exit(beam)

            removed_from_output_storage = 0
            while loaded_count < self.outbound_truck_capacity and self.output_storage.items:
                beam = yield self.output_storage.get()
                self.total_trucked += 1
                loaded_count += 1
                removed_from_output_storage += 1
                if self.outbound_loading_time_per_beam > 0.0:
                    yield from self._timed_wait(self.outbound_loading_time_per_beam)
                if beam.completion_time is None:
                    self._record_beam_exit(beam)

            if removed_from_output_storage > 0:
                self._track_storage_after_get("Output_Storage", self.output_storage)

            previous_arrival = None
            if self.outbound_truck_history:
                previous_arrival = float(self.outbound_truck_history[-1]["arrival_time"])

            load_pct = (float(loaded_count) / float(self.outbound_truck_capacity) * 100.0) if self.outbound_truck_capacity > 0 else 0.0
            self.outbound_truck_history.append(
                {
                    "truck_id": len(self.outbound_truck_history) + 1,
                    "arrival_time": arrival_time,
                    "departure_time": float(self.env.now),
                    "duration": max(0.0, float(self.env.now) - arrival_time),
                    "cycle_time": None if previous_arrival is None else max(0.0, arrival_time - previous_arrival),
                    "beam_count": int(loaded_count),
                    "capacity": int(self.outbound_truck_capacity),
                    "fill_pct": load_pct,
                }
            )

    def dispatch_from_pickup_conveyor(self, beam: Beam, station: Station):
        while len(self.output_conveyor.items) >= self.output_conveyor.capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            yield self.env.timeout(0.1)
            station.stats.blocked_time += 0.1

        yield self.output_conveyor.put(beam)

    def send_to_afkeur_storage(self, beam: Beam):
        while len(self.afkeur_storage.items) >= self.afkeur_storage.capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            yield self.env.timeout(0.1)

        yield self.afkeur_storage.put(beam)
        self.total_rejected += 1
        self._track_storage_after_put("Afkeur_Storage", self.afkeur_storage)

    def drain_storage_defab_to_station(self):
        station = self.stations["Initial_Defab"]
        while True:
            if self._stop_requested():
                return
            if not self.storage_defab.items:
                yield self.env.timeout(0.1)
                continue

            beam = yield self.storage_defab.get()
            self._track_storage_after_get("Storage_Defab", self.storage_defab)

            leg = ("Storage_Defab", "Initial_Defab")
            transport = max(0.0, float(self.transport_times.get(leg, 0.0)))
            if transport > 0.0:
                yield from self._timed_wait(transport)
                station.stats.transport_time_accumulated += transport

            yield station.put_beam(beam)

    def drain_storage_abc_to_scanstation(self):
        station = self.stations["Scanstation"]
        while True:
            if self._stop_requested():
                return
            if not self.storage_abc.items:
                yield self.env.timeout(0.1)
                continue

            beam = yield self.storage_abc.get()
            self._track_storage_after_get("Storage_ABC", self.storage_abc)

            leg = ("Storage_ABC", "Scanstation")
            transport = max(0.0, float(self.transport_times.get(leg, 0.0)))
            if transport > 0.0:
                yield from self._timed_wait(transport)
                station.stats.transport_time_accumulated += transport

            yield station.put_beam(beam)

    def periodic_empty_storage(self, storage_name: str, interval: float):
        if interval <= 0.0:
            return

        store_lookup = {
            "Afkeur_Storage": self.afkeur_storage,
            "Output_Storage": self.output_storage,
        }
        store = store_lookup.get(storage_name)
        if store is None:
            return

        while True:
            if self._stop_requested():
                return
            yield from self._timed_wait(interval)
            if self._stop_requested():
                return
            if not store.items:
                continue

            drain_count = len(store.items)
            for _ in range(drain_count):
                yield store.get()
            self._track_storage_after_get(storage_name, store)

    def get_station_occupation(self, station_name: str) -> float:
        if self.total_simulation_time == 0:
            return 0.0
        return (self.stations[station_name].stats.busy_time / self.total_simulation_time) * 100.0


def _normalized_type_weights(type_weights: Optional[Dict[str, float]] = None) -> Dict[str, float]:
    source = type_weights or TYPE_WEIGHTS
    total = sum(max(0.0, float(source.get(beam_type, 0.0))) for beam_type in BEAM_TYPES)
    if total <= 0.0:
        return {beam_type: 1.0 / len(BEAM_TYPES) for beam_type in BEAM_TYPES}
    return {
        beam_type: max(0.0, float(source.get(beam_type, 0.0))) / total
        for beam_type in BEAM_TYPES
    }


def _sample_profile_for_type(
    beam_type: str,
    subtype_weights: Optional[Dict[str, List[float]]] = None,
) -> BeamProfile:
    options = SUBTYPE_TABLE[beam_type]
    custom = None if subtype_weights is None else subtype_weights.get(beam_type)
    if custom is not None and len(custom) == len(options):
        weights = [max(0.0, float(value)) for value in custom]
        if sum(weights) <= 0.0:
            weights = [float(item["prob"]) for item in options]
    else:
        weights = [float(item["prob"]) for item in options]
    selected = random.choices(options, weights=weights, k=1)[0]
    return BeamProfile(
        beam_type=beam_type,
        version=int(selected["version"]),
        kopplaat=int(selected["kopplaat"]),
        tussenschotjes=int(selected["tussenschotjes"]),
        aangelaste_onderdelen=int(selected["aangelaste_onderdelen"]),
    )


def _sample_beam_for_storage(
    beam_id: int,
    creation_time: float,
    storage_name: str,
    type_weights: Optional[Dict[str, float]] = None,
    subtype_weights: Optional[Dict[str, List[float]]] = None,
) -> Beam:
    normalized = _normalized_type_weights(type_weights)
    types = list(normalized.keys())
    probs = [normalized[t] for t in types]

    while True:
        beam_type = random.choices(types, weights=probs, k=1)[0]
        profile = _sample_profile_for_type(beam_type, subtype_weights=subtype_weights)
        routes_to_defab = profile.kopplaat >= 1 or profile.aangelaste_onderdelen >= 1
        if storage_name == "Storage_Defab" and not routes_to_defab:
            continue
        if storage_name == "Storage_ABC" and routes_to_defab:
            continue
        return Beam(
            beam_id=beam_id,
            beam_type=profile.beam_type,
            profile=profile,
            original_kopplaat=int(profile.kopplaat),
            original_tussenschotjes=int(profile.tussenschotjes),
            original_aangelaste=int(profile.aangelaste_onderdelen),
            original_version=int(profile.version),
            creation_time=float(creation_time),
            original_beam_type=profile.beam_type,
        )


def run_simulation(
    beam_counts: Optional[Dict[str, int]] = None,
    servers_per_station: Optional[Dict[str, int]] = None,
    processing_times: Optional[Dict[str, Dict[str, float]]] = None,
    queue_capacity: int = 5,
    queue_capacities: Optional[Dict[str, int]] = None,
    processing_params: Optional[Dict[str, Dict[str, float]]] = None,
    transport_times: Optional[Dict[Tuple[str, str], float]] = None,
    batch_size: int = 5,
    batch_interval: float = 0.0,
    inbound_truck_interval: float = DEFAULT_INBOUND_TRUCK_INTERVAL,
    inbound_truck_capacity: int = DEFAULT_INBOUND_TRUCK_CAPACITY,
    sim_duration: Optional[float] = None,
    simulation_speed: float = 0.0,
    shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
    stop_event: Optional[threading.Event] = None,
    pause_event: Optional[threading.Event] = None,
    fast_mode: bool = False,
    intra_zaag_transport: Optional[float] = None,
    emptying_intervals: Optional[Dict[str, float]] = None,
    prefill_counts: Optional[Dict[str, int]] = None,
    conveyor_to_output_storage_interval: float = DEFAULT_CONVEYOR_TO_OUTPUT_STORAGE_INTERVAL,
    truck_interval: float = DEFAULT_OUTBOUND_TRUCK_INTERVAL,
    truck_capacity: int = DEFAULT_OUTBOUND_TRUCK_CAPACITY,
    outbound_truck_interval: Optional[float] = None,
    outbound_truck_capacity: Optional[int] = None,
    outbound_loading_time_per_beam: float = DEFAULT_OUTBOUND_LOADING_TIME_PER_BEAM,
    type_weights: Optional[Dict[str, float]] = None,
    subtype_weights: Optional[Dict[str, List[float]]] = None,
):
    del processing_times
    del queue_capacity
    del batch_size

    prefill_cfg = {name: 0 for name in DEFAULT_STORAGE_CAPACITIES.keys()}
    if prefill_counts:
        for storage_name, value in prefill_counts.items():
            if storage_name in prefill_cfg:
                prefill_cfg[storage_name] = max(0, int(value))

    beam_counts_in = dict(DEFAULT_BEAM_COUNTS)
    if beam_counts:
        for key in BEAM_TYPES:
            if key in beam_counts:
                beam_counts_in[key] = max(0, int(beam_counts[key]))
    total_beams = int(sum(beam_counts_in.values())) + int(prefill_cfg["Storage_Defab"]) + int(prefill_cfg["Storage_ABC"])

    queue_caps = dict(DEFAULT_QUEUE_CAPACITIES)
    if queue_capacities:
        for station_name, value in queue_capacities.items():
            if station_name in queue_caps:
                queue_caps[station_name] = max(1, int(value))

    processing_cfg = {name: dict(values) for name, values in DEFAULT_PROCESSING_PARAMS.items()}
    if processing_params:
        for station_name, values in processing_params.items():
            if station_name in processing_cfg:
                processing_cfg[station_name].update(values)

    if intra_zaag_transport is not None:
        processing_cfg["Zaagstation"]["intra_transport"] = max(0.0, float(intra_zaag_transport))

    transport_cfg = dict(DEFAULT_TRANSPORT_TIMES)
    if transport_times:
        for leg, value in transport_times.items():
            transport_cfg[tuple(leg)] = max(0.0, float(value))

    servers_cfg = {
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
    if servers_per_station:
        for station_name, value in servers_per_station.items():
            if station_name in servers_cfg:
                servers_cfg[station_name] = max(1, int(value))

    interval_cfg = dict(DEFAULT_EMPTYING_INTERVALS)
    if emptying_intervals:
        for key, value in emptying_intervals.items():
            if key in interval_cfg:
                interval_cfg[key] = max(0.0, float(value))

    inbound_interval_cfg = max(0.0, float(inbound_truck_interval))
    inbound_capacity_cfg = max(1, int(inbound_truck_capacity))
    outbound_interval_cfg = max(
        0.0,
        float(truck_interval if outbound_truck_interval is None else outbound_truck_interval),
    )
    outbound_capacity_cfg = max(
        0,
        int(truck_capacity if outbound_truck_capacity is None else outbound_truck_capacity),
    )
    outbound_loading_time_cfg = max(0.0, float(outbound_loading_time_per_beam))
    conveyor_to_output_storage_interval_cfg = max(0.0, float(conveyor_to_output_storage_interval))

    env = simpy.Environment()

    if shared_state is not None:
        shared_state.clear()

    factory = FactorySimulation(
        env,
        shared_state=shared_state,
        total_beams=total_beams,
        simulation_speed=simulation_speed,
        stop_event=stop_event,
        pause_event=pause_event,
        fast_mode=fast_mode,
        transport_times=transport_cfg,
        processing_params=processing_cfg,
    )

    def processing_func(station_name: str) -> Callable[[Beam], float]:
        def _func(beam: Beam) -> float:
            if station_name == "Initial_Defab":
                kp_t = float(processing_cfg["Initial_Defab"].get("kopplaat_time", 2.0))
                a_t_sec = float(processing_cfg["Initial_Defab"].get("aangelaste_time_sec", 56.0))
                return (beam.original_kopplaat * kp_t) + (beam.original_aangelaste * (a_t_sec / 60.0))

            if station_name == "Scanstation":
                return float(processing_cfg["Scanstation"].get("base", 2.0))

            if station_name == "Scanstation_2":
                return float(processing_cfg["Scanstation_2"].get("base", 2.0))

            if station_name == "Labelen":
                return float(processing_cfg["Labelen"].get("base", 1.0))

            if station_name == "Zaagstation":
                return float(processing_cfg["Zaagstation"].get("base", 5.0))

            if station_name == "Snijstation":
                sec = float(processing_cfg["Snijstation"].get("tussenschotjes_time_sec", 132.0))
                return beam.profile.tussenschotjes * (sec / 60.0)

            if station_name == "Freesstation":
                per = float(processing_cfg["Freesstation"].get("per_leftover_min", 6.0))
                min_time = float(processing_cfg["Freesstation"].get("min_time", 1.0))
                value = (beam.original_aangelaste + beam.original_tussenschotjes) * per
                return max(min_time, value)

            if station_name == "Straalkabine":
                return float(processing_cfg["Straalkabine"].get("base", 15.0))

            if station_name == "Pickup_Conveyor":
                return float(processing_cfg["Pickup_Conveyor"].get("base", 0.0))

            return 0.0

        return _func

    for station_name in STATION_NAMES:
        factory.add_station(
            station_name,
            processing_func(station_name),
            queue_capacity=queue_caps.get(station_name, 1),
            num_servers=servers_cfg.get(station_name, 1),
        )

    env.process(factory.drain_storage_defab_to_station())
    env.process(factory.drain_storage_abc_to_scanstation())
    factory.configure_conveyor_transfer(conveyor_to_output_storage_interval_cfg)
    env.process(factory.periodic_empty_storage("Afkeur_Storage", interval_cfg["Afkeur_Storage"]))
    factory.configure_outbound_truck_dispatch(
        outbound_interval_cfg,
        outbound_capacity_cfg,
        outbound_loading_time_cfg,
    )

    if shared_state is not None:
        shared_state["_meta"] = {
            "status": "running",
            "total_beams": total_beams,
            "total_time": float(sim_duration) if sim_duration is not None and float(sim_duration) > 0 else 0.0,
            "current_time": 0.0,
            "exit_times": [],
            "takt_times": [],
            "inbound_trucks": [],
            "outbound_trucks": [],
        }

    next_beam_id = 0

    for storage_name in ("Storage_Defab", "Storage_ABC"):
        prefill_count = min(prefill_cfg[storage_name], int(factory.storage_capacities[storage_name]))
        target_store = factory.storage_defab if storage_name == "Storage_Defab" else factory.storage_abc
        for _ in range(prefill_count):
            beam = _sample_beam_for_storage(
                next_beam_id,
                0.0,
                storage_name,
                type_weights=type_weights,
                subtype_weights=subtype_weights,
            )
            next_beam_id += 1
            target_store.items.append(beam)
            factory.beam_stats[beam.original_beam_type].append(beam)
            factory.all_beams.append(beam)
        factory._update_storage_shared(storage_name, len(target_store.items))

    for storage_name in ("Afkeur_Storage", "Output_Storage"):
        prefill_count = min(prefill_cfg[storage_name], int(factory.storage_capacities[storage_name]))
        target_store = factory.afkeur_storage if storage_name == "Afkeur_Storage" else factory.output_storage
        for _ in range(prefill_count):
            beam = _sample_beam_for_storage(
                next_beam_id,
                0.0,
                "Storage_ABC",
                type_weights=type_weights,
                subtype_weights=subtype_weights,
            )
            beam.completion_time = 0.0
            next_beam_id += 1
            target_store.items.append(beam)
        factory._update_storage_shared(storage_name, len(target_store.items))

    def generator_process():
        beam_id = next_beam_id
        normalized = _normalized_type_weights(type_weights)
        types = list(normalized.keys())
        probs = [normalized[t] for t in types]
        remaining_beams = total_beams
        while remaining_beams > 0:
            if stop_event is not None and stop_event.is_set():
                break
            truck_arrival_time = float(env.now)
            truck_load = min(inbound_capacity_cfg, remaining_beams)
            for load_index in range(truck_load):
                beam_type = random.choices(types, weights=probs, k=1)[0]
                profile = _sample_profile_for_type(beam_type, subtype_weights=subtype_weights)
                beam = Beam(
                    beam_id=beam_id,
                    beam_type=profile.beam_type,
                    profile=profile,
                    original_kopplaat=int(profile.kopplaat),
                    original_tussenschotjes=int(profile.tussenschotjes),
                    original_aangelaste=int(profile.aangelaste_onderdelen),
                    original_version=int(profile.version),
                    creation_time=float(env.now),
                    original_beam_type=profile.beam_type,
                )
                beam_id += 1
                remaining_beams -= 1
                yield env.process(factory.ingest_beam(beam))
                if load_index < truck_load - 1 and batch_interval > 0.0:
                    yield from factory._timed_wait(max(0.0, float(batch_interval)))

            factory.record_inbound_truck_trip(
                truck_arrival_time,
                float(env.now),
                truck_load,
                inbound_capacity_cfg,
            )
            if remaining_beams > 0 and inbound_interval_cfg > 0.0:
                yield from factory._timed_wait(inbound_interval_cfg)

    env.process(generator_process())

    stopped = False
    total_time_limit = float(sim_duration) if sim_duration is not None and float(sim_duration) > 0 else None
    manual_control = stop_event is not None or pause_event is not None

    if not manual_control:
        if total_time_limit is not None:
            env.run(until=total_time_limit)
        else:
            env.run()
    else:
        while env._queue:
            if stop_event is not None and stop_event.is_set():
                stopped = True
                break
            if pause_event is not None and not pause_event.is_set():
                if shared_state is not None and "_meta" in shared_state:
                    shared_state["_meta"]["status"] = "paused"
                time.sleep(0.05)
                continue
            if shared_state is not None and "_meta" in shared_state and shared_state["_meta"].get("status") == "paused":
                shared_state["_meta"]["status"] = "running"
            if total_time_limit is not None and env.now >= total_time_limit:
                break
            env.step()
            if shared_state is not None and "_meta" in shared_state and not fast_mode:
                shared_state["_meta"]["current_time"] = float(env.now)

    factory.total_simulation_time = float(env.now)

    if shared_state is not None:
        if fast_mode:
            for station_name in factory.station_sequence:
                station = factory.stations[station_name]
                shared_state[station_name] = {
                    "progress": 1.0 if (not stopped and factory.total_simulation_time > 0) else 0.0,
                    "queue": [beam.profile.beam_type for beam in station.input_queue.items],
                    "beams_processed": int(station.stats.beams_processed),
                    "total_beams": total_beams,
                }
            for storage_name, store in [
                ("Storage_Defab", factory.storage_defab),
                ("Storage_ABC", factory.storage_abc),
                ("Afkeur_Storage", factory.afkeur_storage),
                ("Output_Storage", factory.output_storage),
            ]:
                factory._update_storage_shared(storage_name, len(store.items))

        status = "stopped" if stopped else "done"
        prev_meta = shared_state.get("_meta", {})
        shared_state["_meta"] = {
            "status": status,
            "total_beams": total_beams,
            "total_time": float(total_time_limit) if total_time_limit is not None else 0.0,
            "current_time": float(factory.total_simulation_time),
            "simulation_time": float(factory.total_simulation_time),
            "exit_times": list(prev_meta.get("exit_times", [])),
            "takt_times": list(prev_meta.get("takt_times", [])),
            "total_rejected": int(factory.total_rejected),
            "total_output": int(factory.total_output),
            "total_trucked": int(factory.total_trucked),
            "inbound_trucks": list(factory.inbound_truck_history),
            "outbound_trucks": list(factory.outbound_truck_history),
        }

    return factory


if __name__ == "__main__":
    run_simulation()
