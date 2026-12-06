import math
from femppim.geometry import direction_unit_vector, velocity_vector, kinetic_energy_j, momentum_kg_m_s

def test_direction_unit():
    v=direction_unit_vector(15,0)
    assert abs(sum(x*x for x in v)-1)<1e-12
    assert v[0]<0 and v[2]>0

def test_vector_speed():
    v=velocity_vector(22,15,4)
    assert abs(math.sqrt(sum(x*x for x in v))-22)<1e-10

def test_physics():
    assert kinetic_energy_j(.43,20)==86
    assert momentum_kg_m_s(.43,20)==8.6
