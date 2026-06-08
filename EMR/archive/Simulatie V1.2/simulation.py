import simpy
import random
from dataclasses import dataclass
from typing import Dict, List
from collections import defaultdict
import statistics

@dataclass
class BeamType:
    """Definition of a beam type with processing times per station"""
    name: str
    processing_times: Dict[str, float]  # station_name: processing_time

@dataclass
class StationStats:
    """Statistics for a workstation"""
    busy_time: float = 0.0
    waiting_times: List[float] = None
    beams_processed: int = 0
    
    def __post_init__(self):
        if self.waiting_times is None:
            self.waiting_times = []

class BeamStats:
    """Statistics for individual beams"""
    def __init__(self):
        self.start_time: float = 0.0
        self.end_time: float = 0.0
        self.station_waiting_times: Dict[str, float] = {}

class FactorySimulation:
    def __init__(self, env: simpy.Environment):
        self.env = env
        self.stations: Dict[str, simpy.Resource] = {}
        self.station_stats: Dict[str, StationStats] = defaultdict(StationStats)
        self.beam_stats: Dict[str, List[BeamStats]] = defaultdict(list)
        self.total_simulation_time: float = 0.0
        
    def add_station(self, station_name: str, capacity: int = 1):
        """Add a workstation with specified capacity"""
        self.stations[station_name] = simpy.Resource(self.env, capacity=capacity)
        self.station_stats[station_name] = StationStats()
        
    def process_beam(self, beam_id: int, beam_type: BeamType, station_sequence: List[str]):
        """Process a single beam through the factory"""
        stats = BeamStats()
        stats.start_time = self.env.now
        
        for station_name in station_sequence:
            if station_name not in beam_type.processing_times:
                continue
                
            processing_time = beam_type.processing_times[station_name]
            
            # Record waiting start time
            wait_start = self.env.now
            
            # Request the station
            with self.stations[station_name].request() as request:
                yield request
                
                # Record waiting time
                wait_time = self.env.now - wait_start
                self.station_stats[station_name].waiting_times.append(wait_time)
                stats.station_waiting_times[station_name] = wait_time
                
                # Process the beam
                process_start = self.env.now
                yield self.env.timeout(processing_time)
                
                # Update station statistics
                self.station_stats[station_name].busy_time += processing_time
                self.station_stats[station_name].beams_processed += 1
        
        stats.end_time = self.env.now
        self.beam_stats[beam_type.name].append(stats)
        
    def generate_beams(self, beam_type: BeamType, count: int, station_sequence: List[str], 
                      arrival_interval: float = 0.0):
        """Generate multiple beams of the same type"""
        for i in range(count):
            self.env.process(self.process_beam(i, beam_type, station_sequence))
            if arrival_interval > 0:
                yield self.env.timeout(arrival_interval)
    
    def get_station_occupation(self, station_name: str) -> float:
        """Calculate station occupation percentage"""
        if self.total_simulation_time == 0:
            return 0.0
        return (self.station_stats[station_name].busy_time / self.total_simulation_time) * 100
    
    def get_average_waiting_time(self, station_name: str) -> float:
        """Get average waiting time for a station"""
        waiting_times = self.station_stats[station_name].waiting_times
        return statistics.mean(waiting_times) if waiting_times else 0.0
    
    def get_average_production_time(self, beam_type_name: str) -> float:
        """Get average production time for a beam type"""
        stats = self.beam_stats[beam_type_name]
        if not stats:
            return 0.0
        production_times = [s.end_time - s.start_time for s in stats]
        return statistics.mean(production_times)
    
    def print_results(self):
        """Print simulation results"""
        print("\n" + "="*60)
        print("FACTORY SIMULATION RESULTS")
        print("="*60)
        print(f"\nTotal Simulation Time: {self.total_simulation_time:.2f} minutes")
        
        print("\n" + "-"*60)
        print("STATION STATISTICS")
        print("-"*60)
        station_order = ['Unload&weigh', 'Initial De-Fab', 'Probe', 'Sampling', 'Grinding', 'Shot-Blasting']
        for station_name in station_order:
            if station_name not in self.stations:
                continue
            occupation = self.get_station_occupation(station_name)
            avg_waiting = self.get_average_waiting_time(station_name)
            beams_processed = self.station_stats[station_name].beams_processed
            
            print(f"\nStation: {station_name}")
            print(f"  Occupation: {occupation:.2f}%")
            print(f"  Average Waiting Time: {avg_waiting:.2f} minutes")
            print(f"  Beams Processed: {beams_processed}")
        
        print("\n" + "-"*60)
        print("BEAM TYPE STATISTICS")
        print("-"*60)
        for beam_type_name in ['Type_A+', 'Type_A', 'Type_B', 'Type_C']:
            if beam_type_name not in self.beam_stats:
                continue
            avg_production = self.get_average_production_time(beam_type_name)
            count = len(self.beam_stats[beam_type_name])
            
            print(f"\nBeam Type: {beam_type_name}")
            print(f"  Count Produced: {count}")
            print(f"  Average Production Time: {avg_production:.2f} minutes")


# Example usage
def run_simulation(scheduling_mode=2, custom_sequence=None):
    """
    scheduling_mode: 
        1 = Random order
        2 = Fixed order (A+, A, B, C) 
        3 = Custom order with custom amounts
    
    custom_sequence: For mode 3, pass a list of tuples like:
        [('Type_A+', 5), ('Type_C', 3), ('Type_B', 2), ('Type_A', 4)]
        This means: 5 A+, then 3 C, then 2 B, then 4 A
    """
    # Define beam types with processing times per station (in minutes)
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
            'Unload&weigh': 7.0,
            'Initial De-Fab': 180.0,
            'Probe': 25.0,
            'Sampling': 10.0,
            'Grinding': 240.0,
            'Shot-Blasting': 100.0
        })
    }
    
    # Station sequence (in minutes)
    station_sequence = ['Unload&weigh', 'Initial De-Fab', 'Probe', 'Sampling', 'Grinding', 'Shot-Blasting']
    
    # Configuration
    station_capacity = 1  # Capacity per station (adjustable)
    beam_counts = {
        'Type_A+': 10,
        'Type_A': 10,
        'Type_B': 10,
        'Type_C': 10
    }
    
    # Create simulation environment
    env = simpy.Environment()
    factory = FactorySimulation(env)
    
    # Add stations with capacity
    for station in station_sequence:
        factory.add_station(station, capacity=station_capacity)
    
    # Generate beams based on scheduling mode
    if scheduling_mode == 1:
        # Mode 1: Completely random order
        beam_list = []
        for beam_type_name, count in beam_counts.items():
            for i in range(count):
                beam_list.append(beam_type_name)
        
        random.shuffle(beam_list)
        
        beam_id = 0
        for beam_type_name in beam_list:
            env.process(factory.process_beam(
                beam_id,
                beam_types[beam_type_name],
                station_sequence
            ))
            beam_id += 1
    
    elif scheduling_mode == 2:
        # Mode 2: Fixed order (A+, A, B, C)
        for beam_type_name in ['Type_A+', 'Type_A', 'Type_B', 'Type_C']:
            if beam_type_name in beam_counts:
                env.process(factory.generate_beams(
                    beam_types[beam_type_name],
                    beam_counts[beam_type_name],
                    station_sequence,
                    arrival_interval=0
                ))
    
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
            if beam_type_name in beam_types:
                env.process(factory.generate_beams(
                    beam_types[beam_type_name],
                    count,
                    station_sequence,
                    arrival_interval=0
                ))
    
    # Run simulation
    env.run()
    
    # Record total simulation time
    factory.total_simulation_time = env.now
    
    # Print results
    factory.print_results()
    
    return factory

if __name__ == "__main__":
    # Choose your scheduling mode:
    
    # Mode 1: Completely random order
    # factory = run_simulation(scheduling_mode=1)
    
    # Mode 2: Fixed order (A+, A, B, C) - default
    factory = run_simulation(scheduling_mode=1)
    
    # Mode 3: Custom order with custom amounts
    # Specify beams as: [('Type_A', 5), ('Type_C', 3), ('Type_B', 2), ('Type_A+', 4)]
    # factory = run_simulation(scheduling_mode=3, custom_sequence=[
    #     ('Type_A', 5),
    #     ('Type_C', 3),
    #     ('Type_B', 2),
    #     ('Type_A+', 4)
    # ])