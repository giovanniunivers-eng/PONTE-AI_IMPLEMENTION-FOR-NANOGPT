# 3D Slicer scripted-module scaffold.
# This file intentionally contains no fake imaging or FEM data.
try:
    import slicer
    from slicer.ScriptedLoadableModule import ScriptedLoadableModule, ScriptedLoadableModuleWidget
except Exception:  # permits repository lint/import outside Slicer
    slicer=None
    class ScriptedLoadableModule: pass
    class ScriptedLoadableModuleWidget: pass

class PPIMResearchInterface(ScriptedLoadableModule):
    def __init__(self,parent=None):
        if parent is not None:
            super().__init__(parent); parent.title='PPIM Research Interface'; parent.categories=['Research']; parent.helpText='Research-only FEM/PPIM/dMRI concordance viewer.'

class PPIMResearchInterfaceWidget(ScriptedLoadableModuleWidget):
    def setup(self):
        if slicer is None: return
        super().setup()
        # Codex implementation target: use femppim.interface_core as the only state/concordance engine.
        # Do not unlock Holdout or Function panels outside legal transitions.
