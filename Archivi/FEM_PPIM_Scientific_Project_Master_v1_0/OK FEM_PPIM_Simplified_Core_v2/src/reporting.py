from __future__ import annotations
from pathlib import Path
import json
from .io import write_json,sha256_file

DISCLAIMER='Research concordance output; not a clinical diagnosis or an automated causal attribution.'

def write_concordance_report(out:Path,*,protocol,integrity,prediction,imaging,concordance,holdout=None,function=None,classification=None):
    obj={
      'report_type':'PPIM_DMRI_RESEARCH_CONCORDANCE_REPORT',
      'disclaimer':DISCLAIMER,
      'protocol':protocol,'integrity':integrity,'prediction':prediction,'imaging':imaging,'concordance':concordance,
      'holdout':holdout if holdout is not None else {'status':'LOCKED_NOT_UNBLINDED'},
      'function':function if function is not None else {'status':'LOCKED_NOT_UNBLINDED'},
      'classification':classification or 'NOT_ASSIGNED',
      'prohibited_statement':'This report must not state traumatic lesion confirmed based on PPIM/dMRI concordance alone.'
    }
    write_json(out,obj);return {'path':str(out),'sha256':sha256_file(out)}
