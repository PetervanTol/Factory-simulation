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
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Callable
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
    on_exit_callback: Optional[Callable[[], object]] = None
    last_queue_enter_time: Optional[float] = None
    total_wait_time: float = 0.0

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
                 num_servers: int = 1):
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
        
        # Finite input queue - THIS IS KEY: Store with capacity, not infinite Resource
        self.input_queue = simpy.Store(env, capacity=queue_capacity)
        
        # Servers: Resource for parallel processing (1 or more servers)
        self.servers = simpy.Resource(env, capacity=num_servers)
        
        # Statistics
        self.stats = StationStats()
        
        # Start the processing loops (one per server)
        for _ in range(num_servers):
            env.process(self._process_beams())
    
    def _process_beams(self):
        """
        Main processing loop:
        1. Wait for a beam in the input queue
        2. Process the beam (takes processing_time)
        3. Try to send to next station (BLOCKS if next station's queue is full)
        4. Repeat
        """
        while True:
            # Step 1: Get a beam from the input queue
            # This yields until a beam is available
            beam = yield self.input_queue.get()
            
            # Record time spent waiting in this station's queue
            wait_time = 0.0
            if beam.last_queue_enter_time is not None:
                wait_time = self.env.now - beam.last_queue_enter_time
            self.stats.waiting_times.append(wait_time)
            beam.total_wait_time += wait_time
            # NOTE: max_queue_length is now measured in put_beam() where it's correct
            

            
            # Request a server (if multiple servers, multiple beams can process simultaneously)
            with self.servers.request() as server_request:
                yield server_request
                
                # Step 2: Process the beam on this server
                processing_duration = self.processing_time_func(beam.beam_type)
                yield self.env.timeout(processing_duration)
                
                # Update statistics
                self.stats.busy_time += processing_duration
                self.stats.beams_processed += 1
            
            # Step 3: BLOCKING BEHAVIOR
            # Before releasing this beam, check if next station has queue space
            # If the next station's queue is full, this station BLOCKS
            if self.next_station is not None:
                # This is a generator that yields while waiting for space
                yield self.env.process(self._send_to_next_station(beam))
            else:
                # If no next station (last in chain), beam exits the factory
                beam.completion_time = self.env.now
                if beam.on_exit_callback is not None:
                    yield beam.on_exit_callback()
    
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
            # Next station's queue is full - we are BLOCKED
            yield self.env.timeout(0.1)  # Check again after 0.1 time units
            self.stats.blocked_time += 0.1
        
        # Now we have space in next station's queue, send the beam
        # put_beam() is now a generator, so wrap it in env.process()
        yield self.env.process(self.next_station.put_beam(beam))
    
    def put_beam(self, beam: Beam):
        """
        Add a beam to this station's input queue.
        Yields until beam is added (if queue is full, caller blocks).
        
        TIMING FIX: Measure queue length AFTER put() completes, not after get().
        At this event moment, the beam is now in the queue, so we capture the
        peak queue occupancy. Measuring after get() gives us the minimum instead.
        """
        beam.last_queue_enter_time = self.env.now
        yield self.input_queue.put(beam)
        
        # Now the beam is in the queue - measure peak occupancy at this event
        queue_length = len(self.input_queue.items)
        self.stats.max_queue_length = max(
            self.stats.max_queue_length,
            queue_length
        )
    
    def get_queue_length(self) -> int:
        """Current number of beams in input queue"""
        return len(self.input_queue.items)
    
    def get_average_waiting_time(self) -> float:
        """Average time beams wait in this station's queue"""
        if not self.stats.waiting_times:
            return 0.0
        return statistics.mean(self.stats.waiting_times)
    
    def get_current_queue_length(self) -> int:
        """Current number of beams waiting in the input queue"""
        return len(self.input_queue.items)
    
    def get_current_wip(self) -> int:
        """
        Current station WIP (Work In Progress):
        = beams in queue + beams being processed by servers
        (does NOT include beams blocked on output to next station)
        """
        queue_length = len(self.input_queue.items)
        # SimPy Resource.count = number of resources in use
        servers_busy = self.servers.count
        return queue_length + servers_busy

class FactorySimulation:
    """
    Factory simulation using linked Station objects.
    
    Stations are added in sequence and automatically linked.
    Beams flow from the first station through to the last.
    """
    
    def __init__(self, env: simpy.Environment, scheduling_mode: int = 2):
        self.env = env
        self.scheduling_mode = scheduling_mode
        self.run_time_limited: bool = False
        self.time_limit_minutes: Optional[float] = None
        self.max_beams_in_factory: Optional[int] = None
        self.wip_slots: Optional[simpy.Container] = None
        self.stations: Dict[str, Station] = {}  # name -> Station object
        self.station_sequence: List[str] = []    # Ordered list of station names
        self.beam_stats: Dict[str, List[Beam]] = defaultdict(list)
        self.total_simulation_time: float = 0.0

    def _release_wip_slot(self):
        """Release one WIP slot when a beam leaves the factory."""
        if self.wip_slots is None:
            return self.env.timeout(0)
        return self.wip_slots.put(1)
    
    def arrival_process(self, beam_sequence: List[str], arrival_interval: float):
        """
        Central arrival controller for global, deterministic beam arrivals.
        
        This is the FIX for the arrival_interval bug:
        - Previously, multiple env.process(generate_beams()) calls ran in parallel
        - Each had its own internal interval logic, causing arrivals to NOT be spaced correctly
        - Now: ONE process controls ALL arrivals with a SINGLE global interval
        - Scheduling modes only affect the ORDER of the beam_sequence, not timing
        
        The process guarantees:
        1. Beams arrive in the exact order specified by beam_sequence
        2. Arrival interval applies uniformly between ALL beams
        3. CONWIP (WIP limit) is still enforced via wip_slots
        4. First station queue capacity is still respected (no queue overflow)
        
        Args:
            beam_sequence: Flat list of beam type names in arrival order
            arrival_interval: Minutes between successive beam arrivals
        """
        first_station = self.stations[self.station_sequence[0]]
        
        for beam_idx, beam_type_name in enumerate(beam_sequence):
            # Wait for space in first station's finite queue
            while len(first_station.input_queue.items) >= first_station.queue_capacity:
                yield self.env.timeout(0.1)  # Poll every 0.1 time units
            
            # Enforce global WIP limit (CONWIP): wait for a free slot
            if self.wip_slots is not None:
                yield self.wip_slots.get(1)
            
            # Create the beam with exit callback to release WIP slot
            beam = Beam(
                beam_id=beam_idx,
                beam_type=beam_type_name,
                creation_time=self.env.now,
                on_exit_callback=self._release_wip_slot
            )
            
            # Ingest the beam into the factory (add to first station's queue)
            yield self.env.process(self.ingest_beam(beam))
            
            # Wait before next arrival (skip delay after last beam)
            if arrival_interval > 0 and beam_idx < len(beam_sequence) - 1:
                yield self.env.timeout(arrival_interval)
        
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
            num_servers=num_servers  # Pass the number of servers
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
        # put_beam() is now a generator (due to queue length measurement),
        # so wrap it in env.process() to make it a valid SimPy event
        yield self.env.process(first_station.put_beam(beam))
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
        first_station = self.stations[self.station_sequence[0]]

        for i in range(count):
            # Only generate a beam when Unload&weigh queue has space.
            # This enforces: no new beam is created while the first queue is full.
            while len(first_station.input_queue.items) >= first_station.queue_capacity:
                yield self.env.timeout(0.1)

            # Enforce global WIP limit (max beams simultaneously in factory)
            if self.wip_slots is not None:
                yield self.wip_slots.get(1)

            beam = Beam(
                beam_id=i,
                beam_type=beam_type_name,
                creation_time=self.env.now,
                on_exit_callback=self._release_wip_slot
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
        total_beams_produced = sum(
            1
            for beams in self.beam_stats.values()
            for beam in beams
            if beam.completion_time is not None
        )
        
        print("\n" + "="*70)
        print("FACTORY SIMULATION RESULTS (With Blocking & Finite Queues)")
        print("="*70)
        print(f"\nScheduling Mode: {self.scheduling_mode} ({mode_name})")
        if self.run_time_limited:
            print(f"Run Type: Time-limited ({self.time_limit_minutes:.2f} minutes)")
        else:
            print("Run Type: Until all events complete")
        if self.max_beams_in_factory is not None:
            print(f"Max Beams In Factory (WIP): {self.max_beams_in_factory}")
        else:
            print("Max Beams In Factory (WIP): Unlimited")
        print(f"Total Simulation Time: {self.total_simulation_time:.2f} minutes")
        print(f"Total Beams Produced: {total_beams_produced}")
        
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
            
            # Calculate averages for completed beams
            production_times = [
                b.completion_time - b.creation_time 
                for b in beams 
                if b.completion_time is not None
            ]
            wait_times = [
                b.total_wait_time
                for b in beams
                if b.completion_time is not None
            ]
            completed_count = len(production_times)
            avg_production_time = statistics.mean(production_times) if production_times else 0.0
            avg_wait_time = statistics.mean(wait_times) if wait_times else 0.0
            
            print(f"\n{beam_type_name}")
            print(f"  Count Produced: {completed_count}")
            print(f"  Average Wait Time: {avg_wait_time:.2f} minutes")
            print(f"  Average Production Time: {avg_production_time:.2f} minutes")


def run_simulation(
    scheduling_mode=2,
    custom_sequence=None,
    run_time_limited: bool = True,
    time_limit_minutes: float = 2400.0,
    arrival_interval_minutes: float = 0.0,
    max_beams_in_factory: Optional[int] = 50,
):
    """
    Run the factory simulation with different scheduling modes.
    
    Args:
        scheduling_mode: 1 = random, 2 = fixed (A+, A, B, C), 3 = custom
        custom_sequence: For mode 3, list of (beam_type, count) tuples
        run_time_limited: If True, stop simulation after time_limit_minutes
        time_limit_minutes: Max simulation time when run_time_limited is True
        arrival_interval_minutes: Time between beam arrivals
        max_beams_in_factory: Max number of beams simultaneously in factory
    """
    
    # Define beam types with processing times per station
    beam_types = {
        'Type_A+': BeamType('Type_A+', {
            'Unload&weigh': 5.0,
            'Initial De-Fab': 0.0,
            'Probe': 15.0,
            'Sampling': 10.0,
            'Grinding': 0.0,
            'Shot-Blasting': 100.0
        }),
        'Type_A': BeamType('Type_A', {
            'Unload&weigh': 5.0,
            'Initial De-Fab': 30.0,
            'Probe': 15.0,
            'Sampling': 10.0,
            'Grinding': 60.0,
            'Shot-Blasting': 100.0
        }),
        'Type_B': BeamType('Type_B', {
            'Unload&weigh': 7.0,
            'Initial De-Fab': 60.0,
            'Probe': 25.0,
            'Sampling': 10.0,
            'Grinding': 180.0,
            'Shot-Blasting': 100.0
        }),
        'Type_C': BeamType('Type_C', {
            'Unload&weigh': 10.0,
            'Initial De-Fab': 180.0,
            'Probe': 25.0,
            'Sampling': 10.0,
            'Grinding': 240.0,
            'Shot-Blasting': 100.0,
        })
    }
    
    # Station sequence
    station_names = ['Unload&weigh', 'Initial De-Fab', 'Probe', 'Sampling', 'Grinding', 'Shot-Blasting']
    
    # Beam counts for each type
    beam_counts = {
        'Type_A+': 100,
        'Type_A': 100,
        'Type_B': 100,
        'Type_C': 100
    }
    
    # Create simulation environment
    env = simpy.Environment()
    factory = FactorySimulation(env, scheduling_mode=scheduling_mode)
    factory.run_time_limited = run_time_limited
    factory.time_limit_minutes = time_limit_minutes if run_time_limited else None
    factory.max_beams_in_factory = max_beams_in_factory
    if max_beams_in_factory is not None:
        factory.wip_slots = simpy.Container(
            env,
            capacity=max_beams_in_factory,
            init=max_beams_in_factory,
        )
    
    # Number of parallel servers per station (change these to have multiple servers)
    servers_per_station = {
        'Unload&weigh': 1,
        'Initial De-Fab': 1,
        'Probe': 1,
        'Sampling': 1,
        'Grinding': 1,  # Change to 2 or more to add parallel machines
        'Shot-Blasting': 1
    }
    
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
            queue_capacity=5,
            num_servers=servers_per_station.get(station_name, 1)
        )
    
    # Build flat beam sequence based on scheduling mode
    # This determines the ORDER of arrivals, but arrival_interval controls TIMING
    if scheduling_mode == 1:
        # Mode 1: Completely random order - shuffle all beams together
        beam_sequence = []
        for beam_type_name, count in beam_counts.items():
            beam_sequence.extend([beam_type_name] * count)
        random.shuffle(beam_sequence)
    
    elif scheduling_mode == 2:
        # Mode 2: Fixed batch order - process by type in alphabetical order (A+, A, B, C)
        beam_sequence = []
        for beam_type_name in ['Type_A+', 'Type_A', 'Type_B', 'Type_C']:
            if beam_type_name in beam_counts:
                beam_sequence.extend([beam_type_name] * beam_counts[beam_type_name])
    
    elif scheduling_mode == 3:
        # Mode 3: Custom order - use custom_sequence list
        if custom_sequence is None:
            custom_sequence = [
                ('Type_A', 5),
                ('Type_C', 3),
                ('Type_B', 2),
                ('Type_A+', 4)
            ]
        
        beam_sequence = []
        for beam_type_name, count in custom_sequence:
            if beam_type_name in beam_types:
                beam_sequence.extend([beam_type_name] * count)
    
    # Start the single central arrival process
    # This replaces all the old env.process(factory.generate_beams(...)) calls
    # Now arrival_interval applies uniformly to ALL beams globally
    env.process(factory.arrival_process(beam_sequence, arrival_interval_minutes))
    
    # Run simulation
    if run_time_limited:
        env.run(until=time_limit_minutes)
    else:
        env.run()
    
    # Record total simulation time
    factory.total_simulation_time = env.now
    
    # Print results
    factory.print_results()
    
    return factory

if __name__ == "__main__":
    # Quick config for local runs
    SCHEDULING_MODE = 1
    RUN_TIME_LIMITED = True
    TIME_LIMIT_MINUTES = 2400.0
    ARRIVAL_INTERVAL_MINUTES = 100  # Beams now arrive every 100 minutes globally
    MAX_BEAMS_IN_FACTORY = 20

    # If RUN_TIME_LIMITED is True, simulation stops at TIME_LIMIT_MINUTES.
    # If RUN_TIME_LIMITED is False, simulation runs until all beams are completed.
    factory = run_simulation(
        scheduling_mode=SCHEDULING_MODE,
        run_time_limited=RUN_TIME_LIMITED,
        time_limit_minutes=TIME_LIMIT_MINUTES,
        arrival_interval_minutes=ARRIVAL_INTERVAL_MINUTES,
        max_beams_in_factory=MAX_BEAMS_IN_FACTORY,
    )
