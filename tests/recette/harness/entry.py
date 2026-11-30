# Executed by QGIS through "--code": exec'd in the console namespace (no __file__), so paths come
# from env vars.
import os
import sys

sys.path.insert(0, os.environ["RECETTE_HOME"])

from harness.core import start  # noqa: E402

start()
