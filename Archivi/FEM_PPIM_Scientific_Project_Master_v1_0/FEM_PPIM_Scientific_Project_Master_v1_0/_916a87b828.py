from __future__ import annotations
import math
from typing import Tuple

def direction_unit_vector(theta_vertical_deg: float, phi_lateral_deg: float) -> Tuple[float,float,float]:
    """Protocol coordinate system: +x anterior, +y left, +z superior.
    Ball travels from anterior toward head => negative x; positive theta => ascending (+z).
    """
    th=math.radians(theta_vertical_deg); ph=math.radians(phi_lateral_deg)
    v=(-math.cos(th)*math.cos(ph), math.cos(th)*math.sin(ph), math.sin(th))
    n=math.sqrt(sum(x*x for x in v))
    return tuple(x/n for x in v)

def velocity_vector(speed: float, theta_vertical_deg: float, phi_lateral_deg: float):
    d=direction_unit_vector(theta_vertical_deg, phi_lateral_deg)
    return tuple(speed*x for x in d)

def kinetic_energy_j(mass_kg: float, speed_m_s: float) -> float:
    return 0.5*mass_kg*speed_m_s**2

def momentum_kg_m_s(mass_kg: float, speed_m_s: float) -> float:
    return mass_kg*speed_m_s
