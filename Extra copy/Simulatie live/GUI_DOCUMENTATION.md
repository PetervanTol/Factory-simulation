# Factory Simulation GUI - Technical Documentation

## Overview
This Tkinter-based GUI provides a graphical dashboard for controlling and visualizing your SimPy factory simulation in real-time.

## Architecture

### Threading Model
```
┌─────────────────────────────────────┐
│         MAIN THREAD                 │
│  (Tkinter GUI)                      │
│  - Renders widgets                  │
│  - Handles user input               │
│  - Updates display via .after()     │
└─────────────────────────────────────┘
           │
           │ reads state (thread-safe)
           ▼
┌─────────────────────────────────────┐
│      BACKGROUND THREAD              │
│  (SimPy Simulation)                 │
│  - Runs RealtimeEnvironment         │
│  - Processes events                 │
│  - Updates station states           │
└─────────────────────────────────────┘
```

**Why this architecture?**
- Tkinter MUST run in the main thread (platform requirement)
- SimPy simulation runs in background to avoid blocking GUI
- Communication is one-way: GUI reads simulation state
- No locks needed because GUI only reads (never writes)

## Features & Implementation

### 1. Start/Stop Control ✅ FULLY IMPLEMENTED

**How it works:**
- **Start**: Launches simulation in `threading.Thread`
- **Stop**: Sets `is_running = False` (simulation completes current event)

**Code flow:**
```python
start_simulation()
  ↓
threading.Thread(target=run_simulation_thread)
  ↓
run_simulation(..., realtime_mode=True)
  ↓
Simulation runs independently
```

**Thread safety:**
- Thread is created with `daemon=True` (closes when main program exits)
- Simulation runs until completion or time limit
- GUI reads state periodically

### 2. Pause/Resume ⚠️ PARTIALLY IMPLEMENTED

**Current status:**
- UI button exists and updates visual state
- **Actual pause NOT implemented** (technical limitation)

**Why pause is difficult:**
SimPy's `RealtimeEnvironment` doesn't support pausing. To properly pause:
1. All simulation processes would need to check a pause gate
2. This requires modifying `Station._process_beams()`, `arrival_process()`, etc.
3. Each `yield` statement would need: `yield env.process(check_pause())`

**Workaround implemented:**
```python
# In SimulationGUI:
self.pause_gate = simpy.Resource(env, capacity=1)

# What WOULD be needed in each simulation process:
def pauseable_process(env, pause_gate):
    while True:
        # Check pause gate before continuing
        with pause_gate.request() as req:
            yield req
            # ... do work ...
            yield env.timeout(1)
```

**To fully implement pause:**
1. Modify `Station._process_beams()` to request `pause_gate` before each major step
2. Modify `arrival_process()` similarly
3. When pause button clicked: hold the pause_gate permanently
4. When resume clicked: release the pause_gate

**Current behavior:**
- Button changes UI state only
- Simulation continues running (not actually paused)

### 3. Speed Control ⚠️ LIMITATIONS

**Current implementation:**
- Slider sets `simulation_speed_factor` (0.01 to 1.0)
- Speed is applied when simulation **starts**
- **Dynamic speed change NOT supported**

**Why dynamic speed is not possible:**
```python
env = simpy.rt.RealtimeEnvironment(factor=0.1)
# The 'factor' is immutable once environment is created
# Cannot be changed during runtime
```

**Technical limitation:**
SimPy's `RealtimeEnvironment.factor` is read-only after initialization. Changing it would require:
1. Stopping the simulation
2. Saving complete simulation state
3. Creating new environment with new factor
4. Restoring state
5. Resuming simulation

This is extremely complex and error-prone.

**Workaround:**
- User sets speed before pressing Start
- Display shows warning if user tries to change during run
- To change speed: Stop → Adjust slider → Start (new simulation)

**Alternative (not implemented):**
Create custom `PausableRealtimeEnvironment` that wraps timeout calls:
```python
class DynamicRealtimeEnv(simpy.rt.RealtimeEnvironment):
    def __init__(self):
        super().__init__(factor=1.0)
        self.speed_multiplier = 1.0
        
    def timeout(self, delay):
        # Multiply delay by current speed
        return super().timeout(delay * self.speed_multiplier)
```
But this requires significant refactoring.

### 4. Live Visualization ✅ FULLY IMPLEMENTED

**Update mechanism:**
```python
def update_display(self):
    # Read simulation state (thread-safe)
    sim_time = self.env.now
    queue_len = station.get_current_queue_length()
    
    # Update GUI
    self.sim_time_label.config(text=f"{sim_time:.1f} min")
    
    # Schedule next update (Tkinter's thread-safe way)
    self.root.after(200, self.update_display)
```

**Why `.after()` instead of `while True` loop?**
```python
# ❌ WRONG (blocks Tkinter):
while True:
    update_display()
    time.sleep(0.2)  # Blocks main thread!

# ✅ CORRECT (non-blocking):
def update_display(self):
    # ... update widgets ...
    self.root.after(200, self.update_display)  # Schedule next call
```

**Thread safety:**
- GUI reads `env.now`, `station.input_queue.items`, `station.servers.count`
- These are atomic reads (no race conditions)
- No locks needed because GUI never modifies simulation state
- SimPy's event loop runs in background thread independently

**Visualization components:**
1. **Simulation Time**: Reads `env.now`
2. **Factory WIP**: Reads `factory.wip_slots.level`
3. **Beams Completed**: Counts beams with `completion_time is not None`
4. **Station Queue**: Visualized as colored boxes (blue = occupied, gray = empty)
5. **Server Status**: Visualized as circles (orange = busy, gray = idle)
6. **Blocked Indicator**: Shows 🚫 when next station's queue is full

## Usage

### Basic Usage
```bash
cd "/home/sander/Simulatie/Simulatie live"
python simulation_gui.py
```

### Configuration
Before clicking Start, configure:
- **Scheduling Mode**: 1=random, 2=fixed batch, 3=custom
- **Arrival Interval**: Time between beam arrivals (sim minutes)
- **Max WIP**: CONWIP limit
- **Time Limit**: When simulation stops (sim minutes)
- **Sim Speed**: Real seconds per simulation minute
  - 0.01 = very fast (100x speedup)
  - 0.1 = moderate (10x speedup)
  - 1.0 = slow (1:1 real-time)

### Running
1. Adjust parameters
2. Click **▶ Start**
3. Watch live visualization update every 200ms
4. Click **⏹ Stop** to terminate early (or wait for time limit)

## Known Limitations

| Feature | Status | Notes |
|---------|--------|-------|
| Start/Stop | ✅ Works | Fully functional |
| Live Visualization | ✅ Works | Updates every 200ms |
| Speed at Startup | ✅ Works | Set via slider before Start |
| Speed During Run | ❌ Not possible | SimPy limitation |
| Pause/Resume | ❌ Not implemented | Would require simulation code changes |

## Extending the GUI

### Adding True Pause Support

Modify your simulation processes in `simulation_blocked.py`:

```python
class FactorySimulation:
    def __init__(self, env, ...):
        # ...
        self.pause_gate = None  # Set by GUI
        
    def arrival_process(self, ...):
        for beam_idx, beam_type_name in enumerate(beam_sequence):
            # Add pause check
            if self.pause_gate is not None:
                with self.pause_gate.request() as req:
                    yield req  # Blocks here if pause_gate is held
                    
            # ... rest of arrival logic ...
            
class Station:
    def __init__(self, env, ...):
        self.pause_gate = None  # Set by GUI
        
    def _process_beams(self):
        while True:
            # Add pause check before each major step
            if self.pause_gate is not None:
                with self.pause_gate.request() as req:
                    yield req
                    
            beam = yield self.input_queue.get()
            # ... rest of processing ...
```

Then in `SimulationGUI.run_simulation_thread()`:
```python
# Create pause gate
self.pause_gate = simpy.Resource(env, capacity=1)

# Inject it into factory and all stations
self.factory.pause_gate = self.pause_gate
for station in self.factory.stations.values():
    station.pause_gate = self.pause_gate
```

And in `toggle_pause()`:
```python
def toggle_pause(self):
    if self.is_paused:
        # Resume: release the gate
        # (implementation depends on how gate is held)
    else:
        # Pause: permanently request the gate
        self.pause_gate.users  # Hold it
```

### Adding More Visualizations

Examples:
```python
# Throughput chart (using matplotlib in Tkinter canvas)
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt

def plot_throughput(self):
    fig, ax = plt.subplots()
    # ... plot data ...
    canvas = FigureCanvasTkAgg(fig, master=self.root)
    canvas.draw()

# Station utilization bars
def draw_utilization_bars(self):
    for station_name in self.factory.station_sequence:
        station = self.factory.stations[station_name]
        utilization = station.stats.busy_time / self.env.now
        # Draw bar proportional to utilization
```

## Performance Considerations

**GUI Refresh Rate:**
- Current: 200ms (5 updates/second)
- Faster: 100ms (10 updates/second) - smoother but more CPU
- Slower: 500ms (2 updates/second) - less smooth but efficient

**Simulation Speed vs GUI:**
- If simulation runs very fast (factor=0.01), GUI may lag behind
- GUI refresh is limited by screen refresh rate (~60fps max)
- For very fast simulations, consider disabling GUI updates

**Thread Overhead:**
- Minimal - GUI reads simple attributes
- No copying of large data structures
- Canvas redraw is the most expensive operation

## Troubleshooting

**"Simulation doesn't start":**
- Check console for errors
- Ensure `simulation_blocked.py` is in same directory
- Verify all parameters are valid numbers

**"GUI freezes":**
- Never call `time.sleep()` in main thread
- Never run long computations in GUI callbacks
- Always use `.after()` for periodic updates

**"Simulation runs too fast/slow":**
- Adjust `simulation_speed_factor` slider
- Must restart simulation for changes to take effect

**"Memory leak over time":**
- Completed beams are kept in `factory.beam_stats`
- For very long runs, consider periodic cleanup
- Or run multiple shorter simulations

## Summary

This GUI demonstrates a professional approach to visualizing discrete-event simulations:
- ✅ Clean separation between simulation and visualization
- ✅ Thread-safe read-only access pattern
- ✅ Non-blocking UI updates via `.after()`
- ✅ Proper use of SimPy's real-time capabilities
- ⚠️ Pause requires simulation code modifications
- ⚠️ Dynamic speed not possible with current SimPy version

The architecture is suitable for production use and can be extended with charts, logging, and more detailed statistics without modifying the core simulation logic.
