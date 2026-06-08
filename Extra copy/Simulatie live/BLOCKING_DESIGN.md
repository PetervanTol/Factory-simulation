# Factory Simulation with Blocking & Finite Queues

## Overview

This design implements a factory simulation where beams flow through stations with:
- **Finite queue capacity** (5 beams max per station)
- **Blocking behavior** (a station cannot release a beam if the next station's queue is full)
- **Natural backpressure** (blocking propagates upstream)

## Key Design Principles

### 1. **Finite Queues (NOT Infinite Resources)**

**Problem with original design:**
```python
# OLD: Infinite queue via simpy.Resource
self.stations[name] = simpy.Resource(env, capacity=1)
```
- `simpy.Resource` has infinite queue capacity
- Beams accumulate infinitely waiting for the server
- No blocking behavior

**New design:**
```python
# NEW: Finite queue via simpy.Store
self.input_queue = simpy.Store(env, capacity=5)
```
- Each station has explicit queue capacity limit
- If queue is full, incoming beams WAIT
- Creates natural bottleneck effects

### 2. **Blocking Mechanism**

When a station finishes processing, it must check if the **next station has queue space** before releasing the beam:

```python
def _send_to_next_station(self, beam):
    """Blocking send: wait until next station has space"""
    while len(self.next_station.input_queue.items) >= self.next_station.queue_capacity:
        yield self.env.timeout(0.1)  # Poll every 0.1 minutes
    
    yield self.next_station.input_queue.put(beam)
```

**This creates:**
- Station X finishes a beam but next station's queue is FULL
- Station X **cannot** process new beams (it's blocked)
- This **blocks upstream** stations too
- Naturally models real factory constraints

### 3. **Architecture**

```
[Generator] --beams--> [First Station] --beams--> [Middle Stations] --beams--> [Last Station]
                      (queue: 5)                  (queue: 5)                    (queue: 5)
                      (processing)                (processing)                  (processing)
```

Each station:
1. Gets a beam from its input queue
2. Records waiting time
3. Processes the beam
4. **BLOCKS until next station has space**
5. Sends beam to next station
6. Loop

### 4. **Station Class Structure**

```python
class Station:
    def __init__(self, env, name, processing_time_func, next_station, queue_capacity=5):
        self.input_queue = simpy.Store(env, capacity=5)  # Finite queue!
        self.env.process(self._process_beams())  # Start processing loop
    
    def _process_beams(self):
        while True:
            beam = yield self.input_queue.get()  # Wait for beam
            # Process...
            yield self.env.process(self._send_to_next_station(beam))  # Block until space
```

## Blocking Example

Assume you have: **Unload → Initial De-Fab → Grinding → Shot-Blasting**

- **Scenario:** Initial De-Fab is slow, Grinding is fast
- **Result:** Grinding's queue fills up
- **Effect:** Initial De-Fab can't send beams → BLOCKS
- **Propagation:** Unload can't send to Initial De-Fab → BLOCKS too
- **Data:** You see large "Blocked Time" values for upstream stations

### Example Output Interpretation

```
Unload&weigh
  Blocked Time: 1960 minutes  ← Heavy blocking! Waiting for downstream
  Max Queue Length: 5         ← Queue is always full

Initial De-Fab
  Blocked Time: 5 minutes     ← Minimal blocking
  Occupation: 54%             ← Not the bottleneck

Grinding
  Blocked Time: 0 minutes     ← No blocking! THIS IS THE BOTTLENECK
  Occupation: 96%             ← Nearly 100% busy
  
Shot-Blasting
  Blocked Time: 0 minutes     ← Last station, can't be blocked
```

## Usage Examples

### Mode 1: Random Beam Order
```python
factory = run_simulation(scheduling_mode=1)
```
Beams arrive in random order, testing system resilience.

### Mode 2: Fixed Batch Order (Default)
```python
factory = run_simulation(scheduling_mode=2)
```
All Type_A+ beams first, then Type_A, then Type_B, then Type_C.

### Mode 3: Custom Order with Custom Amounts
```python
factory = run_simulation(scheduling_mode=3, custom_sequence=[
    ('Type_A', 5),    # 5 A beams
    ('Type_C', 3),    # 3 C beams  
    ('Type_B', 2),    # 2 B beams
    ('Type_A+', 4)    # 4 A+ beams
])
```

## Performance Metrics Explained

| Metric | What It Means |
|--------|---------------|
| **Blocked Time** | Minutes station could not process due to downstream queue being full |
| **Max Queue Length** | Highest number of beams queued at this station (max 5) |
| **Avg Queue Wait Time** | Average minutes a beam waits in this station's queue |
| **Occupation** | Percentage of time the station's server is busy |

## Advantages of This Design

✅ **Realistic:** Captures real manufacturing blocking  
✅ **Modular:** Easy to add new stations  
✅ **Compatible:** Works with existing beam flow model  
✅ **Debuggable:** Clear statistics show where bottlenecks are  
✅ **Scalable:** Can handle multiple beam types and complex routes  

## Next Steps

1. **Adjust queue capacity** to see impact:
   ```python
   factory.add_station("Grinding", processing_func, queue_capacity=10)
   ```

2. **Measure throughput** to find optimal queue sizes

3. **Try different beam sequences** to minimize blocking

4. **Compare with old model** to see difference finite queues make

## Common Questions

**Q: What if a beam is rejected from a queue?**  
A: It doesn't happen - the sender BLOCKS and waits.

**Q: Why polling (0.1 min intervals)?**  
A: Simple and efficient for manufacturing simulations. Can be tuned if needed.

**Q: Can I have different queue capacities per station?**  
A: Yes! Pass `queue_capacity=X` to `add_station()` for each station.

**Q: Does blocking slow down the simulation?**  
A: Not noticeably. The 0.1 min polling is negligible compared to processing times.
