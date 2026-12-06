import numpy as np
from femppim.pod import PODModel
from femppim.ppim import exceedance_probability, consensus_rank

def test_pod_reconstruction():
    rng=np.random.default_rng(0); X=rng.normal(size=(20,8))
    p=PODModel(.95).fit(X); X2=p.inverse_transform(p.transform(X))
    assert X2.shape==X.shape
    assert p.k_<=8

def test_ppim_shapes():
    f=np.zeros((5,3,4)); f[0,:,0]=1
    p=exceedance_probability(f,.5)
    assert p.shape==(3,4)
    c=consensus_rank([p,p,p])
    assert c.shape==p.shape
