# ══════════════════════════════════════════════════════════════════════════════
#  Facturador FL v4.0  —  Sin base de datos · Almacenamiento en JSON
#
#  ✅ NO requiere PostgreSQL ni SQLite
#  ✅ Los datos se guardan en archivos JSON dentro de Backend/data/
#  ✅ Usuario predefinido — configura tus credenciales en PREDEFINED_USER
#  ✅ Sesiones en memoria (se reinician al reiniciar el servidor)
#
#  ARCHIVOS DE DATOS:
#    Backend/data/medical_history.json
#    Backend/data/personal_invoices.json
#    Backend/data/tasks.json
#    Backend/data/login_logs.json
# ══════════════════════════════════════════════════════════════════════════════

from pathlib import Path
from datetime import datetime, timedelta
from functools import wraps
import os, json, hashlib, secrets, uuid, threading, logging, unicodedata

from flask import Flask, jsonify, request, send_file, send_from_directory, g
from flask_cors import CORS

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_PARAGRAPH_ALIGNMENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from reportlab.lib.pagesizes import letter, A4
from reportlab.pdfgen import canvas

import documentos  # diseño de facturas PDF/Word (Backend/documentos.py)

# ─── Directorios ──────────────────────────────────────────────────────────────
BASE_DIR  = Path(__file__).parent
FRONT_DIR = BASE_DIR.parent / "frontend"
TEMP_DIR  = BASE_DIR / "temp"
DATA_DIR  = BASE_DIR / "data"
TEMP_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

# ─── Flask ────────────────────────────────────────────────────────────────────
app = Flask(
    __name__,
    template_folder=str(FRONT_DIR),
    static_folder=str(FRONT_DIR),
    static_url_path=""
)
CORS(app, supports_credentials=True)

# ══════════════════════════════════════════════════════════════════════════════
#  ▶▶  CONFIGURACIÓN DEL USUARIO  ◀◀
#  Cambia aquí el nombre, usuario y contraseña que quieras usar
# ══════════════════════════════════════════════════════════════════════════════

PREDEFINED_USER = {
    "id":       "local-user-001",
    "username": os.environ.get("APP_USER", "admin"),
    "password": os.environ.get("APP_PASSWORD", "admin123"),   # defínelas en Render > Environment
    "name":     "Administrador",     # ← cambia esto
    "role":     "admin",
    "active":   True,
    "modules":  "medical,personal,tasks"
}

# ══════════════════════════════════════════════════════════════════════════════
#  ALMACENAMIENTO JSON
# ══════════════════════════════════════════════════════════════════════════════

# ── Dónde se guardan los datos ────────────────────────────────────────────────
# Si existe la variable DATABASE_URL (Supabase / PostgreSQL) se usa la tabla public.fl_store:
# una fila por colección con la misma lista que antes iba en cada archivo JSON.
# Si no existe o la base no responde al arrancar, se sigue usando Backend/data/*.json como antes.
log = logging.getLogger("facturador")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()
_db_pool = None                 # pool de conexiones a PostgreSQL (None = modo JSON)
_store_lock = threading.RLock() # evita que dos peticiones a la vez pisen la misma colección

def _init_db():
    """Crea el pool de conexiones y verifica la tabla fl_store. Si algo falla, queda en modo JSON."""
    global _db_pool
    if not DATABASE_URL:
        log.info("Almacenamiento: archivos JSON (no hay DATABASE_URL)")
        return
    try:
        from psycopg2.pool import ThreadedConnectionPool
        dsn = DATABASE_URL if "sslmode=" in DATABASE_URL else DATABASE_URL + ("&" if "?" in DATABASE_URL else "?") + "sslmode=require"
        _db_pool = ThreadedConnectionPool(1, 4, dsn=dsn, connect_timeout=10)
        conn = _db_pool.getconn()
        try:
            with conn, conn.cursor() as cur:
                cur.execute("""create table if not exists public.fl_store (
                                 name text primary key,
                                 data jsonb not null default '[]'::jsonb,
                                 updated_at timestamptz not null default now())""")
        finally:
            _db_pool.putconn(conn)
        log.info("Almacenamiento: PostgreSQL (tabla public.fl_store)")
    except Exception as e:
        log.error("No se pudo conectar a la base de datos, se usa JSON: %s", e)
        _db_pool = None

def _db_get(name: str):
    """Lee una colección de la base. Devuelve None si la fila no existe todavía."""
    conn = _db_pool.getconn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("select data from public.fl_store where name = %s", (name,))
            row = cur.fetchone()
            return row[0] if row else None
    finally:
        _db_pool.putconn(conn)

def _db_put(name: str, data) -> None:
    """Guarda (inserta o reemplaza) una colección en la base."""
    conn = _db_pool.getconn()
    try:
        with conn, conn.cursor() as cur:
            cur.execute("""insert into public.fl_store (name, data, updated_at) values (%s, %s::jsonb, now())
                           on conflict (name) do update set data = excluded.data, updated_at = now()""",
                        (name, json.dumps(data, ensure_ascii=False)))
    finally:
        _db_pool.putconn(conn)

def _file_load(filename: str):
    """Lee una colección del archivo JSON local. None si no existe."""
    path = DATA_DIR / filename
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception as e:
        log.error("Archivo %s dañado, se ignora: %s", filename, e)
        return None

def load_json(filename: str) -> list:
    """Carga una lista (de la base si está conectada; si no, del archivo JSON). Retorna [] si no existe."""
    if _db_pool:
        data = _db_get(filename)
        if data is None:
            # Primera vez en la base: se trae lo que hubiera en el archivo local (si existe)
            data = _file_load(filename) or []
            if data:
                _db_put(filename, data)
        return data
    return _file_load(filename) or []

def save_json(filename: str, data: list) -> None:
    """Guarda una lista en la base (si está conectada) o en el archivo JSON."""
    if _db_pool:
        _db_put(filename, data)
        return
    path = DATA_DIR / filename
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

_init_db()

def append_record(filename: str, record: dict) -> None:
    """Agrega un registro a la colección."""
    with _store_lock:
        records = load_json(filename)
        records.append(record)
        save_json(filename, records)

def update_record(filename: str, record_id: str, updates: dict) -> bool:
    """Actualiza un registro por 'id'. Retorna True si lo encontró."""
    with _store_lock:
        return _update_record(filename, record_id, updates)

def _update_record(filename: str, record_id: str, updates: dict) -> bool:
    records = load_json(filename)
    found = False
    for r in records:
        if r.get("id") == record_id:
            r.update(updates)
            found = True
            break
    if found:
        save_json(filename, records)
    return found

def delete_record(filename: str, record_id: str) -> bool:
    """Elimina un registro por 'id'. Retorna True si lo encontró."""
    with _store_lock:
        return _delete_record(filename, record_id)

def _delete_record(filename: str, record_id: str) -> bool:
    records = load_json(filename)
    new = [r for r in records if r.get("id") != record_id]
    if len(new) < len(records):
        save_json(filename, new)
        return True
    return False

def find_record(filename: str, **kwargs) -> dict | None:
    """Busca el primer registro que coincida con los kwargs dados."""
    for r in load_json(filename):
        if all(r.get(k) == v for k, v in kwargs.items()):
            return r
    return None

# ══════════════════════════════════════════════════════════════════════════════
#  SESIONES EN MEMORIA  (dict token → {user_id, expires})
# ══════════════════════════════════════════════════════════════════════════════

_sessions: dict[str, dict] = {}

def hash_password(pwd: str) -> str:
    return hashlib.sha256(pwd.encode()).hexdigest()

def create_session(user_id: str) -> str:
    token   = secrets.token_hex(32)
    expires = datetime.now() + timedelta(hours=8)
    _sessions[token] = {"user_id": user_id, "expires": expires}
    return token

def get_session_user(token: str) -> dict | None:
    if not token:
        return None
    sess = _sessions.get(token)
    if not sess:
        return None
    if sess["expires"] < datetime.now():
        del _sessions[token]
        return None
    # Solo existe un usuario predefinido
    if sess["user_id"] == PREDEFINED_USER["id"]:
        return dict(PREDEFINED_USER)
    return None

def delete_session(token: str) -> None:
    _sessions.pop(token, None)

# ══════════════════════════════════════════════════════════════════════════════
#  DECORADORES DE AUTENTICACIÓN
# ══════════════════════════════════════════════════════════════════════════════

def require_auth(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        user  = get_session_user(token)
        if not user or not user.get("active"):
            return jsonify(error="No autorizado"), 401
        g.user = user
        return f(*args, **kwargs)
    return wrapper

def require_admin(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        token = request.headers.get("Authorization", "").replace("Bearer ", "")
        user  = get_session_user(token)
        if not user or user.get("role") != "admin":
            return jsonify(error="Solo administradores"), 403
        g.user = user
        return f(*args, **kwargs)
    return wrapper

def require_module(module):
    def decorator(f):
        @wraps(f)
        def wrapper(*args, **kwargs):
            token = request.headers.get("Authorization", "").replace("Bearer ", "")
            user  = get_session_user(token)
            if not user or not user.get("active"):
                return jsonify(error="No autorizado"), 401
            mods = user.get("modules", "").split(",")
            if module not in mods and user.get("role") != "admin":
                return jsonify(error="Sin acceso a este módulo"), 403
            g.user = user
            return f(*args, **kwargs)
        return wrapper
    return decorator

def user_modules(user):
    return user.get("modules", "").split(",")

# ══════════════════════════════════════════════════════════════════════════════
#  API AUTH
# ══════════════════════════════════════════════════════════════════════════════

def log_login(user_id, username, name, status):
    ip = request.headers.get("X-Forwarded-For", request.remote_addr or "")
    if "," in ip:
        ip = ip.split(",")[0].strip()
    ua = request.headers.get("User-Agent", "")
    if "Mobile" in ua or "Android" in ua or "iPhone" in ua:
        device = "📱 Móvil"
    elif "Tablet" in ua or "iPad" in ua:
        device = "📟 Tablet"
    else:
        device = "💻 Escritorio"
    append_record("login_logs.json", {
        "id":         str(uuid.uuid4()),
        "user_id":    user_id,
        "username":   username,
        "name":       name,
        "ip":         ip,
        "device":     device,
        "status":     status,
        "created_at": datetime.now().isoformat()
    })

@app.route("/api/auth/login", methods=["POST"])
def login():
    data     = request.get_json(force=True) or {}
    username = data.get("username", "").strip()
    password = data.get("password", "")

    u = PREDEFINED_USER
    if username != u["username"] or hash_password(password) != hash_password(u["password"]):
        log_login(u["id"], u["username"], u["name"], "fallido")
        return jsonify(error="Usuario o contraseña incorrectos"), 401

    token = create_session(u["id"])
    mods  = user_modules(u)
    log_login(u["id"], u["username"], u["name"], "exitoso")
    return jsonify(token=token, user={
        "id":      u["id"],
        "name":    u["name"],
        "username":u["username"],
        "role":    u["role"],
        "modules": mods
    })

@app.route("/api/auth/logout", methods=["POST"])
def logout():
    token = request.headers.get("Authorization", "").replace("Bearer ", "")
    user  = get_session_user(token)
    if user:
        log_login(user["id"], user["username"], user["name"], "cierre")
    delete_session(token)
    return jsonify(ok=True)

@app.route("/api/auth/me", methods=["GET"])
@require_auth
def me():
    u = g.user
    return jsonify(id=u["id"], name=u["name"], username=u["username"],
                   role=u["role"], modules=user_modules(u))

@app.route("/api/admin/login-logs", methods=["GET"])
@require_admin
def admin_login_logs():
    limit = int(request.args.get("limit", 100))
    logs  = load_json("login_logs.json")
    logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(logs=logs[:limit])

@app.route("/api/auth/my-logs", methods=["GET"])
@require_auth
def my_login_logs():
    uid  = g.user["id"]
    logs = [r for r in load_json("login_logs.json") if r.get("user_id") == uid]
    logs.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    return jsonify(logs=logs[:50])

# ══════════════════════════════════════════════════════════════════════════════
#  API ADMIN  (usuarios)  — solo muestra el usuario predefinido, sin edición
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/admin/users", methods=["GET"])
@require_admin
def admin_list_users():
    u = dict(PREDEFINED_USER)
    u["modules"] = user_modules(u)
    u.pop("password", None)
    return jsonify(users=[u])

@app.route("/api/admin/users", methods=["POST"])
@require_admin
def admin_create_user():
    return jsonify(error="Modo sin base de datos: solo existe el usuario predefinido"), 400

@app.route("/api/admin/users/<uid>", methods=["PUT", "DELETE"])
@require_admin
def admin_modify_user(uid):
    return jsonify(error="Modo sin base de datos: edita PREDEFINED_USER en app.py"), 400

@app.route("/api/admin/users/<uid>/toggle", methods=["POST"])
@require_admin
def admin_toggle_user(uid):
    return jsonify(error="Modo sin base de datos: solo un usuario"), 400

# ══════════════════════════════════════════════════════════════════════════════
#  CONSTANTES MÉDICAS
# ══════════════════════════════════════════════════════════════════════════════

DOCTOR  = "DR. FRANCISCO ENRIQUE CABRERA PORTIELES"
SPEC    = "NEUROFISIÓLOGO CLÍNICO"
LICENSE = "RM0307 - CC 1047488543"

patients_store: dict[str, list] = {}   # copia en memoria: { user_id: [patients] }

def get_patients(uid):
    """Lista de pacientes del usuario. Se carga una vez desde el almacén y luego se usa la copia en memoria."""
    if uid not in patients_store:
        pts = load_json(f"medical_patients_{uid}.json")
        for p in pts:  # corrige nombres viejos con la tilde separada
            p["name"] = arreglar_nombre(p.get("name", ""))
        patients_store[uid] = pts
    return patients_store[uid]

def save_patients(uid):
    """Guarda la lista de pacientes del usuario para que sobreviva reinicios del servidor."""
    with _store_lock:
        save_json(f"medical_patients_{uid}.json", get_patients(uid))
def auto_price(idx):    return 100_000 if idx < 20 else 70_000
def clean(name):
    """Nombre del paciente a partir del archivo. Se une la tilde a su letra (NFC) ANTES de .title():
    los archivos de Mac traen la tilde separada (o + ´) y eso daba 'GraduacióN' y un cuadro negro en el PDF."""
    return unicodedata.normalize("NFC", Path(name).stem.replace("_", " ")).title()

def arreglar_nombre(nombre: str) -> str:
    """Corrige nombres ya guardados con la tilde separada: une la tilde y vuelve a poner mayúsculas."""
    if any(unicodedata.combining(c) for c in nombre):
        return unicodedata.normalize("NFC", unicodedata.normalize("NFC", nombre).lower()).title()
    return nombre
def fmt_money(v):       return f"${int(v):,}".replace(",", ".")

# ══════════════════════════════════════════════════════════════════════════════
#  GENERADORES DE DOCUMENTOS MÉDICOS
# ══════════════════════════════════════════════════════════════════════════════

# Datos opcionales del membrete (se configuran en Render > Environment, sin tocar código):
#   FACTURA_CONTACTO  → p. ej. "Cartagena de Indias · 300 000 0000 · correo@dominio.com"
#   FACTURA_NOTAS     → p. ej. "Pago por transferencia a Bancolombia ahorros 000-000000-00"
FACTURA_CONTACTO = os.environ.get("FACTURA_CONTACTO", "").strip()
FACTURA_NOTAS    = os.environ.get("FACTURA_NOTAS", "").strip()

def _archivo(nombre: str) -> str:
    """Nombre de archivo seguro (sin rutas ni caracteres raros) a partir del número de factura."""
    limpio = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(nombre))[:60]
    return limpio or "factura"

def _doc_medico(number, patients, fecha=None):
    """Arma los datos de la factura médica para documentos.build_pdf / build_docx."""
    n = len(patients)
    total = sum(p["price"] for p in patients)
    return {
        "emisor": {"nombre": DOCTOR, "cargo": SPEC,
                   "lineas": [f"Registro médico: {LICENSE}", FACTURA_CONTACTO]},
        "tipo": "FACTURA",
        "numero": number,
        "fecha": fecha or datetime.now().strftime("%d/%m/%Y"),
        "concepto": ("Concepto", ["Estudios de polisomnografía",
                                  f"Informe y procesamiento de {n} estudio{'s' if n != 1 else ''}."]),
        "columnas": [("No.", 0.7, "C"), ("Paciente", 5.0, "L"), ("Valor", 1.7, "R")],
        "filas": [[str(i), arreglar_nombre(p["name"]), fmt_money(p["price"])] for i, p in enumerate(patients, 1)],
        "subtotal": total, "iva_pct": 0, "iva": 0, "total": total,
        "notas": FACTURA_NOTAS,
    }

def docx_invoice(number, patients, fecha=None):
    """Factura médica en Word."""
    fn = TEMP_DIR / f"Factura_{_archivo(number)}.docx"
    return documentos.build_docx(fn, _doc_medico(number, patients, fecha), carta=True)

def generate_pdf(number, patients, fecha=None):
    """Factura médica en PDF (tamaño carta)."""
    path = TEMP_DIR / f"Factura_{_archivo(number)}.pdf"
    return documentos.build_pdf(path, _doc_medico(number, patients, fecha), letter)

# ══════════════════════════════════════════════════════════════════════════════
#  API MÉDICA
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/medical/patients", methods=["GET", "POST"])
@require_module("medical")
def medical_patients():
    uid = g.user["id"]
    pts = get_patients(uid)
    if request.method == "POST" and "files" in request.files:
        new = []
        for f in request.files.getlist("files"):
            if f.filename.lower().endswith((".doc", ".docx", ".pdf")):
                idx = len(pts) + len(new)
                new.append({"id": idx+1, "name": clean(f.filename), "price": auto_price(idx)})
        pts.extend(new)
        save_patients(uid)
        return jsonify(success=True, patients=new)
    if request.method == "POST":
        data  = request.get_json(force=True) or {}
        name  = unicodedata.normalize("NFC", data.get("name", "").strip())
        if not name:
            return jsonify(error="Nombre requerido"), 400
        idx   = len(pts)
        price = int(data.get("price") or auto_price(idx))
        if idx < 20:
            price = 100_000
        p = {"id": idx+1, "name": name, "price": price}
        pts.append(p)
        save_patients(uid)
        return jsonify(p), 201
    sub = sum(p["price"] for p in pts)
    return jsonify(patients=pts, count=len(pts), subtotal=sub)

@app.route("/api/medical/patients/<int:pid>", methods=["PUT", "DELETE"])
@require_module("medical")
def medical_one(pid):
    uid = g.user["id"]
    pts = get_patients(uid)
    p   = next((x for x in pts if x["id"] == pid), None)
    if not p:
        return "", 404
    if request.method == "DELETE":
        pts.remove(p)
        for i, obj in enumerate(pts, 1):
            obj["id"] = i
        save_patients(uid)
        return "", 204
    data = request.get_json(force=True) or {}
    p["name"] = unicodedata.normalize("NFC", data.get("name", p["name"]).strip())
    if "price" in data:
        try:
            p["price"] = int(data["price"])
        except Exception:
            return jsonify(error="Precio inválido"), 400
    else:
        p["price"] = auto_price(p["id"] - 1)
    save_patients(uid)
    return jsonify(p)

@app.route("/api/medical/clear", methods=["DELETE"])
@require_module("medical")
def medical_clear():
    get_patients(g.user["id"]).clear()
    save_patients(g.user["id"])
    return "", 204

@app.route("/api/medical/invoice/<fmt>", methods=["POST"])
@require_module("medical")
def medical_invoice(fmt):
    uid = g.user["id"]
    pts = get_patients(uid)
    if not pts:
        return jsonify(error="No hay pacientes"), 400
    data  = request.get_json(force=True) or {}
    num   = data.get("invoice_number", f"FAC-{datetime.now():%Y%m%d%H%M%S}")
    total = sum(p["price"] for p in pts)
    # ── Guardar en historial JSON ──────────────────────────────────────────
    append_record("medical_history.json", {
        "id":             str(uuid.uuid4()),
        "owner":          uid,
        "invoice_number": num,
        "created_at":     datetime.now().isoformat(),
        "patient_count":  len(pts),
        "total":          total,
        "patients_json":  json.dumps(pts)
    })
    path = docx_invoice(num, pts) if fmt == "word" else generate_pdf(num, pts)
    return send_file(path, as_attachment=True)

@app.route("/api/medical/invoice/preview", methods=["POST"])
@require_module("medical")
def medical_invoice_preview():
    """Vista previa en PDF de la factura actual. No la registra en el historial."""
    pts = get_patients(g.user["id"])
    if not pts:
        return jsonify(error="No hay pacientes"), 400
    data = request.get_json(force=True) or {}
    num  = str(data.get("invoice_number") or f"FAC-{datetime.now():%Y%m%d%H%M%S}")[:60]
    path = generate_pdf(num, pts)
    return send_file(path, mimetype="application/pdf", as_attachment=False)

@app.route("/api/medical/history", methods=["GET"])
@require_module("medical")
def medical_history():
    uid  = g.user["id"]
    rows = [r for r in load_json("medical_history.json") if r.get("owner") == uid]
    rows.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    # Devolver sin patients_json para no inflar la respuesta
    result = [{k: v for k, v in r.items() if k != "patients_json"} for r in rows[:50]]
    return jsonify(history=result)

@app.route("/api/medical/history/<hid>/download/<fmt>", methods=["GET"])
@require_module("medical")
def medical_history_download(hid, fmt):
    uid = g.user["id"]
    row = find_record("medical_history.json", id=hid, owner=uid)
    if not row:
        return jsonify(error="No encontrado"), 404
    pts = json.loads(row["patients_json"])
    num = row["invoice_number"]
    try:
        fecha = datetime.fromisoformat(row["created_at"]).strftime("%d/%m/%Y")
    except (KeyError, ValueError) as e:
        log.warning("Fecha inválida en historial %s: %s", hid, e)
        fecha = None
    path = docx_invoice(num, pts, fecha) if fmt == "word" else generate_pdf(num, pts, fecha)
    return send_file(path, as_attachment=True)

# ══════════════════════════════════════════════════════════════════════════════
#  GENERADORES PDF/DOCX PERSONALES
# ══════════════════════════════════════════════════════════════════════════════

def _doc_personal(inv):
    """Arma los datos de una factura personal para documentos.build_pdf / build_docx."""
    filas, sub = [], 0.0
    for it in inv.get("items", []):
        qty = float(it.get("qty", 1) or 0); uv = float(it.get("unit_value", 0) or 0); tot = qty * uv; sub += tot
        filas.append([it.get("description", ""), f"{qty:g}", documentos.money(uv), documentos.money(tot)])
    tax = float(inv.get("tax", 0) or 0); taxv = sub * tax / 100
    contacto = " · ".join(x for x in (inv.get("issuer_email", ""), inv.get("issuer_phone", "")) if x)
    cliente = [inv.get("client_name", "") or "Sin cliente", inv.get("client_company", ""),
               f"NIT/CC: {inv['client_nit']}" if inv.get("client_nit") else "", inv.get("client_email", "")]
    return {
        "emisor": {"nombre": inv.get("issuer_name", "") or "Emisor", "cargo": "",
                   "lineas": [contacto, inv.get("issuer_address", "")]},
        "tipo": "FACTURA",
        "numero": inv["number"],
        "fecha": inv.get("date") or datetime.now().strftime("%d/%m/%Y"),
        "vence": inv.get("due_date", ""),
        "estado": inv.get("status", "pendiente"),
        "cliente": ("Facturado a", cliente),
        "columnas": [("Descripción", 4.6, "L"), ("Cant.", 0.9, "R"), ("Valor unit.", 1.6, "R"), ("Total", 1.6, "R")],
        "filas": filas,
        "subtotal": sub, "iva_pct": tax, "iva": taxv, "total": sub + taxv,
        "notas": inv.get("notes", ""),
    }

def generate_personal_pdf(inv):
    """Factura personal en PDF (tamaño A4)."""
    path = TEMP_DIR / f"FacturaPersonal_{_archivo(inv['number'])}.pdf"
    return documentos.build_pdf(path, _doc_personal(inv), A4)

def generate_personal_docx(inv):
    """Factura personal en Word (tamaño A4)."""
    fn = TEMP_DIR / f"FacturaPersonal_{_archivo(inv['number'])}.docx"
    return documentos.build_docx(fn, _doc_personal(inv), carta=False)

# ══════════════════════════════════════════════════════════════════════════════
#  API PERSONAL
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/personal/invoices", methods=["GET"])
@require_module("personal")
def personal_list():
    uid  = g.user["id"]
    rows = [r for r in load_json("personal_invoices.json") if r.get("owner") == uid]
    rows.sort(key=lambda x: x.get("created_at", ""), reverse=True)
    invs = [json.loads(r["data_json"]) for r in rows]
    return jsonify(invoices=invs)

@app.route("/api/personal/invoices", methods=["POST"])
@require_module("personal")
def personal_create():
    data = request.get_json(force=True) or {}
    uid  = g.user["id"]
    inv  = {
        "id":             str(uuid.uuid4()),
        "owner":          uid,
        "number":         data.get("number", f"INV-{datetime.now():%Y%m%d%H%M%S}"),
        "date":           data.get("date", datetime.now().strftime("%d/%m/%Y")),
        "due_date":       data.get("due_date", ""),
        "status":         data.get("status", "pendiente"),
        "issuer_name":    data.get("issuer_name", ""),
        "issuer_email":   data.get("issuer_email", ""),
        "issuer_phone":   data.get("issuer_phone", ""),
        "issuer_address": data.get("issuer_address", ""),
        "client_name":    data.get("client_name", ""),
        "client_company": data.get("client_company", ""),
        "client_nit":     data.get("client_nit", ""),
        "client_email":   data.get("client_email", ""),
        "items":          data.get("items", []),
        "tax":            data.get("tax", 0),
        "notes":          data.get("notes", ""),
        "created":        datetime.now().isoformat()
    }
    append_record("personal_invoices.json", {
        "id":         inv["id"],
        "owner":      uid,
        "data_json":  json.dumps(inv),
        "created_at": inv["created"]
    })
    return jsonify(inv), 201

@app.route("/api/personal/invoices/<iid>", methods=["PUT"])
@require_module("personal")
def personal_update(iid):
    uid = g.user["id"]
    row = find_record("personal_invoices.json", id=iid, owner=uid)
    if not row:
        return jsonify(error="No encontrado"), 404
    inv  = json.loads(row["data_json"])
    data = request.get_json(force=True) or {}
    for f in ["number","date","due_date","status","issuer_name","issuer_email",
              "issuer_phone","issuer_address","client_name","client_company",
              "client_nit","client_email","items","tax","notes"]:
        if f in data:
            inv[f] = data[f]
    update_record("personal_invoices.json", iid, {"data_json": json.dumps(inv)})
    return jsonify(inv)

@app.route("/api/personal/invoices/<iid>", methods=["DELETE"])
@require_module("personal")
def personal_delete(iid):
    uid = g.user["id"]
    row = find_record("personal_invoices.json", id=iid, owner=uid)
    if not row:
        return jsonify(error="No encontrado"), 404
    delete_record("personal_invoices.json", iid)
    return "", 204

@app.route("/api/personal/invoices/<iid>/download/<fmt>", methods=["GET"])
@require_module("personal")
def personal_download(iid, fmt):
    uid = g.user["id"]
    row = find_record("personal_invoices.json", id=iid, owner=uid)
    if not row:
        return jsonify(error="No encontrado"), 404
    inv  = json.loads(row["data_json"])
    path = generate_personal_docx(inv) if fmt == "word" else generate_personal_pdf(inv)
    return send_file(path, as_attachment=True)

# ══════════════════════════════════════════════════════════════════════════════
#  API TAREAS
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/api/tasks", methods=["GET"])
@require_module("tasks")
def tasks_list():
    uid           = g.user["id"]
    status_filter = request.args.get("status", "")
    rows = [r for r in load_json("tasks.json") if r.get("owner") == uid]
    if status_filter:
        rows = [r for r in rows if r.get("status") == status_filter]
    rows.sort(key=lambda x: (x.get("due_date",""), x.get("created_at","")), reverse=True)
    return jsonify(tasks=rows)

@app.route("/api/tasks", methods=["POST"])
@require_module("tasks")
def tasks_create():
    data  = request.get_json(force=True) or {}
    uid   = g.user["id"]
    title = data.get("title", "").strip()
    if not title:
        return jsonify(error="Título requerido"), 400
    tid  = str(uuid.uuid4())
    task = {
        "id":          tid,
        "owner":       uid,
        "title":       title,
        "description": data.get("description", ""),
        "due_date":    data.get("due_date", ""),
        "priority":    data.get("priority", "normal"),
        "category":    data.get("category", "general"),
        "status":      data.get("status", "pendiente"),
        "reminder":    data.get("reminder", ""),
        "created_at":  datetime.now().isoformat()
    }
    append_record("tasks.json", task)
    return jsonify(task), 201

@app.route("/api/tasks/<tid>", methods=["PUT"])
@require_module("tasks")
def tasks_update(tid):
    uid  = g.user["id"]
    task = find_record("tasks.json", id=tid, owner=uid)
    if not task:
        return jsonify(error="No encontrado"), 404
    data = request.get_json(force=True) or {}
    updates = {
        "title":       data.get("title",       task["title"]),
        "description": data.get("description", task["description"]),
        "due_date":    data.get("due_date",    task["due_date"]),
        "priority":    data.get("priority",    task["priority"]),
        "category":    data.get("category",    task["category"]),
        "status":      data.get("status",      task["status"]),
        "reminder":    data.get("reminder",    task["reminder"]),
    }
    update_record("tasks.json", tid, updates)
    task.update(updates)
    return jsonify(task)

@app.route("/api/tasks/<tid>", methods=["DELETE"])
@require_module("tasks")
def tasks_delete(tid):
    uid  = g.user["id"]
    task = find_record("tasks.json", id=tid, owner=uid)
    if not task:
        return jsonify(error="No encontrado"), 404
    delete_record("tasks.json", tid)
    return "", 204

@app.route("/api/tasks/<tid>/complete", methods=["POST"])
@require_module("tasks")
def tasks_complete(tid):
    uid  = g.user["id"]
    task = find_record("tasks.json", id=tid, owner=uid)
    if not task:
        return jsonify(error="No encontrado"), 404
    new_status = "completada" if task["status"] != "completada" else "pendiente"
    update_record("tasks.json", tid, {"status": new_status})
    return jsonify(status=new_status)

@app.route("/api/tasks/reminders", methods=["GET"])
@require_module("tasks")
def tasks_reminders():
    uid      = g.user["id"]
    now      = datetime.now()
    tomorrow = (now + timedelta(hours=24)).strftime("%Y-%m-%d")
    rows     = [r for r in load_json("tasks.json")
                if r.get("owner") == uid
                and r.get("status") != "completada"
                and r.get("due_date", "") != ""
                and r.get("due_date", "") <= tomorrow]
    rows.sort(key=lambda x: x.get("due_date", ""))
    reminders = []
    for t in rows:
        due = t.get("due_date", "")
        if due:
            try:
                due_dt  = datetime.strptime(due, "%Y-%m-%d")
                overdue = due_dt.date() < now.date()
                due_today    = due_dt.date() == now.date()
                t["alert_type"] = "vencida" if overdue else ("hoy" if due_today else "mañana")
                reminders.append(t)
            except Exception:
                pass
    return jsonify(reminders=reminders)

# ══════════════════════════════════════════════════════════════════════════════
#  RUTAS ESTÁTICAS
# ══════════════════════════════════════════════════════════════════════════════

@app.route("/")
def home():           return send_from_directory(app.static_folder, "login.html")

@app.route("/dashboard")
def dashboard():      return send_from_directory(app.static_folder, "dashboard.html")

@app.route("/medical")
def medical():        return send_from_directory(app.static_folder, "index.html")

@app.route("/personal")
def personal():       return send_from_directory(app.static_folder, "personal.html")

@app.route("/admin")
def admin_panel():    return send_from_directory(app.static_folder, "admin.html")

@app.route("/tasks")
def tasks_page():     return send_from_directory(app.static_folder, "tasks.html")

@app.route("/login-history")
def login_history_page(): return send_from_directory(app.static_folder, "login-history.html")

@app.route("/health")
def health():         return jsonify(status="ok")

if __name__ == "__main__":
    host = os.environ.get("HOST", "0.0.0.0")
    port = int(os.environ.get("PORT", 5000))
    print("✅ Modo sin base de datos — almacenamiento en JSON")
    app.run(host=host, port=port, debug=False)
