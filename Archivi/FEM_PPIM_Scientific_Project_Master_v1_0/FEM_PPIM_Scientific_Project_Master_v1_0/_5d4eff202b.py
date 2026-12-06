from __future__ import annotations
from pathlib import Path
from xml.etree import ElementTree as ET
from xml.etree.ElementTree import Element, SubElement, tostring
from xml.dom import minidom
from .kinematics import displacement_and_rotation_series


def _pretty(elem: Element) -> str:
    rough=tostring(elem,encoding='utf-8')
    return minidom.parseString(rough).toprettyxml(indent='  ',encoding=None)


def _load_controller(parent, cid: int, times, values, *, name: str):
    lc=SubElement(parent,'load_controller',{'id':str(cid),'type':'loadcurve','name':name})
    SubElement(lc,'interpolate').text='LINEAR'
    SubElement(lc,'extend').text='CONSTANT'
    pts=SubElement(lc,'points')
    for t,v in zip(times,values): SubElement(pts,'point').text=f'{t:.9g},{v:.12g}'
    return lc


def febio_motion_fragment(kinematics_csv: Path, rigid_body_name: str, controller_id_start: int=1) -> str:
    """Create a FEBio XML fragment with six independent load controllers and rigid-body motion.

    Input time is ms and displacement mm. The Stage-B brain model must use matching mm-ms units,
    or the caller must explicitly apply a frozen conversion. Rotations are relative rotation-vector components in radians.
    """
    if controller_id_start < 1: raise ValueError('controller_id_start must be >=1')
    times,disp,rot=displacement_and_rotation_series(kinematics_csv)
    root=Element('febio_motion_fragment',{'units':'mm-ms-radian','source':str(kinematics_csv),'controller_id_start':str(controller_id_start)})
    loaddata=SubElement(root,'LoadData')
    values=[
        [d[0] for d in disp],[d[1] for d in disp],[d[2] for d in disp],
        [r[0] for r in rot],[r[1] for r in rot],[r[2] for r in rot],
    ]
    names=['tx','ty','tz','rx','ry','rz']; ids=list(range(controller_id_start,controller_id_start+6))
    for cid,name,val in zip(ids,names,values): _load_controller(loaddata,cid,times,val,name=name)
    bcs=SubElement(root,'Boundary')
    for cid,dof in zip(ids[:3],('x','y','z')):
        bc=SubElement(bcs,'rigid_bc',{'type':'rigid_displacement','name':f'prescribed_{dof}'})
        SubElement(bc,'rb').text=rigid_body_name; SubElement(bc,'dof').text=dof
        SubElement(bc,'value',{'lc':str(cid)}).text='1'; SubElement(bc,'relative').text='0'
    rotbc=SubElement(bcs,'rigid_bc',{'type':'rigid_rotation_vector','name':'prescribed_rotation_vector'})
    SubElement(rotbc,'rb').text=rigid_body_name
    for axis,cid in zip(('vx','vy','vz'),ids[3:]): SubElement(rotbc,axis,{'lc':str(cid)}).text='1'
    return _pretty(root)


def write_febio_motion_fragment(kinematics_csv: Path, out: Path, rigid_body_name: str, controller_id_start: int=1) -> Path:
    out=Path(out); out.parent.mkdir(parents=True,exist_ok=True)
    out.write_text(febio_motion_fragment(kinematics_csv,rigid_body_name,controller_id_start),encoding='utf-8')
    return out


def _max_load_controller_id(root: ET.Element) -> int:
    mx=0
    for e in root.findall('.//load_controller'):
        try: mx=max(mx,int(e.attrib.get('id','0')))
        except ValueError: pass
    return mx


def merge_motion_into_febio(base_feb: Path, kinematics_csv: Path, out_feb: Path, rigid_body_name: str) -> dict:
    """Merge load controllers + rigid BCs into a locked FEBio model XML.

    This function is deterministic and intentionally refuses if existing BC names collide. It does not alter Mesh or Material.
    """
    base_feb=Path(base_feb); out_feb=Path(out_feb)
    tree=ET.parse(base_feb); root=tree.getroot()
    start=_max_load_controller_id(root)+1
    frag=ET.fromstring(febio_motion_fragment(kinematics_csv,rigid_body_name,start))
    ld=root.find('LoadData')
    if ld is None: ld=SubElement(root,'LoadData')
    existing_ids={e.attrib.get('id') for e in ld.findall('load_controller')}
    for e in frag.find('LoadData'):
        if e.attrib.get('id') in existing_ids: raise RuntimeError('load controller ID collision after allocation')
        ld.append(e)
    bd=root.find('Boundary')
    if bd is None: bd=SubElement(root,'Boundary')
    existing_names={e.attrib.get('name') for e in bd if e.attrib.get('name')}
    for e in frag.find('Boundary'):
        if e.attrib.get('name') in existing_names: raise RuntimeError(f'boundary name collision: {e.attrib.get("name")}')
        bd.append(e)
    out_feb.parent.mkdir(parents=True,exist_ok=True)
    tree.write(out_feb,encoding='utf-8',xml_declaration=True)
    return {"controller_id_start":start,"controller_id_end":start+5,"rigid_body":rigid_body_name,"out":str(out_feb)}
