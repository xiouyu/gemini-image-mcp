"""印出要貼進 claude_desktop_config.json 的設定（由 setup.bat 呼叫）。"""
import json
import os
import shutil
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
agy = shutil.which("agy") or str(Path(os.environ.get("LOCALAPPDATA", "")) / "agy" / "bin" / "agy.exe")
if not Path(agy).is_file():
    print("!! agy CLI not found. Install it first: https://antigravity.google/docs/cli/install")
    agy = r"C:\Users\YOUR_NAME\AppData\Local\agy\bin\agy.exe"

block = {
    "gemini-image": {
        "command": sys.executable,
        "args": [str(here / "server.py")],
        "env": {"AGY_PATH": agy},
    }
}
print(json.dumps(block, indent=2)[1:-1].strip("\n"))
