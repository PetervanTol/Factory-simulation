# Factory Simulation with Blocking Queues - Complete Guide

## 📋 Quick Start

1. **Run the main simulation:**
   ```bash
   python simulation_blocked.py
   ```

2. **See blocking in action:**
   ```bash
   python demo_blocking.py
   ```

3. **Read the design:**
   - [BLOCKING_DESIGN.md](BLOCKING_DESIGN.md) - How it works
   - [README_BLOCKING.md](README_BLOCKING.md) - Usage guide
   - [RECIPES.md](RECIPES.md) - Code examples

## 🎯 What You Get

✅ **Finite queues** - Max 5 beams per station (realistic)  
✅ **Blocking behavior** - Upstream stations wait when downstream is full  
✅ **Natural backpressure** - Bottlenecks automatically identified  
✅ **Three scheduling modes** - Random, fixed, or custom beam sequences  
✅ **Detailed statistics** - Occupation, waiting time, blocking time, queue depth  

## 📁 Files

| File | Purpose |
|------|---------|
| `simulation_blocked.py` | **MAIN FILE** - Use this for your factory |
| `demo_blocking.py` | Interactive demo showing blocking behavior |
| `BLOCKING_DESIGN.md` | Technical design document |
| `README_BLOCKING.md` | How to use and modify |
| `RECIPES.md` | 11 code examples for common tasks |
| `simulation.py` | Original version (for reference) |

## 🔧 Customize Your Factory

### Change Queue Capacity
```python
factory.add_station("Station", func, queue_capacity=10)  # Instead of 5
```

### Add Custom Beam Types
```python
'MyType': BeamType('MyType', {
    'Station1': 5.0,
    'Station2': 10.0,
    # ...
})
```

### Use Custom Beam Sequence
```python
factory = run_simulation(scheduling_mode=3, custom_sequence=[
    ('Type_A', 10),
    ('Type_B', 5),
    ('Type_C', 15)
])
```

See [RECIPES.md](RECIPES.md) for more!

## 📊 Understanding the Results

When you run the simulation, you'll see:

```
STATION STATISTICS (in factory sequence)
-----------------------------------------
Station Name
  Queue Capacity: 5
  Beams Processed: 40
  Occupation: 96.48%         ← % of time busy
  Avg Queue Wait: 1.88 min   ← Queue delays
  Max Queue Length: 4        ← Peak congestion
  Blocked Time: 0.00 min     ← Waiting for next station
```

### What shows you the bottleneck?
- **High Occupation %** (90%+) = This station is busy
- **Zero Blocked Time** = This station is not waiting on anyone downstream
- **Together = THIS IS YOUR BOTTLENECK**

### What shows upstream problems?
- **High Blocked Time** = Waiting for something slower downstream
- **Max Queue at Capacity (5)** = Queue was always full
- **High Avg Queue Wait** = Beams pile up here

## 🚀 Typical Workflow

1. **Run baseline scenario:**
   ```bash
   python simulation_blocked.py  # Uses Mode 2 (fixed batches)
   ```

2. **Identify bottleneck** from the output

3. **Test improvements:**
   - Increase bottleneck processing speed (decrease processing time)
   - Increase bottleneck queue capacity
   - Try different beam sequences (Mode 3)

4. **Compare results** - Did it improve?

5. **Optimize** - Focus on the new bottleneck

## 💡 Key Insights

**Insight 1: Blocking is Realistic**
- Real factories have limited buffer space
- When downstream is full, upstream stops
- This model captures that!

**Insight 2: Identify True Constraints**
```
High Occupation % + Zero Blocked Time = BOTTLENECK
```
Improve this station = biggest gains

**Insight 3: Queue Depth Matters**
- Too small (1-2): Upstream starves
- Just right (3-5): Good flow
- Too large: Hides problems

**Insight 4: Different Beam Sequences = Different Results**
- Mode 1 (random) shows chaos
- Mode 2 (batches) shows batching efficiency
- Mode 3 (custom) lets you optimize

## 🔬 Experiments to Try

### Experiment 1: Find Optimal Queue Size
```python
# Try different queue capacities
for queue_size in [1, 3, 5, 10, 20]:
    factory.add_station("Grinding", func, queue_capacity=queue_size)
    # Compare total times
```

### Experiment 2: Faster Vs. Slower Arrivals
```python
# Slow arrivals (no congestion)
factory.generate_beams('Type_A', 10, arrival_interval=100)

# Fast arrivals (high congestion)
factory.generate_beams('Type_A', 10, arrival_interval=1)

# Which reveals bottlenecks better?
```

### Experiment 3: Parallel Machines
Add a second grinding machine:
```python
# Note: Requires Station code modification
# See RECIPES.md #8 for approach
```

## 🐛 Troubleshooting

**Q: Blocked time shows 0.0 everywhere?**
A: Beams arrive too slowly. Make arrivals faster or add more beams.

**Q: Simulation never ends?**
A: Check if station processing times are reasonable (should be < 1000 min).

**Q: Want different results?**
A: Try different `scheduling_mode` (1=random, 2=batch, 3=custom).

**Q: Want to modify queue size per station?**
A: Pass `queue_capacity=X` to each `add_station()` call.

## 📞 Next Steps

1. **Validate** your processing times
2. **Run** the simulation with your data
3. **Identify** the bottleneck
4. **Optimize** that station
5. **Re-run** to confirm improvement

See [README_BLOCKING.md](README_BLOCKING.md) for detailed usage guide.  
See [RECIPES.md](RECIPES.md) for code examples.

---

**Happy simulating! 🏭**
