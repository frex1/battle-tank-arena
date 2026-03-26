import numpy as np
from typing import Tuple, Optional

def get_distance(p1: np.ndarray, p2: np.ndarray) -> float:
    """Calculates Euclidean distance between two 2D points."""
    return float(np.linalg.norm(p1 - p2))

def get_angle_between(v1: np.ndarray, v2: np.ndarray) -> float:
    """Calculates the signed angle in degrees between two vectors."""
    dot = np.dot(v1, v2)
    det = v1[0] * v2[1] - v1[1] * v2[0]
    angle = np.arctan2(det, dot)
    return float(np.degrees(angle))

def normalize_vector(v: np.ndarray) -> np.ndarray:
    """Returns a unit vector. Returns zero vector if input is zero."""
    norm = np.linalg.norm(v)
    if norm == 0:
        return v
    return v / norm

def predict_intercept(
    target_pos: np.ndarray, 
    target_vel: np.ndarray, 
    bullet_origin: np.ndarray, 
    bullet_speed: float
) -> Optional[np.ndarray]:
    """
    Calculates the point where a bullet will hit a moving target.
    Uses the quadratic formula to solve for time 't'.
    """
    relative_pos = target_pos - bullet_origin
    
    # Quadratic coefficients: a*t^2 + b*t + c = 0
    a = np.dot(target_vel, target_vel) - bullet_speed**2
    b = 2 * np.dot(target_vel, relative_pos)
    c = np.dot(relative_pos, relative_pos)
    
    determinant = b**2 - 4*a*c
    
    if determinant < 0:
        return None  # Target is moving too fast to hit
    
    t1 = (-b + np.sqrt(determinant)) / (2*a)
    t2 = (-b - np.sqrt(determinant)) / (2*a)
    
    # Use the smallest positive time
    times = [t for t in [t1, t2] if t > 0]
    if not times:
        return None
        
    t = min(times)
    return target_pos + (target_vel * t)

def is_within_arc(
    origin: np.ndarray, 
    forward_vec: np.ndarray, 
    target_pos: np.ndarray, 
    arc_degrees: float
) -> bool:
    """Checks if a target is within a specific FOV arc from an origin."""
    target_vec = normalize_vector(target_pos - origin)
    angle = abs(get_angle_between(forward_vec, target_vec))
    return angle <= (arc_degrees / 2)