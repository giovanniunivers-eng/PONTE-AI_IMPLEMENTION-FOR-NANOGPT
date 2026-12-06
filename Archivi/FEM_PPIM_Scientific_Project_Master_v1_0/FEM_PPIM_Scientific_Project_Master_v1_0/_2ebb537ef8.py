import numpy as np
from femppim.endpoints import csdm, hotspot_mask, compute_field_endpoints

def test_csdm():
    a=np.array([0,.1,.2,.3])
    assert csdm(a,.15)==.5

def test_hotspot_fraction():
    a=np.arange(100,dtype=float)
    m=hotspot_mask(a,.10)
    assert m.sum()==10

def test_endpoints():
    e=compute_field_endpoints(np.linspace(0,.3,100))
    assert '0.15' in e['csdm']
