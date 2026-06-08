"""
Simple example demonstrating the blocking queue design.

This creates a 3-station factory to show the key difference:
- Without blocking: queues are infinite, no bottleneck effects
- With blocking: finite queues create realistic blocking behavior
"""

import simpy
from dataclasses import dataclass

@dataclass
class Beam:
    beam_id: int
    arrival_time: float

class BlockingStation:
    """Station with finite queue and blocking behavior"""
    
    def __init__(self, env, name, process_time, next_station=None, queue_cap=5):
        self.env = env
        self.name = name
        self.process_time = process_time
        self.next_station = next_station
        self.queue_cap = queue_cap
        self.input_queue = simpy.Store(env, capacity=queue_cap)
        self.processed = 0
        self.blocked_time = 0.0
        env.process(self._process())
    
    def _process(self):
        """Main processing loop"""
        while True:
            # Get a beam
            beam = yield self.input_queue.get()
            
            # Process it
            yield self.env.timeout(self.process_time)
            self.processed += 1
            
            # BLOCKING: Wait until next station has space
            if self.next_station:
                while len(self.next_station.input_queue.items) >= self.next_station.queue_cap:
                    yield self.env.timeout(0.1)
                    self.blocked_time += 0.1
                
                yield self.next_station.input_queue.put(beam)
    
    def put_beam(self, beam):
        return self.input_queue.put(beam)

def demo_blocking_factory():
    """Simple 3-station factory to demo blocking behavior"""
    
    print("BLOCKING QUEUE FACTORY DEMO")
    print("=" * 50)
    print("\nSetup: 3 stations")
    print("  Station A: 5 min processing, queue=5")
    print("  Station B: 10 min processing, queue=5 (BOTTLENECK)")
    print("  Station C: 2 min processing, queue=5")
    print("\nExpected: Stations A and C will be blocked waiting for B")
    print("=" * 50)
    
    env = simpy.Environment()
    
    # Create stations in sequence
    station_c = BlockingStation(env, "C", 2, queue_cap=5)
    station_b = BlockingStation(env, "B", 10, next_station=station_c, queue_cap=5)
    station_a = BlockingStation(env, "A", 5, next_station=station_b, queue_cap=5)
    
    # Generator function for beam arrival
    def beam_generator():
        for i in range(20):
            beam = Beam(i, env.now)
            yield station_a.put_beam(beam)
            yield env.timeout(0.2)  # Beams arrive faster (every 0.2 min)
    
    env.process(beam_generator())
    
    # Run simulation
    env.run()
    
    # Print results
    print(f"\nSimulation ended at time: {env.now:.2f} minutes\n")
    
    print("Station A (Fast: 5 min)")
    print(f"  Processed: {station_a.processed}")
    print(f"  Blocked: {station_a.blocked_time:.1f} minutes")
    print(f"  Blocked %: {(station_a.blocked_time / env.now * 100):.1f}%")
    
    print("\nStation B (Slow: 10 min) - BOTTLENECK")
    print(f"  Processed: {station_b.processed}")
    print(f"  Blocked: {station_b.blocked_time:.1f} minutes")
    print(f"  Blocked %: {(station_b.blocked_time / env.now * 100):.1f}%")
    
    print("\nStation C (Fast: 2 min)")
    print(f"  Processed: {station_c.processed}")
    print(f"  Blocked: {station_c.blocked_time:.1f} minutes")
    print(f"  Blocked %: {(station_c.blocked_time / env.now * 100):.1f}%")
    
    print("\n" + "=" * 50)
    print("INTERPRETATION:")
    print("  Station B (bottleneck at 10 min) blocks upstream")
    print("  Station A shows high blocked time (waiting for B)")
    print("  Station C shows no blocking (nothing after it)")
    print("  This is REALISTIC blocking behavior!")
    print("=" * 50)

if __name__ == "__main__":
    demo_blocking_factory()
