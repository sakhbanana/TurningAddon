"""Package init for the turning operations.

Makes sure the LibLathe bundled with this addon is the one that gets
imported, even when another liblathe is present in site-packages.
"""

import os
import sys

_liblathe_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "LibLathe")

if _liblathe_path in sys.path:
    sys.path.remove(_liblathe_path)
sys.path.insert(0, _liblathe_path)

for _name in [_n for _n in list(sys.modules)
              if _n == "liblathe" or _n.startswith("liblathe.")]:
    _file = getattr(sys.modules[_name], "__file__", None) or ""
    if not _file.startswith(_liblathe_path):
        del sys.modules[_name]
