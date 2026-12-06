import numpy as np,pytest
from femppim.interface_core import InterfaceSession,InterfaceState,harmonic_concordance,conjunction_mask,dice,jaccard,tract_fingerprint

def test_state_machine_enforces_order():
    s=InterfaceSession(); assert s.capabilities()['view_ppim']; assert not s.capabilities()['view_dmri']
    with pytest.raises(RuntimeError): s.transition(InterfaceState.C)
    s.transition(InterfaceState.D);s.transition(InterfaceState.C);assert s.capabilities()['view_concordance'];assert not s.capabilities()['view_holdout']
    s.transition(InterfaceState.H);assert s.capabilities()['view_holdout'];s.transition(InterfaceState.F);assert s.capabilities()['view_function']

def test_harmonic_concordance_requires_both_modalities():
    b=np.array([1.,1.,0.]);d=np.array([1.,0.,1.]);c=harmonic_concordance(b,d);assert c[0]>.99;assert c[1]<1e-12;assert c[2]<1e-12

def test_conjunction_quality_and_overlap():
    b=np.array([.95,.95,.5]);d=np.array([.96,.2,.99]);q=np.array([1,1,0]);m=conjunction_mask(b,d,q);assert m.tolist()==[True,False,False];assert dice(m,m)==1;assert jaccard(m,m)==1

def test_fingerprint_median():
    r=tract_fingerprint([{'tract':'CC','biomechanical_percentile':98,'dmri_percentile':95,'functional_percentile':90}]);assert r[0]['network_concordance_median']==95
