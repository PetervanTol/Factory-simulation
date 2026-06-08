# Real-Time Simulation Guide

## Overview
Your factory simulation now supports **real-time mode** - the simulation progresses in sync with wall-clock time, allowing you to observe the factory behavior as it unfolds.

## What Changed

### 1. **Added Real-Time Engine Support**
- Imported `simpy.rt` module
- `run_simulation()` now supports `simpy.rt.RealtimeEnvironment`
- No changes to Station logic, queues, or blocking behavior

### 2. **Added Live Monitoring Process**
- New method: `FactorySimulation.monitor_process()`
- Prints live factory snapshots periodically
- Shows queue lengths, server status, blocking state, WIP, completed beams

### 3. **New Configuration Parameters**

#### In `run_simulation()`:
- **`realtime_mode`** (bool): Enable/disable real-time synchronization
- **`simulation_speed_factor`** (float): Real seconds per simulation minute
- **`live_monitoring`** (bool): Enable/disable live status printing
- **`monitoring_interval_minutes`** (float): How often to print status

## How to Use

### Quick Start - Enable Real-Time Mode

In `__main__` section:
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 0.1  # 1 sim minute = 0.1 real seconds
LIVE_MONITORING = True
MONITORING_INTERVAL_MINUTES = 5.0
```

### Understanding Simulation Speed Factor

**`simulation_speed_factor`** = real seconds per simulation minute

| Factor | Meaning | Example |
|--------|---------|---------|
| 0.01 | 100x speedup | 100 sim minutes = 1 real second |
| 0.1 | 10x speedup | 10 sim minutes = 1 real second |
| 1.0 | 1:1 mapping | 1 sim minute = 1 real second |
| 60.0 | Real-world time | 1 sim minute = 60 real seconds |

### Example Configurations

#### Fast Preview (Default)
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 0.1
TIME_LIMIT_MINUTES = 100.0
MONITORING_INTERVAL_MINUTES = 5.0
# Runtime: 100 × 0.1 = 10 real seconds
```

#### Slower Observation
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 1.0
TIME_LIMIT_MINUTES = 60.0
MONITORING_INTERVAL_MINUTES = 2.0
# Runtime: 60 × 1.0 = 60 real seconds (1 minute)
```

#### Very Fast Testing
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 0.01
TIME_LIMIT_MINUTES = 1000.0
MONITORING_INTERVAL_MINUTES = 50.0
# Runtime: 1000 × 0.01 = 10 real seconds
```

#### Standard Fast Mode (No Real-Time)
```python
REALTIME_MODE = False
LIVE_MONITORING = False
TIME_LIMIT_MINUTES = 2400.0
# Runtime: as fast as CPU allows (typically <1 second)
```

## Live Status Display

When `LIVE_MONITORING = True`, you'll see periodic snapshots like this:

```
================================================================================
⏱️  LIVE FACTORY STATUS | Simulation Time: 60.0 minutes
================================================================================
  Unload&weigh         📦 Queue: 0/5 | ⚙️  Servers: 1/1 busy | 🚫 BLOCKED
  Initial De-Fab       📦 Queue: 5/5 | ⚙️  Servers: 1/1 busy
  Probe                📦 Queue: 0/5 | ⚙️  Servers: 0/1 busy
  Sampling             📦 Queue: 0/5 | ⚙️  Servers: 0/1 busy
  Grinding             📦 Queue: 0/5 | ⚙️  Servers: 0/1 busy
  Shot-Blasting        📦 Queue: 0/5 | ⚙️  Servers: 0/1 busy

🏭 Factory WIP: 7/20 beams
✅ Beams Completed: 0
================================================================================
```

### Status Indicators
- **📦 Queue: X/Y** - Current queue occupancy / capacity
- **⚙️ Servers: X/Y busy** - How many servers are processing beams
- **🚫 BLOCKED** - Station cannot send to next station (downstream queue full)
- **🏭 Factory WIP** - Total beams currently in factory (CONWIP tracking)
- **✅ Beams Completed** - Total beams that finished processing

## Technical Details

### Why No `time.sleep()`?
SimPy's `RealtimeEnvironment` handles real-time synchronization **automatically**:
- When you call `env.timeout(10)`, it waits 10 simulation minutes
- With `factor=0.1`, this translates to 1 real second of wall-clock time
- SimPy's event scheduler manages this internally
- **No manual sleep or threading needed**

### `strict` Parameter
```python
env = simpy.rt.RealtimeEnvironment(factor=0.1, strict=False)
```
- **`strict=False`** (default): Simulation can run faster if events complete early
- **`strict=True`**: Strictly enforces delays (can lag if processing is slow)

### Architecture Preservation
✅ **Unchanged:**
- All Station logic (queues, servers, blocking)
- All statistics collection
- `arrival_process()` controller
- CONWIP enforcement
- Queue capacity and blocking behavior

✅ **Added (non-invasive):**
- `monitor_process()` runs in parallel (doesn't interfere)
- Real-time environment is a drop-in replacement for standard Environment
- Configuration parameters have sensible defaults

## Use Cases

### 1. **Live Factory Observation**
Watch your factory operate in real-time to understand dynamics:
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 0.5  # Slow enough to observe
LIVE_MONITORING = True
MONITORING_INTERVAL_MINUTES = 2.0
```

### 2. **Fast Experimentation**
Run multiple scenarios quickly:
```python
REALTIME_MODE = False  # As fast as possible
LIVE_MONITORING = False
```

### 3. **Presentations/Demos**
Show factory behavior evolving:
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 1.0  # 1 sim min = 1 real second
LIVE_MONITORING = True
MONITORING_INTERVAL_MINUTES = 5.0
```

### 4. **Debugging Blocking Issues**
Watch queues fill up and see where blocking occurs:
```python
REALTIME_MODE = True
SIMULATION_SPEED_FACTOR = 0.2
LIVE_MONITORING = True
MONITORING_INTERVAL_MINUTES = 1.0  # Frequent updates
```

## Tips

1. **Adjust monitoring frequency**: Use shorter `MONITORING_INTERVAL_MINUTES` for more updates
2. **Balance speed vs observation**: Too fast = can't read updates; too slow = boring
3. **Disable live monitoring for batch runs**: Set `LIVE_MONITORING = False` when running experiments
4. **Use longer time limits**: Real-time mode makes sense with longer durations (you'll see more happen)

## Example: Full Configuration Block

```python
if __name__ == "__main__":
    # Beam & Scheduling
    SCHEDULING_MODE = 1
    ARRIVAL_INTERVAL_MINUTES = 10
    MAX_BEAMS_IN_FACTORY = 20
    
    # Runtime
    RUN_TIME_LIMITED = True
    TIME_LIMIT_MINUTES = 200.0
    
    # Real-Time Mode
    REALTIME_MODE = True
    SIMULATION_SPEED_FACTOR = 0.2  # 1 sim min = 0.2 real sec
    
    # Live Monitoring
    LIVE_MONITORING = True
    MONITORING_INTERVAL_MINUTES = 10.0
    
    factory = run_simulation(
        scheduling_mode=SCHEDULING_MODE,
        run_time_limited=RUN_TIME_LIMITED,
        time_limit_minutes=TIME_LIMIT_MINUTES,
        arrival_interval_minutes=ARRIVAL_INTERVAL_MINUTES,
        max_beams_in_factory=MAX_BEAMS_IN_FACTORY,
        realtime_mode=REALTIME_MODE,
        simulation_speed_factor=SIMULATION_SPEED_FACTOR,
        live_monitoring=LIVE_MONITORING,
        monitoring_interval_minutes=MONITORING_INTERVAL_MINUTES,
    )
```

## What's Next?

Potential enhancements you could add:
- **Progress bars** showing fraction of time limit elapsed
- **Color-coded console output** (red for blocked, green for idle, yellow for busy)
- **Export live snapshots** to CSV for later analysis
- **Web-based dashboard** using Flask or Dash
- **Matplotlib animation** showing queue lengths over time
- **Alert notifications** when blocking exceeds a threshold
