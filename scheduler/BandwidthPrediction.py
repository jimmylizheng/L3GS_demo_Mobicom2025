import sys
import os
from BandwidthPredictor import BandwidthPredictor

def main(input_dir, output_dir, unit=50, horizon=5):
    # Ensure output directory exists
    os.makedirs(output_dir, exist_ok=True)

    # Initialize the predictor
    predictor = BandwidthPredictor()
    predictor.unit = unit  # Set the unit of time (ms)
    predictor.set_horizon(horizon)  # Set the prediction horizon

    # Loop through all files in the input directory
    for file_name in os.listdir(input_dir):
        input_file = os.path.join(input_dir, file_name)
        if os.path.isfile(input_file):
            # Generate output file name
            base_name, ext = os.path.splitext(file_name)
            output_file = os.path.join(output_dir, f"{base_name}_predicted{ext}")

            # Read the bandwidth ground truth file
            predictor.read_bandwidth_file(input_file)

            # Open the output file to save predictions
            with open(output_file, 'w') as out_file:
                # Predict bandwidth for each timestamp in the ground truth
                for timestamp in range(0, len(predictor.getGroundTruth()) * unit, unit):
                    predicted_bw = predictor.get_predicted_bandwidth(timestamp)
                    # out_file.write(f"{timestamp},{predicted_bw}\n")
                    out_file.write(f"{predicted_bw}\n")

            print(f"Predicted results saved to {output_file}")

if __name__ == "__main__":
    # if len(sys.argv) < 3:
    #     print("Usage: python script.py <input_dir> <output_dir> [unit] [horizon]")
    #     sys.exit(1)

    # Parse command-line arguments
    # input_dir = sys.argv[1]
    # output_dir = sys.argv[2]
    # unit = int(sys.argv[3]) if len(sys.argv) > 3 else 50  # Optional unit
    # horizon = int(sys.argv[4]) if len(sys.argv) > 4 else 5  # Optional horizon
    input_dir = "bw_traces"
    output_dir = "predicted_bw_traces"
    unit = 50  # Optional unit
    horizon = 5  # Optional horizon

    # Run the main function
    main(input_dir, output_dir, unit, horizon)
