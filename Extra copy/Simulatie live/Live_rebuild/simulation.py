"""
Factory Simulation with Finite Queues and Blocking Behavior

Each station has:
- A finite input queue (capacity 5 beams)
- Single server (processes 1 beam at a time)
- Blocking behavior: Cannot release a beam unless the next station has queue space
- This blocking propagates upstream naturally

Key Design Decisions:
- Use simpy.Store(capacity=5) for finite queues, not infinite simpy.Resource queues
- Custom Station class manages its own queue and processing
- Blocking is implemented by polling the next station's queue before release
- Beams are simple objects that carry metadata (type, arrival time)
"""

import simpy
import random
import time
import threading
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable, Any
from collections import defaultdict
import statistics

@dataclass
class BeamType:
    """Definition of a beam type with processing times per station"""
    name: str
    processing_times: Dict[str, float]  # station_name: processing_time

@dataclass
class Beam:
    """Represents a single beam moving through the factory"""
    beam_id: int
    beam_type: str
    creation_time: float
    completion_time: Optional[float] = None

@dataclass
class StationStats:
    """Statistics for a workstation"""
    busy_time: float = 0.0
    waiting_times: List[float] = field(default_factory=list)
    beams_processed: int = 0
    max_queue_length: int = 0
    blocked_time: float = 0.0  # Time station remains blocked waiting for next station

class Station:
    """
    A factory station with blocking behavior and finite queue capacity.
    
    Design:
    - input_queue: simpy.Store with capacity 5 (NOT unlimited Resource)
    - servers: simpy.Resource for parallel processing (1 or more servers)
    - Blocking: Cannot release a beam unless the next station's queue has space
    - This creates natural backpressure/blocking upstream
    """
    
    def __init__(self, env: simpy.Environment, name: str, 
                 processing_time_func: Callable[[str], float],
                 next_station: Optional['Station'] = None,
                 queue_capacity: int = 5,
                 num_servers: int = 1,
                 shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
                 total_beams: int = 0,
                 simulation_speed: float = 0.0,
                 stop_event: Optional[threading.Event] = None,
                 pause_event: Optional[threading.Event] = None,
                 fast_mode: bool = False):
        """
        Initialize a station.
        
        Args:
            env: SimPy environment
            name: Station name (e.g., 'Unload&weigh')
            processing_time_func: Function(beam_type: str) -> float
                                  Returns processing time for this beam type
            next_station: Reference to next station in the chain (None if last)
            queue_capacity: Max beams in input queue (default 5)
            num_servers: Number of parallel servers/machines (default 1)
        """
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
        
        # Finite input queue - THIS IS KEY: Store with capacity, not infinite Resource
        self.input_queue = simpy.Store(env, capacity=queue_capacity)
        
        # Servers: Resource for parallel processing (1 or more servers)
        self.servers = simpy.Resource(env, capacity=num_servers)
        
        # Statistics
        self.stats = StationStats()

        # Shared state entry used by the GUI for live polling
        if self.shared_state is not None:
            self.shared_state[self.name] = {
                "progress": 0.0,
                "queue": [],
                "beams_processed": 0,
                "total_beams": int(total_beams),
            }
        
        # Start the processing loops (one per server)
        for _ in range(num_servers):
            env.process(self._process_beams())

    def _sleep_realtime(self, sim_minutes: float) -> None:
        """Optionally slow down simulation for live GUI observation."""
        if not self.fast_mode and self.simulation_speed > 0.0 and sim_minutes > 0.0:
            time.sleep(sim_minutes * self.simulation_speed)

    def _stop_requested(self) -> bool:
        """Return True when an external stop was requested."""
        return self.stop_event is not None and self.stop_event.is_set()

    def _pause_requested(self) -> bool:
        """Return True when execution is paused by the GUI."""
        return self.pause_event is not None and not self.pause_event.is_set()

    def _record_exit(self, completion_time: float) -> None:
        """Append exit and takt-time data to shared meta state."""
        if self.shared_state is None:
            return

        meta = self.shared_state.setdefault("_meta", {})
        exit_times = meta.setdefault("exit_times", [])
        takt_times = meta.setdefault("takt_times", [])
        exit_times.append(float(completion_time))
        if len(exit_times) >= 2:
            takt_times.append(float(exit_times[-1] - exit_times[-2]))

    def _update_shared_state(self, progress: Optional[float] = None) -> None:
        """Push current station state to the shared dictionary."""
        if self.fast_mode:
            return

        if self.shared_state is None or self.name not in self.shared_state:
            return

        station_state = self.shared_state[self.name]
        if progress is not None:
            station_state["progress"] = max(0.0, min(1.0, float(progress)))

        station_state["queue"] = [beam.beam_type for beam in self.input_queue.items]
        station_state["beams_processed"] = int(self.stats.beams_processed)
        station_state["total_beams"] = int(self.total_beams)

        if "_meta" in self.shared_state:
            self.shared_state["_meta"]["current_time"] = float(self.env.now)
    
    def _process_beams(self):
        """
        Main processing loop:
        1. Wait for a beam in the input queue
        2. Process the beam (takes processing_time)
        3. Try to send to next station (BLOCKS if next station's queue is full)
        4. Repeat
        """
        while True:
            if self._stop_requested():
                break

            self._update_shared_state(progress=0.0)

            # Step 1: Get a beam from the input queue
            # Poll queue so we can respond quickly to stop_event.
            queue_arrival_time = self.env.now
            while not self.input_queue.items:
                if self._stop_requested():
                    return
                if self._pause_requested():
                    while not self.pause_event.is_set():
                        if self._stop_requested():
                            return
                        yield self.env.timeout(0.1)
                yield self.env.timeout(0.1)
                self._sleep_realtime(0.1)
                self._update_shared_state(progress=0.0)

            beam = yield self.input_queue.get()
            self._update_shared_state(progress=0.0)
            
            # Record time spent waiting in this station's queue
            wait_time = self.env.now - queue_arrival_time
            self.stats.waiting_times.append(wait_time)
            self.stats.max_queue_length = max(
                self.stats.max_queue_length, 
                len(self.input_queue.items)
            )
            

            
            # Request a server (if multiple servers, multiple beams can process simultaneously)
            with self.servers.request() as server_request:
                yield server_request
                
                # Step 2: Process the beam on this server
                processing_duration = self.processing_time_func(beam.beam_type)
                if self._stop_requested():
                    return

                if processing_duration <= 0.0:
                    self._update_shared_state(progress=1.0)
                elif self.fast_mode:
                    yield self.env.timeout(processing_duration)
                else:
                    elapsed = 0.0
                    while elapsed < processing_duration:
                        if self._stop_requested():
                            return
                        if self._pause_requested():
                            while not self.pause_event.is_set():
                                if self._stop_requested():
                                    return
                                yield self.env.timeout(0.1)
                        tick = min(1.0, processing_duration - elapsed)
                        yield self.env.timeout(tick)
                        elapsed += tick
                        self._sleep_realtime(tick)
                        self._update_shared_state(progress=elapsed / processing_duration)
                
                # Update statistics
                self.stats.busy_time += processing_duration
                self.stats.beams_processed += 1
                self._update_shared_state(progress=1.0)
            
            # Step 3: BLOCKING BEHAVIOR
            # Before releasing this beam, check if next station has queue space
            # If the next station's queue is full, this station BLOCKS
            if self.next_station is not None:
                # This is a generator that yields while waiting for space
                yield self.env.process(self._send_to_next_station(beam))
                if self._stop_requested():
                    return
            else:
                # If no next station (last in chain), beam exits the factory
                beam.completion_time = self.env.now
                self._record_exit(beam.completion_time)

            self._update_shared_state(progress=0.0)
    
    def _send_to_next_station(self, beam: Beam):
        """
        Blocking send: Waits until next station's queue has space.
        
        This implements BLOCKING: if the next station's queue is full (5 beams),
        this station cannot release the beam and thus cannot process new beams
        from its queue. This creates natural backpressure.
        
        Polling Implementation:
        - We poll every 0.1 time units
        - This is efficient and works well for most manufacturing scenarios
        """
        # Poll until next station has space in its queue
        while len(self.next_station.input_queue.items) >= self.next_station.queue_capacity:
            if self._stop_requested():
                return
            if self._pause_requested():
                while not self.pause_event.is_set():
                    if self._stop_requested():
                        return
                    yield self.env.timeout(0.1)
            # Next station's queue is full - we are BLOCKED
            yield self.env.timeout(0.1)  # Check again after 0.1 time units
            self._sleep_realtime(0.1)
            self.stats.blocked_time += 0.1
            self._update_shared_state()
            self.next_station._update_shared_state()
        
        # Now we have space in next station's queue, send the beam
        yield self.next_station.input_queue.put(beam)
        self._update_shared_state()
        self.next_station._update_shared_state()
    
    def put_beam(self, beam: Beam):
        """
        Add a beam to this station's input queue.
        Yields until beam is added (if queue is full, caller blocks).
        """
        event = self.input_queue.put(beam)
        self._update_shared_state()
        return event
    
    def get_queue_length(self) -> int:
        """Current number of beams in input queue"""
        return len(self.input_queue.items)
    
    def get_average_waiting_time(self) -> float:
        """Average time beams wait in this station's queue"""
        if not self.stats.waiting_times:
            return 0.0
        return statistics.mean(self.stats.waiting_times)

class FactorySimulation:
    """
    Factory simulation using linked Station objects.
    
    Stations are added in sequence and automatically linked.
    Beams flow from the first station through to the last.
    """
    
    def __init__(self, env: simpy.Environment, scheduling_mode: int = 2,
                 shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
                 total_beams: int = 0,
                 simulation_speed: float = 0.0,
                 stop_event: Optional[threading.Event] = None,
                 pause_event: Optional[threading.Event] = None,
                 fast_mode: bool = False):
        self.env = env
        self.scheduling_mode = scheduling_mode
        self.stations: Dict[str, Station] = {}  # name -> Station object
        self.station_sequence: List[str] = []    # Ordered list of station names
        self.beam_stats: Dict[str, List[Beam]] = defaultdict(list)
        self.total_simulation_time: float = 0.0
        self.shared_state: Dict[str, Dict[str, Any]] = shared_state if shared_state is not None else {}
        self.total_beams = total_beams
        self.simulation_speed = simulation_speed
        self.stop_event = stop_event
        self.pause_event = pause_event
        self.fast_mode = fast_mode
        
    def add_station(self, station_name: str, 
                    processing_time_func: Callable[[str], float],
                    queue_capacity: int = 5,
                    num_servers: int = 1):
        """
        Add a station to the factory (in order).
        
        Stations are automatically linked: each station's next_station
        points to the station added after it.
        
        Args:
            station_name: Name of the station
            processing_time_func: Function that takes beam_type and returns processing time
            queue_capacity: Max beams in queue (default 5)
            num_servers: Number of parallel servers/machines (default 1)
        """
        # Get the previous station (if any)
        previous_station = None
        if self.station_sequence:
            previous_station = self.stations[self.station_sequence[-1]]
        
        # Create the new station
        station = Station(
            self.env,
            station_name,
            processing_time_func,
            next_station=None,  # Will be set when next station is added
            queue_capacity=queue_capacity,
            num_servers=num_servers,  # Pass the number of servers
            shared_state=self.shared_state,
            total_beams=self.total_beams,
            simulation_speed=self.simulation_speed,
            stop_event=self.stop_event,
            pause_event=self.pause_event,
            fast_mode=self.fast_mode,
        )
        
        # Link: previous -> this new station
        if previous_station is not None:
            previous_station.next_station = station
        
        # Store the station
        self.stations[station_name] = station
        self.station_sequence.append(station_name)
    
    def ingest_beam(self, beam: Beam):
        """
        Generator that sends a beam into the first station's queue.
        
        The beam begins its journey through the factory.
        """
        if not self.station_sequence:
            raise ValueError("No stations added to the factory!")
        
        first_station = self.stations[self.station_sequence[0]]
        yield first_station.put_beam(beam)  # Yield the Store.put() event
        self.beam_stats[beam.beam_type].append(beam)
    
    def generate_beams(self, beam_type_name: str, count: int, 
                       arrival_interval: float = 0.0):
        """
        Generate multiple beams of the same type.
        
        Args:
            beam_type_name: Name of beam type (e.g., 'Type_A')
            count: Number of beams to generate
            arrival_interval: Time between arrivals (0 = all arrive at once)
        """
        for i in range(count):
            beam = Beam(
                beam_id=i,
                beam_type=beam_type_name,
                creation_time=self.env.now
            )
            yield self.env.process(self.ingest_beam(beam))
            if arrival_interval > 0:
                yield self.env.timeout(arrival_interval)
    
    def get_station_occupation(self, station_name: str) -> float:
        """Calculate station occupation percentage"""
        if self.total_simulation_time == 0:
            return 0.0
        return (self.stations[station_name].stats.busy_time / self.total_simulation_time) * 100
    
    def print_results(self):
        """Print detailed simulation results"""
        mode_names = {1: "Random Order", 2: "Fixed Batch (A+, A, B, C)", 3: "Custom Sequence"}
        mode_name = mode_names.get(self.scheduling_mode, "Unknown")
        
        print("\n" + "="*70)
        print("FACTORY SIMULATION RESULTS (With Blocking & Finite Queues)")
        print("="*70)
        print(f"\nScheduling Mode: {self.scheduling_mode} ({mode_name})")
        print(f"Total Simulation Time: {self.total_simulation_time:.2f} minutes")
        
        print("\n" + "-"*70)
        print("STATION STATISTICS (in factory sequence)")
        print("-"*70)
        
        for station_name in self.station_sequence:
            station = self.stations[station_name]
            occupation = self.get_station_occupation(station_name)
            avg_waiting = station.get_average_waiting_time()
            
            print(f"\n{station_name}")
            print(f"  Servers: {station.num_servers}")
            print(f"  Queue Capacity: {station.queue_capacity}")
            print(f"  Beams Processed: {station.stats.beams_processed}")
            print(f"  Occupation: {occupation:.2f}%")
            print(f"  Avg Queue Wait Time: {avg_waiting:.2f} minutes")
            print(f"  Max Queue Length: {station.stats.max_queue_length}")
            print(f"  Blocked Time: {station.stats.blocked_time:.2f} minutes")
        
        print("\n" + "-"*70)
        print("BEAM TYPE STATISTICS")
        print("-"*70)
        
        for beam_type_name in ['Type_A+', 'Type_A', 'Type_B', 'Type_C']:
            if beam_type_name not in self.beam_stats:
                continue
            
            beams = self.beam_stats[beam_type_name]
            count = len(beams)
            
            # Calculate average production time
            production_times = [
                b.completion_time - b.creation_time 
                for b in beams 
                if b.completion_time is not None
            ]
            avg_production_time = statistics.mean(production_times) if production_times else 0.0
            
            print(f"\n{beam_type_name}")
            print(f"  Count Produced: {count}")
            print(f"  Average Production Time: {avg_production_time:.2f} minutes")


def run_simulation(
    scheduling_mode=2,
    custom_sequence=None,
    beam_counts: Optional[Dict[str, int]] = None,
    servers_per_station: Optional[Dict[str, int]] = None,
    processing_times: Optional[Dict[str, Dict[str, float]]] = None,
    queue_capacity: int = 5,
    batch_size: int = 5,
    batch_interval: float = 0.0,
    sim_duration: Optional[float] = None,
    simulation_speed: float = 0.0,
    shared_state: Optional[Dict[str, Dict[str, Any]]] = None,
    stop_event: Optional[threading.Event] = None,
    pause_event: Optional[threading.Event] = None,
    fast_mode: bool = False,
):
    """
    Run the factory simulation with different scheduling modes.
    
    Args:
        scheduling_mode: 1 = random, 2 = fixed (A+, A, B, C), 3 = custom
        custom_sequence: For mode 3, list of (beam_type, count) tuples
        beam_counts: Optional override for number of beams per type
        servers_per_station: Optional override for number of servers per station
        processing_times: Optional override for processing-time matrix
        queue_capacity: Input queue capacity per station
        batch_size: Batch size used in fixed mode generation
        batch_interval: Simulation minutes between generated beams
        sim_duration: Optional stop time for simulation
        simulation_speed: Real-time factor in seconds per simulation minute
        shared_state: Optional mutable dict updated for live GUI polling
        stop_event: Optional event to request clean early termination
        pause_event: Optional event where set=running and clear=paused
        fast_mode: Skip live progress updates for maximum simulation speed
    """
    
    # Define beam types with processing times per station
    default_processing_times = {
        'Type_A+': {
            'Unload&weigh': 5.0,
            'Initial De-Fab': 0.0,
            'Probe': 15.0,
            'Sampling': 10.0,
            'Grinding': 0.0,
            'Shot-Blasting': 100.0
        },
        'Type_A': {
            'Unload&weigh': 5.0,
            'Initial De-Fab': 30.0,
            'Probe': 15.0,
            'Sampling': 10.0,
            'Grinding': 60.0,
            'Shot-Blasting': 100.0
        },
        'Type_B': {
            'Unload&weigh': 7.0,
            'Initial De-Fab': 60.0,
            'Probe': 25.0,
            'Sampling': 10.0,
            'Grinding': 180.0,
            'Shot-Blasting': 100.0
        },
        'Type_C': {
            'Unload&weigh': 10.0,
            'Initial De-Fab': 180.0,
            'Probe': 25.0,
            'Sampling': 10.0,
            'Grinding': 240.0,
            'Shot-Blasting': 100.0,
        },
    }
    processing_time_matrix = processing_times or default_processing_times

    # Station sequence
    station_names = ['Unload&weigh', 'Initial De-Fab', 'Probe', 'Sampling', 'Grinding', 'Shot-Blasting']

    beam_types = {
        'Type_A+': BeamType('Type_A+', {
            station: float(processing_time_matrix['Type_A+'][station])
            for station in station_names
        }),
        'Type_A': BeamType('Type_A', {
            station: float(processing_time_matrix['Type_A'][station])
            for station in station_names
        }),
        'Type_B': BeamType('Type_B', {
            station: float(processing_time_matrix['Type_B'][station])
            for station in station_names
        }),
        'Type_C': BeamType('Type_C', {
            station: float(processing_time_matrix['Type_C'][station])
            for station in station_names
        })
    }
    
    # Beam counts for each type
    default_beam_counts = {
        'Type_A+': 10,
        'Type_A': 10,
        'Type_B': 10,
        'Type_C': 10
    }
    beam_counts = beam_counts or default_beam_counts
    total_beams = int(sum(max(0, int(v)) for v in beam_counts.values()))
    
    # Create simulation environment
    env = simpy.Environment()
    factory = FactorySimulation(
        env,
        scheduling_mode=scheduling_mode,
        shared_state=shared_state,
        total_beams=total_beams,
        simulation_speed=simulation_speed,
        stop_event=stop_event,
        pause_event=pause_event,
        fast_mode=fast_mode,
    )
    
    # Number of parallel servers per station (change these to have multiple servers)
    default_servers_per_station = {
        'Unload&weigh': 1,
        'Initial De-Fab': 1,
        'Probe': 1,
        'Sampling': 1,
        'Grinding': 1,  # Change to 2 or more to add parallel machines
        'Shot-Blasting': 1
    }
    servers_per_station = servers_per_station or default_servers_per_station

    if shared_state is not None:
        shared_state.clear()
    
    # Add stations with finite queues (capacity=5)
    for station_name in station_names:
        # Create a processing time function for this station
        def make_processing_func(station_name):
            def get_processing_time(beam_type: str) -> float:
                if beam_type in beam_types:
                    return beam_types[beam_type].processing_times.get(station_name, 0.0)
                return 0.0
            return get_processing_time
        
        factory.add_station(
            station_name, 
            make_processing_func(station_name), 
            queue_capacity=queue_capacity,
            num_servers=servers_per_station.get(station_name, 1)
        )

    if shared_state is not None:
        shared_state["_meta"] = {
            "status": "running",
            "total_beams": total_beams,
            "total_time": float(sim_duration) if sim_duration is not None and float(sim_duration) > 0 else 0.0,
            "current_time": 0.0,
            "exit_times": [],
            "takt_times": [],
        }
    
    # Generate beams based on scheduling mode
    if scheduling_mode == 1:
        # Mode 1: Completely random order
        beam_list = []
        for beam_type_name, count in beam_counts.items():
            for i in range(count):
                beam_list.append(beam_type_name)
        
        random.shuffle(beam_list)
        
        for beam_type_name in beam_list:
            if stop_event is not None and stop_event.is_set():
                break
            env.process(factory.generate_beams(beam_type_name, 1, arrival_interval=0))
    
    elif scheduling_mode == 2:
        # Mode 2: Fixed order (Type_A+, Type_A, Type_B, Type_C)
        for beam_type_name in ['Type_A+', 'Type_A', 'Type_B', 'Type_C']:
            if stop_event is not None and stop_event.is_set():
                break
            if beam_type_name in beam_counts:
                remaining = int(beam_counts[beam_type_name])
                while remaining > 0:
                    if stop_event is not None and stop_event.is_set():
                        break
                    current_batch = min(max(1, int(batch_size)), remaining)
                    env.process(factory.generate_beams(
                        beam_type_name,
                        current_batch,
                        arrival_interval=max(0.0, float(batch_interval))
                    ))
                    remaining -= current_batch
    
    elif scheduling_mode == 3:
        # Mode 3: Custom order with custom amounts
        if custom_sequence is None:
            custom_sequence = [
                ('Type_A', 5),
                ('Type_C', 3),
                ('Type_B', 2),
                ('Type_A+', 4)
            ]
        
        for beam_type_name, count in custom_sequence:
            if stop_event is not None and stop_event.is_set():
                break
            if beam_type_name in beam_types:
                env.process(factory.generate_beams(
                    beam_type_name,
                    count,
                    arrival_interval=0
                ))
    
    # Run simulation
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
    
    # Record total simulation time
    factory.total_simulation_time = env.now
    
    # Print results
    factory.print_results()

    if shared_state is not None:
        if fast_mode:
            for station_name in factory.station_sequence:
                station = factory.stations[station_name]
                shared_state[station_name] = {
                    "progress": 1.0 if (not stopped and factory.total_simulation_time > 0) else 0.0,
                    "queue": [beam.beam_type for beam in station.input_queue.items],
                    "beams_processed": int(station.stats.beams_processed),
                    "total_beams": total_beams,
                }

        status = "stopped" if stopped else "done"
        prev_meta = shared_state.get("_meta", {})
        shared_state["_meta"] = {
            "status": status,
            "total_beams": total_beams,
            "total_time": float(total_time_limit) if total_time_limit is not None else 0.0,
            "current_time": float(factory.total_simulation_time),
            "simulation_time": factory.total_simulation_time,
            "exit_times": list(prev_meta.get("exit_times", [])),
            "takt_times": list(prev_meta.get("takt_times", [])),
        }
    
    return factory

if __name__ == "__main__":
    # Run with Mode 2 (fixed order)
    factory = run_simulation(scheduling_mode=1)
