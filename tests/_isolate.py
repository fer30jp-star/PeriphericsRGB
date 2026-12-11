"""Keep tests independent from the user's real ~/.config/omnirgb (calibration, quirks, layouts)."""
import tempfile

import omnirgb.core.device as _device
import omnirgb.core.layout as _layout

_TMP = tempfile.mkdtemp(prefix="omnirgb-tests-")
_device.LEDMAPS_DIR = _TMP + "/ledmaps"
_device.QUIRKS_DIR = _TMP + "/quirks"
_layout.USER_LAYOUTS_DIR = _TMP + "/layouts"
_layout.load_layouts(force=True)
