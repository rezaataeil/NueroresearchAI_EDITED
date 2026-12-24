import os, sqlite3, secrets, hashlib, hmac, calendar
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from fastapi import FastAPI, Depends, HTTPException, status
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field, EmailStr

ROOT = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("LICENSE_DB_PATH", str(ROOT / "licenses.sqlite3")))
ADMIN_USER = os.getenv("LICENSE_ADMIN_USER", "")
ADMIN_PASSWORD = os.getenv("LICENSE_ADMIN_PASSWORD", "")
APP_SECRET = os.getenv("LICENSE_HASH_SECRET", "")
security = HTTPBasic()
app = FastAPI(title="NeuroResearch AI License Server", docs_url=None, redoc_url=None)

PLANS = {"1m": 1, "3m": 3, "6m": 6, "12m": 12}
PLAN_LABELS = {"1m": "1 Month", "3m": "3 Months", "6m": "6 Months", "12m": "12 Months"}

def now():
    return datetime.now(timezone.utc).replace(microsecond=0)

def iso(dt):
    return dt.isoformat().replace("+00:00", "Z")

def parse_dt(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))

def add_months(dt, months):
    month0 = dt.month - 1 + months
    year = dt.year + month0 // 12
    month = month0 % 12 + 1
    day = min(dt.day, calendar.monthrange(year, month)[1])
    return dt.replace(year=year, month=month, day=day)

def db():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA foreign_keys=ON")
    return c

def init_db():
    with db() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS licenses(
          id INTEGER PRIMARY KEY AUTOINCREMENT,
          customer_name TEXT NOT NULL,
          email TEXT NOT NULL,
          key_hash TEXT NOT NULL UNIQUE,
          plan TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending',
          created_at TEXT NOT NULL,
          activated_at TEXT,
          expires_at TEXT,
          device_id TEXT,
          payment_amount REAL NOT NULL,
          payment_currency TEXT NOT NULL DEFAULT 'IRR',
          payment_reference TEXT,
          payment_confirmed INTEGER NOT NULL DEFAULT 0,
          notes TEXT DEFAULT ''
        );
        CREATE INDEX IF NOT EXISTS idx_licenses_email ON licenses(email);
        CREATE INDEX IF NOT EXISTS idx_licenses_status ON licenses(status);
        """)
init_db()

def admin_auth(credentials: HTTPBasicCredentials = Depends(security)):
    if not ADMIN_USER or not ADMIN_PASSWORD or not APP_SECRET:
        raise HTTPException(status_code=503, detail="License server is not configured. Set admin and secret environment variables.")
    ok_user = hmac.compare_digest(credentials.username.encode(), ADMIN_USER.encode())
    ok_pass = hmac.compare_digest(credentials.password.encode(), ADMIN_PASSWORD.encode())
    if not (ok_user and ok_pass):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid admin credentials", headers={"WWW-Authenticate":"Basic"})
    return credentials.username

def key_digest(key: str):
    return hashlib.sha256((APP_SECRET + key.strip().upper()).encode()).hexdigest()

def new_key():
    # Displayed to the admin once; only its digest is stored.
    raw = secrets.token_urlsafe(24).replace("-", "").replace("_", "").upper()
    return "NRAI-" + "-".join(raw[i:i+5] for i in range(0, 20, 5))

class CreateLicense(BaseModel):
    customer_name: str = Field(min_length=2, max_length=120)
    email: EmailStr
    plan: str
    payment_amount: float = Field(ge=0)
    payment_currency: str = Field(default="IRR", min_length=3, max_length=8)
    payment_reference: Optional[str] = Field(default="", max_length=120)
    payment_confirmed: bool
    notes: Optional[str] = Field(default="", max_length=1000)

class ActivateRequest(BaseModel):
    license_key: str = Field(min_length=10, max_length=100)
    device_id: str = Field(min_length=8, max_length=128)

class ValidateRequest(BaseModel):
    license_key: str
    device_id: str

class ExtendRequest(BaseModel):
    plan: str

def public_row(row):
    return {
      "id": row["id"], "customer_name": row["customer_name"], "email": row["email"],
      "plan": row["plan"], "plan_label": PLAN_LABELS.get(row["plan"], row["plan"]),
      "status": row["status"], "created_at": row["created_at"],
      "activated_at": row["activated_at"], "expires_at": row["expires_at"],
      "device_bound": bool(row["device_id"]), "payment_amount": row["payment_amount"],
      "payment_currency": row["payment_currency"], "payment_reference": row["payment_reference"],
      "payment_confirmed": bool(row["payment_confirmed"]), "notes": row["notes"]
    }

@app.get("/")
def dashboard():
    return FileResponse(ROOT / "static" / "index.html")

@app.get("/health")
def health():
    return {"ok": True, "service": "NeuroResearch AI License Server"}

@app.post("/admin/licenses")
def create_license(payload: CreateLicense, _: str = Depends(admin_auth)):
    if payload.plan not in PLANS:
        raise HTTPException(400, "Plan must be 1m, 3m, 6m, or 12m")
    if not payload.payment_confirmed:
        raise HTTPException(400, "Confirm receipt of payment before issuing a license")
    key = new_key()
    with db() as c:
        cur = c.execute("""INSERT INTO licenses
          (customer_name,email,key_hash,plan,status,created_at,payment_amount,payment_currency,payment_reference,payment_confirmed,notes)
          VALUES(?,?,?,?,?,?,?,?,?,?,?)""",
          (payload.customer_name.strip(), str(payload.email).lower(), key_digest(key), payload.plan,
           "pending", iso(now()), payload.payment_amount, payload.payment_currency.upper(),
           payload.payment_reference or "", 1, payload.notes or ""))
        lid = cur.lastrowid
    return {"id": lid, "license_key": key, "message": "Copy this key now; it is not stored in readable form."}

@app.get("/admin/licenses")
def list_licenses(_: str = Depends(admin_auth)):
    with db() as c:
        rows = c.execute("SELECT * FROM licenses ORDER BY id DESC LIMIT 500").fetchall()
    return [public_row(r) for r in rows]

@app.post("/admin/licenses/{license_id}/revoke")
def revoke_license(license_id: int, _: str = Depends(admin_auth)):
    with db() as c:
        cur = c.execute("UPDATE licenses SET status='revoked' WHERE id=?", (license_id,))
        if cur.rowcount == 0: raise HTTPException(404, "License not found")
    return {"ok": True}

@app.post("/admin/licenses/{license_id}/extend")
def extend_license(license_id: int, payload: ExtendRequest, _: str = Depends(admin_auth)):
    if payload.plan not in PLANS: raise HTTPException(400, "Invalid plan")
    with db() as c:
        row = c.execute("SELECT * FROM licenses WHERE id=?", (license_id,)).fetchone()
        if not row: raise HTTPException(404, "License not found")
        if row["status"] == "revoked": raise HTTPException(400, "Revoked licenses cannot be extended")
        if row["activated_at"] is None:
            # Before first activation, change the plan; the subscription clock still starts on first use.
            c.execute("UPDATE licenses SET plan=? WHERE id=?", (payload.plan, license_id))
            return {"ok": True, "expires_at": None, "plan": payload.plan}
        base = parse_dt(row["expires_at"]) if row["expires_at"] and parse_dt(row["expires_at"]) > now() else now()
        expiry = add_months(base, PLANS[payload.plan])
        c.execute("UPDATE licenses SET expires_at=?, status='active' WHERE id=?",
                  (iso(expiry), license_id))
    return {"ok": True, "expires_at": iso(expiry)}

@app.post("/admin/licenses/{license_id}/reset-device")
def reset_device(license_id: int, _: str = Depends(admin_auth)):
    with db() as c:
        cur = c.execute("UPDATE licenses SET device_id=NULL WHERE id=? AND status!='revoked'", (license_id,))
        if cur.rowcount == 0: raise HTTPException(404, "Active license not found")
    return {"ok": True, "message": "Device binding cleared. The customer can activate on one device again."}

@app.post("/v1/activate")
def activate(payload: ActivateRequest):
    digest = key_digest(payload.license_key)
    with db() as c:
        row = c.execute("SELECT * FROM licenses WHERE key_hash=?", (digest,)).fetchone()
        if not row: raise HTTPException(403, "Invalid license key")
        if not row["payment_confirmed"]: raise HTTPException(403, "Payment has not been confirmed")
        if row["status"] == "revoked": raise HTTPException(403, "License has been revoked")
        if row["device_id"] and row["device_id"] != payload.device_id:
            raise HTTPException(403, "This license is already activated on another device")
        activated = parse_dt(row["activated_at"]) if row["activated_at"] else now()
        expiry = parse_dt(row["expires_at"]) if row["expires_at"] else add_months(activated, PLANS[row["plan"]])
        if now() >= expiry: raise HTTPException(403, "License has expired")
        c.execute("UPDATE licenses SET device_id=?, activated_at=?, expires_at=?, status='active' WHERE id=?",
                  (payload.device_id, iso(activated), iso(expiry), row["id"]))
    return {"ok": True, "status": "active", "expires_at": iso(expiry), "plan": row["plan"]}

@app.post("/v1/validate")
def validate(payload: ValidateRequest):
    with db() as c:
        row = c.execute("SELECT * FROM licenses WHERE key_hash=?", (key_digest(payload.license_key),)).fetchone()
    if not row: raise HTTPException(403, "Invalid license")
    if row["status"] != "active": raise HTTPException(403, "License is not active")
    if row["device_id"] != payload.device_id: raise HTTPException(403, "Device mismatch")
    if not row["expires_at"] or now() >= parse_dt(row["expires_at"]):
        raise HTTPException(403, "License expired")
    return {"ok": True, "status": "active", "expires_at": row["expires_at"], "plan": row["plan"]}

@app.get("/admin/export")
def export_csv(_: str = Depends(admin_auth)):
    import csv, io
    from fastapi.responses import StreamingResponse
    with db() as c:
        rows = c.execute("SELECT id,customer_name,email,plan,status,created_at,activated_at,expires_at,payment_amount,payment_currency,payment_reference,payment_confirmed FROM licenses ORDER BY id DESC").fetchall()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(rows[0].keys() if rows else ["id","customer_name","email","plan","status","created_at","activated_at","expires_at","payment_amount","payment_currency","payment_reference","payment_confirmed"])
    for r in rows: writer.writerow(tuple(r))
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition":"attachment; filename=neuroresearch_licenses.csv"})
