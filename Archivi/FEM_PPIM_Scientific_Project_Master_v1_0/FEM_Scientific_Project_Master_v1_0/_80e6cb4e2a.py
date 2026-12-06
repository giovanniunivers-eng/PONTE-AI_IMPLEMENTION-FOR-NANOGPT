import numpy as np
from femppim.validation_metrics import score_field

def test_score_field_identical():
    x=np.arange(27,dtype=float).reshape(3,3,3);m=score_field(x,x);assert m['p95_relative_error']==0;assert abs(m['spatial_correlation']-1)<1e-12;assert m['top_10_dice']==1
