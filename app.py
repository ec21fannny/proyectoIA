"""Servidor Flask de ClariCopilot."""

import os
import re
import secrets
import sqlite3
import threading
import time
from functools import wraps
from pathlib import Path

from flask import (Flask, jsonify, redirect, request, send_from_directory,
                   session)
from werkzeug.exceptions import HTTPException
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent

# Variables de entorno desde .env (si existe). No reemplaza las que ya estén
# definidas en la terminal.
try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - python-dotenv viene en requirements.txt
    pass
else:
    load_dotenv(BASE_DIR / ".env")

from backend import analyzer  # noqa: E402
from backend import database as db  # noqa: E402

FRONTEND_DIR = BASE_DIR / "frontend"
INSTANCE_DIR = BASE_DIR / "instance"

MAX_INSTRUCTIONS = 10_000
MAX_NAME = 80
MAX_EMAIL = 254
MIN_PASSWORD = 8
MAX_PASSWORD = 128
MAX_TASK = 300
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Valores de ejemplo que nunca deben usarse como clave real.
PLACEHOLDER_KEYS = {"", "cambia-esta-clave", "dev-cambia-esta-clave"}

# Límite de intentos fallidos de inicio de sesión.
LOGIN_MAX_FAILURES = 5
LOGIN_WINDOW_SECONDS = 15 * 60

CONTENT_SECURITY_POLICY = (
    "default-src 'self'; img-src 'self' data:; style-src 'self'; "
    "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; "
    "base-uri 'self'; form-action 'self'"
)


def error(message, status):
    return jsonify({"status": "error", "message": message}), status


def load_secret_key():
    """SECRET_KEY de la variable de entorno o, si no hay, una clave aleatoria
    guardada en instance/secret_key (fuera del repositorio)."""
    key = os.environ.get("SECRET_KEY", "").strip()
    if key not in PLACEHOLDER_KEYS:
        return key

    key_file = INSTANCE_DIR / "secret_key"
    if key_file.exists():
        stored = key_file.read_text(encoding="utf-8").strip()
        if stored:
            return stored

    INSTANCE_DIR.mkdir(exist_ok=True)
    key = secrets.token_hex(32)
    key_file.write_text(key, encoding="utf-8")
    return key


def validate_password(password):
    """Devuelve un mensaje de error o None si la contraseña es aceptable."""
    if len(password) < MIN_PASSWORD:
        return f"La contraseña debe tener al menos {MIN_PASSWORD} caracteres."
    if len(password) > MAX_PASSWORD:
        return f"La contraseña no puede superar {MAX_PASSWORD} caracteres."
    if not re.search(r"[A-Za-zÁÉÍÓÚÑáéíóúñ]", password) or not re.search(r"\d", password):
        return "La contraseña debe incluir al menos una letra y un número."
    return None


class LoginLimiter:
    """Bloquea temporalmente un correo/IP después de varios intentos fallidos.

    Se guarda en memoria: suficiente para un solo proceso (como `python app.py`).
    """

    def __init__(self, max_failures, window):
        self.max_failures = max_failures
        self.window = window
        self._failures = {}
        self._lock = threading.Lock()

    def _recent(self, key, now):
        attempts = [t for t in self._failures.get(key, []) if now - t < self.window]
        if attempts:
            self._failures[key] = attempts
        else:
            self._failures.pop(key, None)
        return attempts

    def blocked(self, key):
        with self._lock:
            return len(self._recent(key, time.monotonic())) >= self.max_failures

    def fail(self, key):
        with self._lock:
            now = time.monotonic()
            self._failures[key] = self._recent(key, now) + [now]
            if len(self._failures) > 10_000:  # evita crecer sin límite
                self._failures.clear()

    def reset(self, key):
        with self._lock:
            self._failures.pop(key, None)


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user_id = session.get("user_id")
        if user_id is None:
            return error("Inicia sesión para continuar.", 401)
        if db.find_user_by_id(user_id) is None:
            session.clear()
            return error("La sesión ya no es válida.", 401)
        return view(*args, **kwargs)
    return wrapper


def create_app(config=None):
    # CSS y JS se sirven desde frontend/static en la ruta /static/...
    app = Flask(
        __name__,
        static_folder=str(FRONTEND_DIR / "static"),
        static_url_path="/static",
    )
    app.config.update(
        DATABASE=os.environ.get("DATABASE", "").strip() or str(BASE_DIR / "claricopilot.db"),
        MAX_CONTENT_LENGTH=256 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        # Actívalo (SESSION_COOKIE_SECURE=1) si publicas la app con HTTPS.
        SESSION_COOKIE_SECURE=os.environ.get("SESSION_COOKIE_SECURE") == "1",
        LOGIN_MAX_FAILURES=LOGIN_MAX_FAILURES,
    )
    if config:
        app.config.update(config)
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = load_secret_key()

    limiter = LoginLimiter(app.config["LOGIN_MAX_FAILURES"], LOGIN_WINDOW_SECONDS)

    db.init_db(app.config["DATABASE"])
    app.teardown_appcontext(db.close_db)

    # ---------- Cabeceras y errores ----------

    @app.after_request
    def security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "same-origin")
        response.headers.setdefault("Content-Security-Policy", CONTENT_SECURITY_POLICY)
        if request.path.startswith("/api/") or request.path in ("/", "/login"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        if not request.path.startswith("/api/"):
            return exc
        messages = {
            404: "Recurso no encontrado.",
            405: "Método no permitido.",
            413: "La solicitud es demasiado grande.",
        }
        return error(messages.get(exc.code, exc.description), exc.code)

    @app.errorhandler(Exception)
    def unexpected_error(exc):
        app.logger.exception("Error no controlado: %s", exc)
        return error("Ocurrió un error inesperado en el servidor.", 500)

    # ---------- Páginas ----------

    @app.get("/")
    def home():
        if "user_id" not in session:
            return redirect("/login")
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/login")
    def login_page():
        if "user_id" in session:
            return redirect("/")
        return send_from_directory(FRONTEND_DIR, "login.html")

    # ---------- Estado del servidor ----------

    @app.get("/api/health")
    def health():
        try:
            db.get_db().execute("SELECT 1")
            database_ok = True
        except sqlite3.Error:
            database_ok = False
        ai_on = analyzer.ai_enabled()
        return jsonify({
            "status": "ok" if database_ok else "error",
            "message": "El servidor de ClariCopilot funciona.",
            "database": "ok" if database_ok else "error",
            "ai_enabled": ai_on,
            "ai_model": analyzer.ai_model() if ai_on else None,
        }), 200 if database_ok else 503

    # ---------- Autenticación ----------

    @app.post("/api/auth/register")
    def register():
        data = request.get_json(silent=True) or {}
        nombre = " ".join(str(data.get("nombre", "")).split())
        email = str(data.get("email", "")).strip().lower()
        password = str(data.get("password", ""))

        if not nombre or not email or not password:
            return error("Completa nombre, correo y contraseña.", 400)
        if len(nombre) > MAX_NAME:
            return error(f"El nombre no puede superar {MAX_NAME} caracteres.", 400)
        if len(email) > MAX_EMAIL or not EMAIL_RE.match(email):
            return error("El correo no tiene un formato válido.", 400)
        problem = validate_password(password)
        if problem:
            return error(problem, 400)
        if db.find_user_by_email(email):
            return error("Ya existe una cuenta con ese correo.", 409)

        try:
            user_id = db.create_user(nombre, email, generate_password_hash(password))
        except sqlite3.IntegrityError:  # dos registros simultáneos con el mismo correo
            return error("Ya existe una cuenta con ese correo.", 409)
        session.clear()
        session["user_id"] = user_id
        return jsonify({"status": "ok", "user": dict(db.find_user_by_id(user_id))}), 201

    @app.post("/api/auth/login")
    def login():
        data = request.get_json(silent=True) or {}
        email = str(data.get("email", "")).strip().lower()[:MAX_EMAIL]
        password = str(data.get("password", ""))[:MAX_PASSWORD]
        key = f"{request.remote_addr}|{email}"

        if limiter.blocked(key):
            return error(
                "Demasiados intentos fallidos. Espera unos minutos e inténtalo de nuevo.",
                429,
            )

        user = db.find_user_by_email(email)
        # Se calcula un hash aunque el correo no exista, para no revelar por el
        # tiempo de respuesta qué correos están registrados.
        stored_hash = user["password_hash"] if user else DUMMY_HASH
        if not check_password_hash(stored_hash, password) or user is None:
            limiter.fail(key)
            return error("Correo o contraseña incorrectos.", 401)

        limiter.reset(key)
        session.clear()
        session["user_id"] = user["id"]
        return jsonify({"status": "ok", "user": dict(db.find_user_by_id(user["id"]))})

    @app.post("/api/auth/logout")
    def logout():
        session.clear()
        return jsonify({"status": "ok"})

    @app.get("/api/auth/me")
    @login_required
    def me():
        return jsonify({"status": "ok", "user": dict(db.find_user_by_id(session["user_id"]))})

    @app.patch("/api/auth/password")
    @login_required
    def change_password():
        data = request.get_json(silent=True) or {}
        current = str(data.get("actual", ""))
        new = str(data.get("nueva", ""))

        if not db.check_user_password(session["user_id"], current, check_password_hash):
            return error("La contraseña actual no es correcta.", 403)
        problem = validate_password(new)
        if problem:
            return error(problem, 400)
        db.update_password(session["user_id"], generate_password_hash(new))
        return jsonify({"status": "ok"})

    @app.delete("/api/auth/account")
    @login_required
    def delete_account():
        """Elimina la cuenta y todos sus análisis (requiere la contraseña)."""
        data = request.get_json(silent=True) or {}
        if not db.check_user_password(
            session["user_id"], str(data.get("password", "")), check_password_hash
        ):
            return error("La contraseña no es correcta.", 403)
        db.delete_user(session["user_id"])
        session.clear()
        return jsonify({"status": "ok"})

    # ---------- Análisis ----------

    @app.post("/api/analyze")
    @login_required
    def analyze():
        data = request.get_json(silent=True) or {}
        instructions = str(data.get("instructions", "")).strip()

        if not instructions:
            return error("Escribe unas instrucciones para analizar.", 400)
        if len(instructions) > MAX_INSTRUCTIONS:
            return error(
                f"Las instrucciones superan el límite de {MAX_INSTRUCTIONS} caracteres.",
                413,
            )

        result = analyzer.analyze(instructions)
        analysis_id = db.save_analysis(session["user_id"], instructions, result)
        return jsonify({
            "status": "ok",
            "analysis": db.get_analysis(session["user_id"], analysis_id),
        }), 201

    @app.get("/api/analyses")
    @login_required
    def analyses():
        return jsonify({"status": "ok", "analyses": db.list_analyses(session["user_id"])})

    @app.get("/api/analyses/<int:analysis_id>")
    @login_required
    def analysis_detail(analysis_id):
        analysis = db.get_analysis(session["user_id"], analysis_id)
        if analysis is None:
            return error("Análisis no encontrado.", 404)
        return jsonify({"status": "ok", "analysis": analysis})

    @app.delete("/api/analyses/<int:analysis_id>")
    @login_required
    def analysis_delete(analysis_id):
        if not db.delete_analysis(session["user_id"], analysis_id):
            return error("Análisis no encontrado.", 404)
        return jsonify({"status": "ok"})

    # ---------- Tareas ----------

    @app.post("/api/analyses/<int:analysis_id>/tasks")
    @login_required
    def task_create(analysis_id):
        data = request.get_json(silent=True) or {}
        descripcion = " ".join(str(data.get("descripcion", "")).split())
        if not descripcion:
            return error("Escribe la descripción de la tarea.", 400)
        if len(descripcion) > MAX_TASK:
            return error(f"La tarea no puede superar {MAX_TASK} caracteres.", 400)
        task = db.add_task(session["user_id"], analysis_id, descripcion)
        if task is None:
            return error("Análisis no encontrado.", 404)
        return jsonify({"status": "ok", "task": task}), 201

    @app.patch("/api/tasks/<int:task_id>")
    @login_required
    def task_update(task_id):
        data = request.get_json(silent=True) or {}
        if not isinstance(data.get("completada"), bool):
            return error("Indica 'completada' como true o false.", 400)
        if not db.set_task_completed(session["user_id"], task_id, data["completada"]):
            return error("Tarea no encontrada.", 404)
        return jsonify({"status": "ok"})

    @app.delete("/api/tasks/<int:task_id>")
    @login_required
    def task_delete(task_id):
        if not db.delete_task(session["user_id"], task_id):
            return error("Tarea no encontrada.", 404)
        return jsonify({"status": "ok"})

    return app


# Hash de referencia para comparar cuando el correo no existe.
DUMMY_HASH = generate_password_hash(secrets.token_hex(16))


if __name__ == "__main__":
    create_app().run(
        host=os.environ.get("HOST", "").strip() or "127.0.0.1",
        port=int(os.environ.get("PORT", "").strip() or 5000),
        # El depurador de Flask permite ejecutar código: solo en desarrollo.
        debug=os.environ.get("FLASK_DEBUG") == "1",
    )
