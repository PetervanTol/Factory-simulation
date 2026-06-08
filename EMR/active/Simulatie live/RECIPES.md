# Code Recipes - Common Modifications

Quick copy-paste solutions for common tasks.

## 1. Change Queue Capacity

Default is 5 beams per station. Make it larger:

```python
# In run_simulation():
for station_name in station_names:
    factory.add_station(
        station_name, 
        make_processing_func(station_name), 
        queue_capacity=10  # ← Change this
    )
```

Or different per station:

```python
factory.add_station("Grinding", grind_func, queue_capacity=3)   # Tight
factory.add_station("Initial De-Fab", defab_func, queue_capacity=10) # Loose
```

## 2. Vary Arrival Rates

Beams arrive at different rates:

```python
# Fast arrivals (every 2 minutes)
env.process(factory.generate_beams('Type_A', 5, arrival_interval=2.0))

# Slow arrivals (every 10 minutes)
env.process(factory.generate_beams('Type_B', 5, arrival_interval=10.0))

# All at once (arrival_interval=0)
env.process(factory.generate_beams('Type_C', 5, arrival_interval=0))
```

## 3. Create Different Beam Types

Edit the `beam_types` dictionary:

```python
beam_types = {
    'Premium': BeamType('Premium', {
        'Unload&weigh': 3.0,
        'Initial De-Fab': 20.0,
        'Probe': 25.0,      # More testing
        'Sampling': 15.0,
        'Grinding': 120.0,  # Extra grinding
        'Shot-Blasting': 150.0
    }),
    'Standard': BeamType('Standard', {
        'Unload&weigh': 5.0,
        'Initial De-Fab': 30.0,
        'Probe': 15.0,
        'Sampling': 10.0,
        'Grinding': 60.0,
        'Shot-Blasting': 100.0
    }),
    'Economy': BeamType('Economy', {
        'Unload&weigh': 5.0,
        'Initial De-Fab': 0,       # Skip step
        'Probe': 0,                # Skip step
        'Sampling': 5.0,
        'Grinding': 30.0,          # Less grinding
        'Shot-Blasting': 50.0
    })
}
```

Then add to beam_counts:

```python
beam_counts = {
    'Premium': 5,
    'Standard': 10,
    'Economy': 15
}
```

## 4. Add More Stations

Insert a new station in the sequence:

```python
station_names = [
    'Unload&weigh', 
    'Quality_Check_1',      # NEW STATION
    'Initial De-Fab', 
    'Probe', 
    'Sampling', 
    'Grinding', 
    'Quality_Check_2',      # NEW STATION
    'Shot-Blasting'
]

# Add processing times to all beam types:
beam_types['Type_A'].processing_times['Quality_Check_1'] = 5.0
beam_types['Type_A'].processing_times['Quality_Check_2'] = 3.0
# ... repeat for all types
```

## 5. Monitor Station Queue Depth During Run

Modify the statistical tracking:

```python
# Add to Station class:
def _process_beams(self):
    while True:
        beam = yield self.input_queue.get()
        
        # NEW: Log queue depth
        queue_depth = len(self.input_queue.items)
        print(f"[{self.env.now:.1f}] {self.name}: Queue depth = {queue_depth}")
        
        # ... rest of processing
```

Run and watch output in real-time:
```
[0.0] Initial De-Fab: Queue depth = 4
[0.0] Initial De-Fab: Queue depth = 3
[5.2] Probe: Queue depth = 5
[5.3] Probe: Queue depth = 4
```

## 6. Experiment with Polling Interval

The blocking check polls every 0.1 minutes. Tune it:

```python
# In Station._send_to_next_station():
while len(self.next_station.input_queue.items) >= self.next_station.queue_capacity:
    yield self.env.timeout(0.05)  # Check more frequently
    self.stats.blocked_time += 0.05
```

Tradeoffs:
- **Smaller (0.01):** More accurate blocking, slight simulation overhead
- **Larger (1.0):** Faster simulation, less blocking detail

## 7. Variable Processing Times

Make processing time depend on beam type:

```python
# Define different functions per station
def unload_processing(beam_type: str) -> float:
    times = {
        'Type_A+': 3.0,
        'Type_A': 5.0,
        'Type_B': 7.0,
        'Type_C': 8.0,
    }
    return times.get(beam_type, 5.0)

# Use it:
factory.add_station('Unload&weigh', unload_processing, queue_capacity=5)
```

## 8. Add Parallel Stations (Multiple Servers)

Interesting: You could have multiple Grinding stations. Add option to Station:

```python
# Example: 2 grinding machines
# (This would require modifying Station class to support capacity > 1)

class ParallelStation(Station):
    def __init__(self, env, name, processing_func, next_station, 
                 queue_capacity=5, num_servers=1):  # NEW PARAM
        super().__init__(env, name, processing_func, next_station, queue_capacity)
        self.num_servers = num_servers
        self.server_available = simpy.Resource(env, capacity=num_servers)
        # Would need more changes...
```

## 9. Find the Bottleneck Automatically

Add this after simulation:

```python
def find_bottleneck(factory):
    """Find the station with highest occupation"""
    bottlenecks = []
    for station_name in factory.station_sequence:
        station = factory.stations[station_name]
        occupation = factory.get_station_occupation(station_name)
        blocked = station.stats.blocked_time
        bottlenecks.append((occupation, station_name, blocked))
    
    bottlenecks.sort(reverse=True)
    
    print("\nBOTTLENECK ANALYSIS:")
    for occupation, name, blocked in bottlenecks[:3]:
        print(f"  {name}: {occupation:.1f}% occupation, {blocked:.1f} min blocked")
    
    return bottlenecks[0][1]  # Return name of worst station
```

Use it:

```python
factory = run_simulation(scheduling_mode=2)
worst_station = find_bottleneck(factory)
print(f"\n*** Focus improvement efforts on: {worst_station} ***")
```

## 10. Export Results to CSV

```python
import csv

def export_results(factory, filename='results.csv'):
    """Save detailed results to CSV"""
    with open(filename, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Station', 'Occupation%', 'Avg_Wait', 'Blocked_Min', 'Max_Queue'])
        
        for station_name in factory.station_sequence:
            station = factory.stations[station_name]
            occupation = factory.get_station_occupation(station_name)
            avg_wait = station.get_average_waiting_time()
            
            writer.writerow([
                station_name,
                f'{occupation:.2f}',
                f'{avg_wait:.2f}',
                f'{station.stats.blocked_time:.2f}',
                f'{station.stats.max_queue_length}'
            ])
    
    print(f"Results saved to {filename}")

# Use it:
factory = run_simulation(scheduling_mode=2)
export_results(factory)
# Open results.csv in Excel!
```

## 11. Run Multiple Scenarios and Compare

```python
def compare_scenarios():
    """Compare different strategies"""
    scenarios = [
        ("Random", 1, None),
        ("Fixed Batch", 2, None),
        ("Custom A-Heavy", 3, [('Type_A', 25), ('Type_B', 5), ('Type_C', 5), ('Type_A+', 5)]),
        ("Custom C-Heavy", 3, [('Type_C', 20), ('Type_B', 10), ('Type_A', 5), ('Type_A+', 5)]),
    ]
    
    results = {}
    
    for scenario_name, mode, sequence in scenarios:
        if mode == 3:
            factory = run_simulation(scheduling_mode=mode, custom_sequence=sequence)
        else:
            factory = run_simulation(scheduling_mode=mode)
        
        # Store total time
        results[scenario_name] = factory.total_simulation_time
    
    print("\nSCENARIO COMPARISON:")
    for name, time in sorted(results.items(), key=lambda x: x[1]):
        print(f"  {name}: {time:.0f} minutes")

compare_scenarios()
```

---

Pick a recipe, modify to your needs, and experiment! 🚀
