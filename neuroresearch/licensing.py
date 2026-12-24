import os, json, uuid
from pathlib import Path
import requests
from PySide6.QtWidgets import QInputDialog, QMessageBox

def _app_dir():
    p = Path(os.getenv("APPDATA", str(Path.home()))) / "NeuroResearchAI"
    p.mkdir(parents=True, exist_ok=True)
    return p

def device_id():
    p = _app_dir() / "device_id.txt"
    if p.exists():
        value = p.read_text(encoding="utf-8").strip()
        if value: return value
    value = str(uuid.uuid4())
    p.write_text(value, encoding="utf-8")
    return value

def _license_path():
    return _app_dir() / "license.json"

def _read_key():
    p = _license_path()
    if not p.exists(): return ""
    try: return json.loads(p.read_text(encoding="utf-8")).get("license_key", "")
    except Exception: return ""

def _save_key(key):
    _license_path().write_text(json.dumps({"license_key": key.strip()}, ensure_ascii=False), encoding="utf-8")

def ensure_license(parent=None):
    """
    If NR_LICENSE_API_URL is not configured, allow local development.
    For a commercial release, set NR_LICENSE_API_URL to the HTTPS base URL.
    """
    base = os.getenv("NR_LICENSE_API_URL", "").strip().rstrip("/")
    if not base:
        return True  # local development mode; must be configured before public distribution
    key = _read_key()
    did = device_id()
    if key:
        try:
            r = requests.post(base + "/v1/validate",
                json={"license_key": key, "device_id": did}, timeout=(5, 12))
            if r.ok: return True
            if r.status_code not in (401, 403): 
                QMessageBox.critical(parent, "License server unavailable",
                    "The license server could not verify this license. Check your internet connection and try again.")
                return False
        except requests.RequestException:
            QMessageBox.critical(parent, "License server unavailable",
                "Could not connect to the license server. Connect to the internet and try again.")
            return False
    while True:
        entered, ok = QInputDialog.getText(parent, "Activate NeuroResearch AI",
            "Enter the license key supplied by the administrator:")
        if not ok: return False
        entered = entered.strip()
        if not entered:
            QMessageBox.warning(parent, "License required", "Enter a license key to continue.")
            continue
        try:
            r = requests.post(base + "/v1/activate",
                json={"license_key": entered, "device_id": did}, timeout=(5, 12))
            if r.ok:
                _save_key(entered)
                QMessageBox.information(parent, "Activation successful",
                    "Your NeuroResearch AI license is active on this computer.")
                return True
            detail = r.json().get("detail", "Activation failed.")
            QMessageBox.warning(parent, "Activation failed", str(detail))
        except requests.RequestException:
            QMessageBox.critical(parent, "License server unavailable",
                "Could not connect to the license server. Try again when you are online.")
            return False
