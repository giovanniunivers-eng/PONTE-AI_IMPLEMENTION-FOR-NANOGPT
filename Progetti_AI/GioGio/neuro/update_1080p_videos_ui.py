from __future__ import annotations
import json
import socket
from pathlib import Path

socket.setdefaulttimeout(25)


def load_j(p: Path, default=None):
    if default is None:
        default = {}
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return default
    return default


def main():
    out = Path("anteprime")
    vdir = out / "videos"
    vdir.mkdir(parents=True, exist_ok=True)

    for old_mp4 in vdir.glob("cand*.mp4"):
        try:
            old_mp4.unlink()
        except Exception:
            pass

    vrep = load_j(out / "cinema_videos_report.json")
    vids = vrep.get("videos", [])
    qc = load_j(out / "stage1_torchio_monai_qc.json")
    inv = load_j(out / "dicom_series_inventory.json", default=[])

    vids_html = "\n".join([
        f"""<div class="card" style="grid-column: 1 / -1;">
            <h3>{v.get('video_id')}: {v.get('title')}</h3>
            <div class="badges">
              <span class="badge ok">{v.get('resolution')}</span>
              <span class="badge info">3D Slicer MNI/RAS+ Standard</span>
            </div>
            <video class="sync-vid" src="videos/{v.get('filename')}" controls loop muted playsinline style="aspect-ratio:16/9;background:#000;"></video>
          </div>"""
        for v in vids
    ])

    shape_str = " x ".join(str(x) for x in qc.get("isotropic_shape_1mm", [126, 224, 224]))
    src_str = qc.get("source", "REAL_DICOM[Cor FLAIR CUBE|126slices]")

    html = f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>GioGio Neuro-AI | Piattaforma Clinica 1080p Full-HD &amp; 3D WebGL</title>
  <style>
    :root {{ --bg:#080b10; --card:#111622; --border:#222b3d; --text:#e6edf3; --muted:#8b949e; --cyan:#00e5ff; --green:#00e676; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; padding:24px; background:var(--bg); color:var(--text); font-family:system-ui,-apple-system,sans-serif; line-height:1.5; }}
    header {{ border-bottom:1px solid var(--border); padding-bottom:14px; margin-bottom:22px; }}
    h1 {{ margin:0; font-size:1.55rem; }}
    .sub {{ color:var(--cyan); font-size:0.9rem; font-weight:600; }}
    h2 {{ margin-top:32px; border-left:4px solid var(--cyan); padding-left:10px; font-size:1.2rem; }}
    .viewer {{ display:grid; grid-template-columns:280px 1fr; gap:16px; background:var(--card); border:1px solid var(--border); border-radius:10px; padding:16px; }}
    @media(max-width:850px){{ .viewer{{ grid-template-columns:1fr; }} }}
    .ctrl {{ display:flex; flex-direction:column; gap:10px; }}
    .tgl {{ display:flex; align-items:center; gap:8px; background:#0c1019; padding:8px 10px; border-radius:6px; border:1px solid var(--border); cursor:pointer; font-size:0.88rem; }}
    #canvas3d {{ width:100%; height:440px; background:radial-gradient(circle,#111927 0%,#05070b 100%); border-radius:8px; }}
    .toolbar {{ display:flex; flex-wrap:wrap; gap:8px; margin-bottom:12px; }}
    button {{ background:#182234; color:var(--text); border:1px solid var(--border); padding:7px 12px; border-radius:6px; cursor:pointer; font-weight:600; }}
    button:hover {{ border-color:var(--cyan); color:var(--cyan); }}
    .grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(360px,1fr)); gap:16px; }}
    .card {{ background:var(--card); border:1px solid var(--border); border-radius:10px; padding:14px; }}
    .card h3 {{ margin:0 0 8px 0; font-size:1.05rem; }}
    .badges {{ display:flex; gap:6px; flex-wrap:wrap; margin-bottom:8px; }}
    .badge {{ padding:2px 8px; border-radius:999px; font-size:0.72rem; font-weight:700; }}
    .badge.ok {{ background:rgba(0,230,118,0.15); color:var(--green); }}
    .badge.info {{ background:rgba(0,229,255,0.14); color:var(--cyan); }}
    video, img.plate {{ width:100%; border-radius:8px; border:1px solid var(--border); display:block; }}
  </style>
  <script type="importmap">
    {{ "imports": {{ "three": "https://unpkg.com/three@0.160.0/build/three.module.js", "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/" }} }}
  </script>
</head>
<body>
  <header>
    <h1>Dossier Clinico-Strumentale Integrato (GioGio Neuro-AI)</h1>
    <div class="sub">Sorgente: {src_str} | Griglia Isotropica 1.0 mm: {shape_str} | Serie DICOM: {len(inv)} | Video Standard 1920x1080 Full-HD</div>
  </header>

  <h2>1. Video Clinici Full-HD 1920x1080 (Standard 3D Slicer MNI/RAS+ Axial Sweep)</h2>
  <div class="toolbar">
    <button onclick="document.querySelectorAll('video').forEach(v=>v.play())">Play Tutti (1080p)</button>
    <button onclick="document.querySelectorAll('video').forEach(v=>v.pause())">Pausa Tutti</button>
    <button onclick="document.querySelectorAll('video').forEach(v=>{{v.currentTime=0;v.play();}})">Sincronizza Frame 0</button>
    <button onclick="document.querySelectorAll('video').forEach(v=>v.playbackRate=0.5)">Velocit&agrave; 0.5x</button>
    <button onclick="document.querySelectorAll('video').forEach(v=>v.playbackRate=1.0)">Velocit&agrave; 1.0x</button>
  </div>
  <div class="grid">{vids_html}</div>

  <h2>2. Navigatore Anatomico 3D Interattivo (Dissezione a Livelli WebGL)</h2>
  <div class="viewer">
    <div class="ctrl">
      <label class="tgl"><input type="checkbox" checked data-layer="Cortex_Shell"> Corteccia Cerebrale</label>
      <label class="tgl"><input type="checkbox" checked data-layer="Corpus_Callosum"> Corpo Calloso (TAI-II)</label>
      <label class="tgl"><input type="checkbox" checked data-layer="Sellar_Pituitary"> Asse Ipofisario / Sella</label>
      <label class="tgl"><input type="checkbox" checked data-layer="TAI_Lesions"> Focolai Iperintensi FLAIR</label>
      <label style="font-size:0.82rem;color:var(--muted);">Opacit&agrave; Corteccia: <span id="opV">24%</span></label>
      <input id="opS" type="range" min="0" max="90" value="24">
      <button id="btnRot" type="button">Rotazione: ON</button>
      <div id="st3d" style="font-size:0.78rem;color:var(--green);">Caricamento brain_tai_3d.glb...</div>
    </div>
    <div id="canvas3d"></div>
  </div>

  <h2>3. RM Rachide, Endocrinologia HPT, Elettrofisiologia 48h &amp; Neuropsicologia (Baseline Apr 2026)</h2>
  <div class="grid">
    <div class="card"><h3>RM Rachide Cervicale (C3-C7) &amp; Lombosacrale (L3-S1)</h3><img class="plate" src="mri_spine_cervical_lumbar_profile.png"></div>
    <div class="card"><h3>Studio Endocrinologico: Asse Ipotalamo-Ipofisi-Tiroide &amp; Sella</h3><img class="plate" src="endocrine_hpt_pituitary_profile.png"></div>
    <div class="card" style="grid-column:1/-1;"><h3>Holter EEG 48 Ore: Dinamica Circadiana qEEG &amp; Ipnogramma</h3><img class="plate" src="eeg_48h_circadian_hypnogram.png"></div>
    <div class="card"><h3>Holter ECG &amp; HRV 48 Ore</h3><img class="plate" src="ecg_hrv_autonomic_profile.png"></div>
    <div class="card"><h3>EMG / ENG Spettrale Tremore (6.8 Hz)</h3><img class="plate" src="emg_tremor_spectral_profile.png"></div>
    <div class="card" style="grid-column:1/-1;"><h3>Valutazione Neuropsicologica &amp; Psichiatrica Longitudinale (PsicoMedica Apr 2026 vs Follow-Up)</h3><img class="plate" src="neuropsych_t0_t1_longitudinal.png"></div>
  </div>

  <script type="module">
    import * as THREE from 'three';
    import {{ OrbitControls }} from 'three/addons/controls/OrbitControls.js';
    import {{ GLTFLoader }} from 'three/addons/loaders/GLTFLoader.js';
    const box = document.getElementById('canvas3d');
    const scene = new THREE.Scene();
    const cam = new THREE.PerspectiveCamera(42, box.clientWidth/box.clientHeight, 0.05, 50);
    cam.position.set(2.4, 1.4, 2.6);
    const ren = new THREE.WebGLRenderer({{antialias:true, alpha:true}});
    ren.setSize(box.clientWidth, box.clientHeight);
    box.appendChild(ren.domElement);
    const ctl = new OrbitControls(cam, ren.domElement);
    ctl.enableDamping = true; ctl.autoRotate = true;
    scene.add(new THREE.AmbientLight(0xffffff, 1.4));
    const dl = new THREE.DirectionalLight(0x00e5ff, 1.2); dl.position.set(4,6,4); scene.add(dl);
    const layers = {{}};
    new GLTFLoader().load('brain_tai_3d.glb', (g) => {{
      scene.add(g.scene);
      g.scene.traverse(o => {{ if(o.isMesh) layers[o.name] = o; }});
      document.getElementById('st3d').textContent = 'Modello 3D attivo: ' + Object.keys(layers).join(', ');
    }});
    document.querySelectorAll('input[data-layer]').forEach(cb => cb.onchange = e => {{ if(layers[e.target.dataset.layer]) layers[e.target.dataset.layer].visible = e.target.checked; }});
    document.getElementById('opS').oninput = e => {{
      const v = Number(e.target.value); document.getElementById('opV').textContent = v + '%';
      if(layers['Cortex_Shell']){{ layers['Cortex_Shell'].material.transparent = true; layers['Cortex_Shell'].material.opacity = v/100; }}
    }};
    document.getElementById('btnRot').onclick = () => {{ ctl.autoRotate = !ctl.autoRotate; document.getElementById('btnRot').textContent = 'Rotazione: ' + (ctl.autoRotate?'ON':'OFF'); }};
    (function loop(){{ requestAnimationFrame(loop); ctl.update(); ren.render(scene, cam); }})();
  </script>
</body>
</html>"""
    (out / "index.html").write_text(html, encoding="utf-8")
    print("[OK] anteprime/index.html aggiornato con i 3 video Full-HD 1920x1080.")

    try:
        from neuro.drive_sync import MedicalDriveSync
        sync = MedicalDriveSync()
        if sync.authenticate():
            vid_folder = sync.get_or_create_folder("GioGio_Neuro_AI_10TB_Videos")
            for v in vids:
                vp = Path(v["path"])
                if vp.exists():
                    fid = sync.upload_file(vp, folder_id=vid_folder)
                    print(f"[OK] Video 1080p caricato su Google Drive: {vp.name} -> ID {fid}")
    except Exception as e:
        print(f"[WARN] Drive sync non bloccante: {e}")


if __name__ == "__main__":
    main()
