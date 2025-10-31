import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error

class ViewportPredictor:
    # NOTE: use viewport as input data, may have some bugs
    def __init__(self, history_size=5, max_history=100):
        self.history_size = history_size
        self.max_history = max_history
        self.history = []
        self.element_models = [[LinearRegression() for _ in range(4)] for _ in range(4)]
        self.full_model = LinearRegression()
        self.trained = False
        self.current_window_size = None

    def update(self, matrix: np.ndarray):
        """Add a new 4x4 matrix to history and maintain max size."""
        assert matrix.shape == (4, 4), "Matrix must be 4x4"
        self.history.append(matrix.copy())

        if len(self.history) > self.max_history:
            self.history.pop(0)

        if len(self.history) >= 2:
            self._train_models()

    def _train_models(self):
        # Use as many previous matrices as possible (up to history_size)
        max_window = min(self.history_size, len(self.history))
        self.current_window_size = max_window

        X = []
        y = []

        for i in range(len(self.history) - max_window + 1):
            input_window = np.concatenate(
                [m.flatten() for m in self.history[i:i + max_window - 1]]
            )
            target = self.history[i + max_window - 1].flatten()
            X.append(input_window)
            y.append(target)

        if len(X) == 0:
            return

        X = np.array(X)
        y = np.array(y)

        self.full_model.fit(X, y)

        for row in range(4):
            for col in range(4):
                idx = row * 4 + col
                self.element_models[row][col].fit(X, y[:, idx])

        self.trained = True

    def get_latest_vp_prediction(self, method='full'):
        """Predict next matrix using the most recent available data."""
        if not self.trained:
            raise ValueError("Model not trained yet.")

        # Use most recent available matrices
        window_len = self.current_window_size or 1
        window = self.history[-(window_len - 1):]
        input_vector = np.concatenate([m.flatten() for m in window]).reshape(1, -1)

        # Pad with zeros if input is shorter than training input
        expected_len = 16 * (window_len - 1)
        if input_vector.shape[1] < expected_len:
            padding = np.zeros((1, expected_len - input_vector.shape[1]))
            input_vector = np.hstack((padding, input_vector))

        if method == 'full':
            predicted = self.full_model.predict(input_vector)[0]
        elif method == 'element':
            predicted = []
            for row in range(4):
                for col in range(4):
                    val = self.element_models[row][col].predict(input_vector)[0]
                    predicted.append(val)
        else:
            raise ValueError("Invalid method. Use 'full' or 'element'.")

        return np.array(predicted).reshape(4, 4)
    
class TimeBasedViewportPredictor:
    def __init__(self, max_history=5):
        self.max_history = max_history
        self.models = [[LinearRegression() for _ in range(4)] for _ in range(4)]
        self.times = []
        self.matrices = []
        self.counter = 0
        self.trained = False

    def update(self, matrix: np.ndarray):
        """Add a 4x4 matrix with an auto-incremented timestamp."""
        assert matrix.shape == (4, 4), "Matrix must be 4x4"
        
        self.counter += 1
        self.times.append(self.counter)
        self.matrices.append(matrix.copy())

        if len(self.matrices) > self.max_history:
            self.times.pop(0)
            self.matrices.pop(0)

        if len(self.times) >= 2:
            self._train_models()

    def _train_models(self):
        X = np.array(self.times).reshape(-1, 1)

        for row in range(4):
            for col in range(4):
                y = np.array([m[row, col] for m in self.matrices])
                self.models[row][col].fit(X, y)

        self.trained = True

    def predict(self, steps_ahead=1):
        """Predict the viewport matrix `steps_ahead` into the future."""
        if not self.trained:
            raise ValueError("Model not trained yet. Need at least 2 samples.")

        t_future = self.counter + steps_ahead
        prediction = np.zeros((4, 4), dtype=np.float32)

        for row in range(4):
            for col in range(4):
                prediction[row, col] = self.models[row][col].predict([[t_future]])[0]

        return prediction


if __name__ == "__main__":
    predictor = TimeBasedViewportPredictor(max_history=50)

    # Hold all actual matrices for comparison
    ground_truth = []

    print("\n--- Starting Test ---\n")

    for i in range(15):
        # Generate synthetic matrix
        matrix = np.eye(4) + np.random.randn(4, 4) * 0.05
        matrix[3, :3] += i * 0.1  # Simulated camera translation
        matrix[3, 3] = 1.0

        # Store ground truth and update model
        ground_truth.append(matrix.copy())
        predictor.update(matrix)

        # Try to predict the next matrix at i+1
        if i >= 2:  # start predicting after a few samples
            try:
                predicted = predictor.predict(steps_ahead=1)
                actual = ground_truth[-1]  # the most recently added matrix

                # Compute MSE
                mse = mean_squared_error(actual.flatten(), predicted.flatten())

                print(f"Time Step {i}")
                print("Predicted Matrix:\n", np.round(predicted, 4))
                print("Actual Matrix:\n", np.round(actual, 4))
                print(f"Mean Squared Error: {mse:.6f}\n")

            except ValueError as e:
                print(f"Prediction skipped at t={i}: {e}\n")

    #example code to test viewport based prediction is below
    # predictor = ViewportPredictor(history_size=5, max_history=50)

    # print("Feeding matrices into predictor...\n")

    # # Hold all actual matrices to simulate ground truth comparison
    # ground_truth = []

    # for i in range(10):
    #     # Simulate a realistic VIEWMATRIX with slight translation over time
    #     base_matrix = np.eye(4) + np.random.randn(4, 4) * 0.05
    #     base_matrix[3, :3] += i * 0.1  # simulate movement
    #     base_matrix[3, 3] = 1.0        # homogeneous coordinate stays 1

    #     # Save ground truth for accuracy check
    #     ground_truth.append(base_matrix.copy())

    #     # Update model
    #     predictor.update(base_matrix)
    #     print(f"Matrix {i} added:\n{base_matrix}\n")

    #     # Accuracy comparison starts only if we have at least one previous matrix
    #     if i >= 1:
    #         try:
    #             pred_full = predictor.get_latest_vp_prediction(method='full')
    #             pred_elem = predictor.get_latest_vp_prediction(method='element')
    #             actual = base_matrix

    #             # Compute Mean Squared Error
    #             mse_full = mean_squared_error(actual.flatten(), pred_full.flatten())
    #             mse_elem = mean_squared_error(actual.flatten(), pred_elem.flatten())

    #             print(f"Prediction (Full Model) after Matrix {i}:\n{pred_full}")
    #             print(f"Prediction (Element-wise Model) after Matrix {i}:\n{pred_elem}")
    #             print(f"Ground Truth Matrix {i}:\n{actual}")
    #             print(f"Mean Squared Error (Full):       {mse_full:.6f}")
    #             print(f"Mean Squared Error (Element-wise): {mse_elem:.6f}\n")

    #         except ValueError as e:
    #             print(f"Prediction not available yet after Matrix {i}: {e}\n")

