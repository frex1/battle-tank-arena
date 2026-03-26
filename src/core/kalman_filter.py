import numpy as np
from typing import Tuple, Dict

class TankKalmanFilter:
    def __init__(self, dt: float = 0.1):
        # State vector [x, y, vx, vy]
        self.x = np.zeros(4)
        
        # State transition matrix
        self.F = np.array([
            [1, 0, dt, 0],
            [0, 1, 0, dt],
            [0, 0, 1, 0],
            [0, 0, 0, 1]
        ])
        
        # Measurement matrix (we only observe x and y)
        self.H = np.array([
            [1, 0, 0, 0],
            [0, 1, 0, 0]
        ])
        
        # Covariance matrices (Tuned for Battle Tank Arena physics)
        self.P = np.eye(4) * 500.0  # Initial uncertainty
        self.R = np.eye(2) * 0.1    # Measurement noise
        self.Q = np.eye(4) * 0.01   # Process noise
        
    def predict(self) -> np.ndarray:
        """Projects the state forward in time."""
        self.x = np.dot(self.F, self.x)
        self.P = np.dot(np.dot(self.F, self.P), self.F.T) + self.Q
        return self.x

    def update(self, measurement: np.ndarray):
        """Updates the state with a new position observation [x, y]."""
        y = measurement - np.dot(self.H, self.x)  # Innovation
        S = np.dot(self.H, np.dot(self.P, self.H.T)) + self.R
        K = np.dot(np.dot(self.P, self.H.T), np.linalg.inv(S)) # Kalman Gain
        
        self.x = self.x + np.dot(K, y)
        self.P = self.P - np.dot(np.dot(K, self.H), self.P)

    def get_estimate(self) -> Tuple[np.ndarray, np.ndarray]:
        """Returns (position_vector, velocity_vector)."""
        return self.x[:2], self.x[2:]