import time
import random
from BandwidthPredictor import BandwidthPredictor

# Testing script for BandwidthPredictor

def simulate_bandwidth_trace(predictor, num_samples=10, min_bw=1, max_bw=10):
    print("Simulating bandwidth trace and predictions:\n")

    # Simulate a start time
    start_time = time.time()

    for i in range(num_samples):
        # Simulate bandwidth in Mbps (random between min_bw and max_bw)
        bw = random.uniform(min_bw, max_bw)
        # timestamp = start_time + i * (predictor.unit / 1000.0)
        timestamp = time.time()

        # Add to the predictor
        predictor.add_bw_trace(bw, time.time())

        # Wait a bit (simulating real-time progression; for test you can skip or sleep)
        time.sleep(0.15)

        # Generate ground truth
        # predictor.generate_gt()

        # Get predicted bandwidth
        pred_bw = predictor.get_predicted_bandwidth(timestamp)

        print(f"Sample {i+1}:")
        print(f" Time: {timestamp}")
        print(f"  Measured BW:  {bw:.2f} Mbps")
        print(f" Time: {time.time()}")
        print(f"  Predicted BW: {pred_bw:.2f} Mbps")
        print()

if __name__ == "__main__":
    predictor = BandwidthPredictor()
    predictor.set_unit(100)  # Set unit to 100ms for the simulation
    predictor.set_horizon(5) # Use 5 samples for prediction history

    simulate_bandwidth_trace(predictor)
