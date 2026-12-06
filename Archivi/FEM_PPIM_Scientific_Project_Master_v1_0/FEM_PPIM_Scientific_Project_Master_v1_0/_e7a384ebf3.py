from __future__ import annotations
from dataclasses import dataclass
from pathlib import Path
import json,pickle
import numpy as np
from sklearn.gaussian_process import GaussianProcessRegressor
from sklearn.gaussian_process.kernels import RBF, Matern, ConstantKernel, WhiteKernel
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler
from .pod import PODModel
from .controller import TRAINING_IDS, VALIDATION_IDS, load_run_input
from .io import write_json,sha256_file

NECKS=('Low','Mid','High')
FEATURE_NAMES=('mass_kg','velocity_ms','pressure_atm','theta_vertical_deg','phi_lateral_deg','contact_y_mm','contact_z_mm','neck_Low','neck_Mid','neck_High')

def feature_vector(run: dict) -> np.ndarray:
    b=run['ball']; g=run['impact_geometry']; neck=run['neck']['state']
    if neck not in NECKS: raise ValueError(f'unknown neck state {neck}')
    return np.array([b['mass_kg'],b['velocity_ms'],b['pressure_atm'],g['theta_vertical_deg'],g['phi_lateral_deg'],g['contact_y_mm'],g['contact_z_mm'],*(1.0 if neck==n else 0.0 for n in NECKS)],float)

def feature_matrix(root: Path, run_ids) -> np.ndarray:
    return np.vstack([feature_vector(load_run_input(root,rid)) for rid in run_ids])

def load_field_stack(root: Path, run_ids, field_name: str) -> tuple[np.ndarray,tuple[int,...]]:
    arrays=[]; shape=None
    for rid in run_ids:
        p=Path(root)/'runs'/rid/'derived'/'fields'/f'{field_name}.npy'
        if not p.exists(): raise FileNotFoundError(p)
        a=np.load(p)
        if shape is None: shape=a.shape
        if a.shape!=shape: raise ValueError(f'field shape mismatch {rid}: {a.shape} != {shape}')
        arrays.append(np.asarray(a,float).ravel())
    return np.vstack(arrays),shape

@dataclass
class FieldSurrogate:
    field_name: str
    field_shape: tuple[int,...]
    scaler: StandardScaler
    pod: PODModel
    gps: list[GaussianProcessRegressor]
    kernel_family: str
    cv_rmse: float

    def predict_coeff(self,X,return_std=False):
        Xs=self.scaler.transform(np.asarray(X,float)); means=[]; stds=[]
        for gp in self.gps:
            if return_std:
                m,s=gp.predict(Xs,return_std=True); means.append(m); stds.append(s)
            else: means.append(gp.predict(Xs))
        M=np.stack(means,axis=1)
        if return_std: return M,np.stack(stds,axis=1)
        return M
    def reconstruct(self,X):
        A=self.predict_coeff(X); return self.pod.inverse_transform(A).reshape((len(A),)+self.field_shape)

@dataclass
class SurrogateBundle:
    feature_names: tuple[str,...]
    run_ids: tuple[str,...]
    fields: dict[str,FieldSurrogate]


def _kernel_candidates(n_features:int):
    base=ConstantKernel(1.0,(1e-2,1e2))
    noise=WhiteKernel(1e-5,(1e-9,1e-1))
    return {
      'RBF': base*RBF(length_scale=np.ones(n_features),length_scale_bounds=(1e-2,1e2))+noise,
      'Matern32': base*Matern(length_scale=np.ones(n_features),length_scale_bounds=(1e-2,1e2),nu=1.5)+noise,
    }

def _cv_score(X,Y,kernel,seed=20261028):
    k=min(5,len(X)); cv=KFold(n_splits=k,shuffle=True,random_state=seed); errs=[]
    for tr,te in cv.split(X):
        for j in range(Y.shape[1]):
            gp=GaussianProcessRegressor(kernel=kernel,normalize_y=True,n_restarts_optimizer=0,random_state=seed)
            gp.fit(X[tr],Y[tr,j]); pred=gp.predict(X[te]); denom=np.std(Y[tr,j]) or 1.0
            errs.extend(((pred-Y[te,j])/denom).tolist())
    return float(np.sqrt(np.mean(np.square(errs))))

def fit_field_surrogate(root: Path, field_name: str, variance_target=0.95, seed=20261028) -> FieldSurrogate:
    Xraw=feature_matrix(root,TRAINING_IDS); scaler=StandardScaler().fit(Xraw); X=scaler.transform(Xraw)
    F,shape=load_field_stack(root,TRAINING_IDS,field_name); pod=PODModel(variance_target).fit(F); Y=pod.transform(F)
    candidates=_kernel_candidates(X.shape[1]); scores={k:_cv_score(X,Y,v,seed) for k,v in candidates.items()}; family=min(scores,key=scores.get); kernel=candidates[family]
    gps=[]
    for j in range(Y.shape[1]):
        gp=GaussianProcessRegressor(kernel=kernel,normalize_y=True,n_restarts_optimizer=1,random_state=seed)
        gp.fit(X,Y[:,j]); gps.append(gp)
    return FieldSurrogate(field_name,shape,scaler,pod,gps,family,scores[family])

def fit_bundle(root: Path, fields=('MPS','MPSR','AFS'),variance_target=0.95,seed=20261028) -> SurrogateBundle:
    return SurrogateBundle(FEATURE_NAMES,TRAINING_IDS,{f:fit_field_surrogate(root,f,variance_target,seed) for f in fields})

def save_bundle(bundle: SurrogateBundle,path: Path) -> Path:
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(pickle.dumps(bundle,protocol=pickle.HIGHEST_PROTOCOL));return path

def load_bundle(path: Path) -> SurrogateBundle: return pickle.loads(Path(path).read_bytes())

def freeze_manifest(bundle_path: Path,bundle: SurrogateBundle,out: Path) -> dict:
    obj={"status":"FROZEN_BEFORE_VALIDATION","bundle_path":str(bundle_path),"bundle_sha256":sha256_file(bundle_path),"training_run_ids":list(bundle.run_ids),"validation_run_ids":list(VALIDATION_IDS),"feature_names":list(bundle.feature_names),"fields":{k:{"pod_k":v.pod.k_,"pod_variance_explained":float(v.pod.explained_ratio_.sum()),"kernel_family":v.kernel_family,"cv_rmse_normalized":v.cv_rmse,"field_shape":list(v.field_shape)} for k,v in bundle.fields.items()}}
    write_json(out,obj);return obj
