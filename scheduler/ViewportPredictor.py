import numpy as np
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_squared_error
from scipy.spatial.transform import Rotation as R

class ViewportPredictor:
    def __init__(self, history_size=5):
        self.history_size = history_size
        self.rotation_history = []  # Each item is a 3-element Euler angle vector
        self.position_history = []  # Each item is a 3-element position vector
        self.rotation_model = [LinearRegression() for _ in range(3)]
        self.position_model = [LinearRegression() for _ in range(3)]
        self.counter = 0
        self.steps_ahead = 10

    def matrix_to_pose(self, matrix: np.ndarray):
        """
        Converts a 4x4 matrix to (euler_angles, position_vector)
        Euler angles are extracted from the 3x3 rotation matrix using 'xyz' convention.
        Position vector is the translation components (from the last column)
        """
        assert matrix.shape == (4, 4), "Matrix must be 4x4"
        rotation_matrix = matrix[:3, :3]
        euler_angles = R.from_matrix(rotation_matrix).as_euler('xyz', degrees=False)
        position = matrix[:3, 3]  # Translation vector
        return euler_angles, position

    def pose_to_matrix(self, euler_angles: np.ndarray, position: np.ndarray):
        """
        Reconstructs a 4x4 view matrix from Euler angles and position.
        """
        assert euler_angles.shape == (3,) and position.shape == (3,), "Vectors must be 3D"
        matrix = np.eye(4)
        rotation_matrix = R.from_euler('xyz', euler_angles, degrees=False).as_matrix()
        matrix[:3, :3] = rotation_matrix
        matrix[:3, 3] = position
        return matrix

    def update(self, matrix: np.ndarray):
        """Update history with a new matrix and train models if needed."""
        rotation, position = self.matrix_to_pose(matrix)
        self.rotation_history.append(rotation)
        self.position_history.append(position)
        self.counter += 1

        if len(self.rotation_history) > self.history_size:
            self.rotation_history.pop(0)
            self.position_history.pop(0)

        if len(self.rotation_history) >= 2:
            self._train_models()

    def _train_models(self):
        X = np.arange(len(self.rotation_history)).reshape(-1, 1)
        rot_hist = np.array(self.rotation_history)
        pos_hist = np.array(self.position_history)

        for i in range(3):
            self.rotation_model[i].fit(X, rot_hist[:, i])
            self.position_model[i].fit(X, pos_hist[:, i])

    def predict(self):
        """Predict the viewport matrix `steps_ahead` steps into the future."""
        if len(self.rotation_history) < 2:
            raise ValueError("Not enough history to predict.")

        future_index = len(self.rotation_history) + self.steps_ahead - 1
        x_future = np.array([[future_index]])

        rot_pred = np.array([model.predict(x_future)[0] for model in self.rotation_model])
        pos_pred = np.array([model.predict(x_future)[0] for model in self.position_model])

        return self.pose_to_matrix(rot_pred, pos_pred)


if __name__ == '__main__':
    predictor = ViewportPredictor(history_size=5)
    ground_truth = []

    for i in range(25):
        mat = np.eye(4)
        mat[:3, 3] += i * 0.1  # Simulated forward translation
        noise_rotation = R.from_euler('xyz', np.random.randn(3) * 0.01).as_matrix()
        mat[:3, :3] = noise_rotation @ mat[:3, :3]  # Apply small random rotation
        mat[3, 3] = 1.0

        predictor.update(mat)
        ground_truth.append(mat.copy())

        if i >= 10:
            steps_ahead = 10
            pred_matrix = predictor.predict()
            true_matrix = ground_truth[i - steps_ahead + 1]

            print(f"Predicted Matrix for step {i+1} (steps_ahead={steps_ahead}):\n{np.round(pred_matrix, 3)}")
            print(f"Ground Truth Matrix for step {i+1}:\n{np.round(true_matrix, 3)}")

            pred_error = mean_squared_error(true_matrix.flatten(), pred_matrix.flatten())
            prev_matrix = ground_truth[i - steps_ahead]  # simulate using previous as prediction
            prev_error = mean_squared_error(true_matrix.flatten(), prev_matrix.flatten())

            print(f"Prediction Error (MSE): {pred_error:.6f}")
            print(f"Previous Viewport Error (MSE): {prev_error:.6f}\n")
