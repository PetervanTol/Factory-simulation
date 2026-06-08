"""
Demo: Compare 1 server vs 2 servers at Grinding station
"""

from simulation_blocked import run_simulation

print("=" * 70)
print("DEMO: Single Server vs Multiple Servers")
print("=" * 70)

# First, let's modify and test with my current setup
# You can copy this code and change servers_per_station in simulation_blocked.py

print("\nTo add multiple servers to a station, edit simulation_blocked.py:")
print("\nFind this section (around line 387):")
print("""
    servers_per_station = {
        'Unload&weigh': 1,
        'Initial De-Fab': 1,
        'Probe': 1,
        'Sampling': 1,
        'Grinding': 1,  # ← Change this to 2 or more
        'Shot-Blasting': 1
    }
""")

print("\nExample: To add 2 Grinding machines:")
print("""
    servers_per_station = {
        'Unload&weigh': 1,
        'Initial De-Fab': 1,
        'Probe': 1,
        'Sampling': 1,
        'Grinding': 2,  # ← Now 2 machines process beams in parallel
        'Shot-Blasting': 1
    }
""")

print("\nOr to add multiple machines to different stations:")
print("""
    servers_per_station = {
        'Unload&weigh': 1,
        'Initial De-Fab': 2,  # 2 de-fab machines
        'Probe': 1,
        'Sampling': 2,        # 2 sampling units
        'Grinding': 3,        # 3 grinding machines (heavy processing)
        'Shot-Blasting': 2    # 2 blasting booths
    }
""")

print("\nThe output will show:")
print("  Servers: X  (number of parallel servers at that station)")
print("  Occupation: % (percentage each server is busy)")

print("\nTry it:")
print("1. Edit simulation_blocked.py, line 387")
print("2. Change a Grinding: 1 to Grinding: 2")
print("3. Run: python simulation_blocked.py")
print("4. Compare total simulation time - it should be faster!")
