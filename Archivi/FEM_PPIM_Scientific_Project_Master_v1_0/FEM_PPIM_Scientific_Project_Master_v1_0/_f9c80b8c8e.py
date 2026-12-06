from __future__ import annotations
import numpy as np

class PODModel:
    def __init__(self, variance_target=0.95): self.variance_target=variance_target
    def fit(self, X):
        X=np.asarray(X,float)
        if X.ndim!=2: raise ValueError('X must be samples x features')
        self.mean_=X.mean(axis=0); Z=X-self.mean_
        U,S,Vt=np.linalg.svd(Z,full_matrices=False)
        var=S**2; ratio=var/var.sum() if var.sum()>0 else np.ones_like(var)/len(var)
        k=int(np.searchsorted(np.cumsum(ratio),self.variance_target)+1)
        self.components_=Vt[:k]; self.explained_ratio_=ratio[:k]; self.k_=k
        return self
    def transform(self,X): return (np.asarray(X,float)-self.mean_) @ self.components_.T
    def inverse_transform(self,A): return np.asarray(A,float) @ self.components_ + self.mean_
