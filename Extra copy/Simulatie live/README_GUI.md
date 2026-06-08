# Factory Simulation GUI - Quick Start

## Installation

No additional packages needed beyond what you already have:
- ✅ Python 3.12
- ✅ SimPy (already installed)
- ✅ Tkinter (included with Python)

## Running the GUI

```bash
cd "/home/sander/Simulatie/Simulatie live"
python simulation_gui.py
```

## Quick Start Guide

### 1. **Launch the GUI**
Run `python simulation_gui.py` - a window will open with controls and an empty visualization area.

### 2. **Configure Parameters** (before starting)
- **Scheduling Mode**: Choose 1 (random), 2 (fixed batch), or 3 (custom)
- **Arrival Interval**: How often beams arrive (e.g., 10 minutes)
- **Max WIP**: CONWIP limit - maximum beams in factory (e.g., 20)
- **Time Limit**: When simulation stops (e.g., 500 minutes)
- **Sim Speed**: Drag slider to control speed
  - Left (0.01) = Very fast (100x speedup)
  - Middle (0.5) = Moderate
  - Right (1.0) = Slow (1:1 real-time)

### 3. **Start the Simulation**
- Click **▶ Start** button
- Simulation begins running in background
- Visualization updates every 200ms

### 4. **Watch the Visualization**
You'll see live updates showing:
- **Simulation Time**: Current time in simulation minutes
- **Factory WIP**: How many beams are currently in the factory
- **Beams Completed**: Total beams that finished processing
- **Station Boxes**: One row per station showing:
  - Queue length (blue boxes = beams waiting)
  - Server status (orange circles = busy)
  - Blocked indicator (🚫 when downstream is full)

### 5. **Stop Early** (optional)
- Click **⏹ Stop** to terminate before time limit
- Or wait for simulation to complete naturally

## Example Configurations

### Fast Preview (Recommended for First Run)
```
Scheduling Mode: 1
Arrival Interval: 10
Max WIP: 20
Time Limit: 100
Sim Speed: 0.1
```
**Result**: ~10 seconds of wall-clock time, you'll see about 10 beams arrive

### Slower Observation
```
Scheduling Mode: 1
Arrival Interval: 5
Max WIP: 15
Time Limit: 200
Sim Speed: 0.5
```
**Result**: ~100 seconds (1.5 minutes) to watch more details

### Very Fast Testing
```
Scheduling Mode: 2
Arrival Interval: 2
Max WIP: 50
Time Limit: 1000
Sim Speed: 0.01
```
**Result**: ~10 seconds, processes many beams quickly

## Understanding the Visualization

### Station Box Colors
- **Green** 🟢: Station is actively processing (servers busy)
- **Red** 🔴: Station is blocked (cannot send to next station)
- **Gray** ⚪: Station is idle (waiting for beams)

### Queue Visualization
- Blue boxes: Beams waiting in queue
- Gray boxes: Empty queue slots
- Example: `[🟦🟦🟦⬜⬜]` = 3 beams waiting, capacity of 5

### Server Indicators
- Orange circles 🟠: Servers currently processing beams
- Gray circles ⚪: Servers idle
- Example: `[🟠⚪]` = 1 of 2 servers busy

### Blocking
When you see **🚫 BLOCKED**:
- This station has finished processing a beam
- But the next station's queue is full
- Station cannot release the beam (backpressure)
- This propagates upstream (natural blocking behavior)

## Troubleshooting

### "Import error: No module named simulation_blocked"
Make sure you're running from the correct directory:
```bash
cd "/home/sander/Simulatie/Simulatie live"
ls  # Should see: simulation_gui.py and simulation_blocked.py
```

### "Simulation finishes instantly"
Your time limit might be too small or speed too fast:
- Try: Time Limit = 500, Sim Speed = 0.2

### "Nothing happens after clicking Start"
Check the terminal for error messages. Common issues:
- Invalid parameter values (negative numbers, etc.)
- Missing import dependencies

### "GUI is laggy/slow"
Reduce GUI refresh rate in `simulation_gui.py`:
```python
self.gui_refresh_ms = 500  # Change from 200 to 500
```

## Limitations to Know

1. **Pause button**: UI only - doesn't actually pause simulation (see docs)
2. **Speed control**: Must set BEFORE starting (cannot change during run)
3. **Long simulations**: Very long runs (>10,000 sim minutes) may use lots of memory

## Next Steps

- Read [GUI_DOCUMENTATION.md](GUI_DOCUMENTATION.md) for technical details
- Experiment with different parameter combinations
- Try different scheduling modes to see how beam order affects blocking
- Adjust WIP limits to see CONWIP effects

## Tips for Interesting Observations

**See blocking in action:**
```
Arrival Interval: 5  (beams arrive fast)
Max WIP: 10         (limited WIP)
```
Watch queues fill up and stations block each other!

**Smooth flow:**
```
Arrival Interval: 50  (beams arrive slowly)
Max WIP: 50          (plenty of capacity)
```
Watch beams flow through without much blocking.

**Bottleneck identification:**
Look for stations that are:
- Frequently blocked (🚫)
- Always have full queues
- High server utilization

These are your bottlenecks!

Enjoy exploring your factory simulation! 🏭
