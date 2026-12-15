"""Open the existing Streamlit dashboard in a dedicated desktop window."""
import multiprocessing
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time
import urllib.request

def server(port):
    # Frozen installs can be mistaken for a Streamlit development checkout.
    os.environ["STREAMLIT_GLOBAL_DEVELOPMENT_MODE"] = "false"
    if sys.stdout is None or sys.stderr is None:
        log = open(Path.cwd() / "server.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log
    from streamlit.web import cli
    root = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    sys.argv = ["streamlit", "run", str(root / "app.py"), "--server.address=127.0.0.1", f"--server.port={port}", "--server.headless=true", "--global.developmentMode=false", "--browser.gatherUsageStats=false", "--server.fileWatcherType=none"]
    cli.main()

def main():
    import webview
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    home = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "CampaignDoctor"
    home.mkdir(parents=True, exist_ok=True)
    os.chdir(home)
    cmd = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, str(Path(__file__).resolve())]
    log = (home / "server.log").open("w", encoding="utf-8")
    proc = subprocess.Popen(cmd + ["--server", str(port)], stdout=log, stderr=log, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    url = f"http://127.0.0.1:{port}"
    try:
        for _ in range(120):
            if proc.poll() is not None:
                raise RuntimeError(f"Dashboard stopped. See {home / 'server.log'}")
            try:
                with urllib.request.urlopen(url + "/_stcore/health", timeout=1) as response:
                    if response.status == 200:
                        break
            except OSError:
                time.sleep(.5)
        else:
            raise RuntimeError("Dashboard did not start.")
        window = webview.create_window("CampaignDoctor", url, width=1280, height=850, min_size=(800, 600))
        webview.settings["ALLOW_DOWNLOADS"] = True
        webview.start()
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
        log.close()

if __name__ == "__main__":
    multiprocessing.freeze_support()
    if len(sys.argv) == 3 and sys.argv[1] == "--server":
        server(int(sys.argv[2]))
    else:
        try:
            main()
        except Exception as exc:
            import ctypes
            if os.name == "nt":
                ctypes.windll.user32.MessageBoxW(None, str(exc), "CampaignDoctor", 0x10)
            else:
                raise
