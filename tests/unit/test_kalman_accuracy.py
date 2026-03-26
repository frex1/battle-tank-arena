import unittest
import numpy as np
from src.core.kalman_filter import TankKalmanFilter

class TestKalmanAccuracy(unittest.TestCase):
    def setUp(self):
        self.kf = TankKalmanFilter(dt=0.1)
        self.kf.x = np.array([0, 0, 10, 0]) # Starting at origin, moving East at 10u/s

    def test_linear_prediction(self):
        """Tests if the filter accurately predicts a straight line."""
        # Update with a noisy measurement
        self.kf.update(np.array([1.1, 0.1]))
        
        # Predict 1 step ahead (dt=0.1)
        prediction = self.kf.predict()
        
        # We expect x to be roughly 1.1 + (velocity * 0.1)
        self.assertAlmostEqual(prediction[0], 2.1, delta=0.5)

    def test_convergence(self):
        """Tests if uncertainty (P matrix) decreases after multiple updates."""
        initial_uncertainty = np.trace(self.kf.P)
        
        for i in range(5):
            self.kf.update(np.array([i * 1.0, 0]))
            self.kf.predict()
            
        final_uncertainty = np.trace(self.kf.P)
        self.assertLess(final_uncertainty, initial_uncertainty)

if __name__ == '__main__':
    unittest.main()