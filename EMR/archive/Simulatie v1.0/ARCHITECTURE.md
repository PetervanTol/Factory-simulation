# Architecture Diagram - Blocking Queue Factory

## Data Flow

```
                    Blocking Factory Simulation
                        
    [Beam Generator]
          |
          | Creates beams at specified rate
          ↓
    [First Station: Unload&weigh]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 5 min
    ├─ Server: 1 (processes 1 beam)
    └─ Next: Initial De-Fab
          |
          | Yields only when Initial De-Fab queue has space
          ↓
    [Second Station: Initial De-Fab]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 0-180 min (by type)
    ├─ Server: 1
    └─ Next: Probe
          |
          | Blocking: waits if Probe queue is full
          ↓
    [Third Station: Probe]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 15-25 min
    ├─ Server: 1
    └─ Next: Sampling
          |
          ↓
    [Fourth Station: Sampling]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 10 min
    ├─ Server: 1
    └─ Next: Grinding
          |
          | Usually the BOTTLENECK (96% busy)
          ↓
    [Fifth Station: Grinding]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 0-240 min (SLOW!)
    ├─ Server: 1 (single machine)
    └─ Next: Shot-Blasting
          |
          | Heavy blocking propagates upstream when Grinding busy
          ↓
    [Sixth Station: Shot-Blasting]
    ├─ Input Queue: Store(capacity=5)
    ├─ Processing: 50-150 min
    ├─ Server: 1
    └─ Next: None (last station)
          |
          | Beams exit factory
          ↓
    [Exit - Beam Complete]

```

## Station Internal Flow

```
┌─────────────────────────────────────────────────────┐
│         SINGLE STATION IN DETAIL                    │
├─────────────────────────────────────────────────────┤
│                                                     │
│  1. INPUT QUEUE (simpy.Store, capacity=5)          │
│     ┌─────────────────────────┐                    │
│     │ Beam_1 | Beam_2 | Beam_3│  <- max 5 beams  │
│     └─────────────────────────┘                    │
│              ↓                                      │
│  2. GET from queue (wait if empty)                 │
│     ↓                                               │
│  3. PROCESS (yield timeout for processing_time)    │
│     Processing: ████████████ (10 minutes)          │
│     ↓                                               │
│  4. BLOCKING CHECK (CRITICAL!)                     │
│     while next_station.queue.length >= 5:         │
│         yield timeout(0.1)  # Wait and retry      │
│     ↓                                               │
│  5. SEND to next station's queue                   │
│     yield next_station.input_queue.put(beam)      │
│     ↓                                               │
│  6. LOOP - Go back to step 2                       │
│                                                     │
└─────────────────────────────────────────────────────┘
```

## Blocking Behavior Cascade

```
Time: 0                              Time: 100

Scenario: Slow Grinding → Blocks Everything Upstream

UNLOAD:     ████──────────  (blocked) ────────────────
DEFAB:      ──────████────  (blocked) ────────────────
PROBE:      ────────────████ (blocked) ────────────────
SAMPLING:   ──────────────── (blocked) ────████──────
GRINDING:   ███████████████████████████ (NO BLOCKING!)
BLASTING:   (waiting) ────────────████ (always gets input)

Key: 
  ████ = Processing a beam
  ──── = Blocked, waiting for downstream
  ──── = Idle, waiting for input


The bottleneck (Grinding) directly causes blocking upstream!
```

## Statistics Tracked

```
┌──────────────────────────────────────────────────┐
│ For Each Station:                                │
├──────────────────────────────────────────────────┤
│                                                  │
│ Input Queue                                      │
│  ├─ Current length: 0-5                         │
│  ├─ Max length seen: varies                     │
│  └─ Beams waiting times: list of durations      │
│                                                  │
│ Processing                                       │
│  ├─ Total busy time: sum of all processing      │
│  ├─ Beams processed: count                      │
│  ├─ Occupation %: busy_time / total_time        │
│  └─ Avg wait in queue: mean(waiting_times)     │
│                                                  │
│ Blocking                                         │
│  ├─ Blocked time: waiting for next station     │
│  ├─ Blocking %: blocked_time / total_time      │
│  └─ Indicates: problems downstream             │
│                                                  │
└──────────────────────────────────────────────────┘
```

## Polling for Blocking

```
Station A finishes processing a beam...

Step 1: Check next station's queue
        while len(Station_B.queue) >= 5:
            yield timeout(0.1)  ← Poll every 0.1 minutes
            
Step 2: Queue has space!
        yield B.queue.put(beam)

Step 3: Continue processing (or wait for new beam)
```

This polling:
- ✅ Simple to understand
- ✅ Efficient (0.1 min polling interval)
- ✅ Accurate for manufacturing simulation
- ✅ No busy-waiting (properly yields to SimPy)

## Capacity Constraint Visualization

```
Normal Factory (Infinite Queues - UNREALISTIC)
  A ──→ B ──→ C
    (∞)    (∞)    (∞)
    
  Problem: A can dump infinite beams on B
           B's queue explodes
           No realistic bottleneck effects

==============================================

Your Factory (Finite Queues - REALISTIC)
  A ──→ B ──→ C
    (5)    (5)    (5)
    
  Benefit: A cannot dump on B without consequences
           B's queue quickly fills
           Blocking prevents downstream starvation
           True bottleneck identification
```

## Three Scheduling Modes

```
MODE 1: RANDOM
  Beams arrive in random order
  Good for: Testing robustness
  Example: C, A, B, A, C, A, B, C, B, A+, ...

MODE 2: FIXED BATCHES  
  All of Type A+ → All of Type A → Type B → Type C
  Good for: Batch processing analysis
  Example: A+ A+ A+ A+ A A A A B B B B C C C C

MODE 3: CUSTOM SEQUENCE
  User-specified order and quantities
  Good for: Optimizing specific scenarios
  Example: A(5), C(3), B(2), A+(4)
           A A A A A C C C B B A+ A+ A+ A+
```

## Processing Time Variance by Beam Type

```
Processing times can vary significantly:

Type_A+ Job:      Type_C Job:
Unload (5)        Unload (7)
De-Fab (0)        De-Fab (180) ← Much longer!
Probe (15)        Probe (25)
Sampling (10)     Sampling (10)
Grinding (0)      Grinding (240) ← Way longer!
Blasting (100)    Blasting (100)
──────────        ──────────
Total: 130 min    Total: 562 min

Type_C takes 4x longer! This impacts factory flow.
```

---

**This architecture ensures realistic factory physics** ⚙️
