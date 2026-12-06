import numpy as np
from PIL import Image
from pathlib import Path
from neuro.mpr_reconstructor import MPRReconstructor

# Simulazione fantoccio geometrico anisotropico
vol = np.full((185, 512, 512), -1000, dtype=np.int16) # Aria
vol[:, 100:412, 100:412] = 40  # Parenchima
vol[:, 200:312, 200:312] = 1000 # Osso/Contrasto
vol[70:120, 230:280, 230:280] = 15 # Ventricoli (CSF)

r = MPRReconstructor(vol, spacing=(0.625, 0.338, 0.338))

ax = r.apply_preset(r.get_axial(95), 'brain')
cor = r.apply_preset(r.get_coronal(256), 'brain')
sag = r.apply_preset(r.get_sagittal(256), 'brain')

Path('anteprime').mkdir(exist_ok=True)
Image.fromarray(ax).save('anteprime/mpr_axial.png')
Image.fromarray(cor).save('anteprime/mpr_coronal.png')
Image.fromarray(sag).save('anteprime/mpr_sagittal.png')
print('[IMMAGINI SALVATE] anteprime/mpr_axial.png, anteprime/mpr_coronal.png, anteprime/mpr_sagittal.png')
