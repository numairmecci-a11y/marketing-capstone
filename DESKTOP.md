# CampaignDoctor desktop
The optional Windows edition opens the existing dashboard inside a dedicated PyWebView window, using a loopback-only Streamlit server. It does not require an external browser. Windows WebView2 must be installed (usually included on Windows 11). The original course-approved core remains unchanged; the desktop dependencies require instructor approval if used as the assessed implementation.

## Run from source
Install Python 3.12, extract the repository ZIP, and double-click Launch CampaignDoctor.bat. The first run installs dependencies using internet access. Later runs can use the installed environment by running desktop_launcher.py with .desktop-venv/Scripts/pythonw.exe.

## Packaged Windows build
Open GitHub Actions > Windows desktop > latest successful run > Artifacts > CampaignDoctor-Windows. Download and extract the entire ZIP, then double-click CampaignDoctor.exe. Keep its companion files together. The build is unsigned. The workflow builds and runs core tests but does not certify interactive Windows UI behavior. Verify sample data, CSV uploads, exports, budget slider and saved history on a Windows machine before relying on it.

History and logs live under %LOCALAPPDATA%/CampaignDoctor. Data is processed locally. Closing the window stops its server.
