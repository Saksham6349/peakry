"""
AutoClip AI — Streamlit Entrypoint
Forwards directly to autoclip_ui/app.py for Streamlit Community Cloud and local execution.
"""
import sys
import runpy
from pathlib import Path

# Add project root to sys.path
root_dir = Path(__file__).parent.resolve()
if str(root_dir) not in sys.path:
    sys.path.insert(0, str(root_dir))

# Run autoclip_ui/app.py
runpy.run_path(str(root_dir / "autoclip_ui" / "app.py"), run_name="__main__")
