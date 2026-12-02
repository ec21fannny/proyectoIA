"""Pruebas de la API: autenticación, análisis, historial y tareas."""

from conftest import register

INSTRUCCIONES = "Elaborar un ensayo. Entregar el viernes en PDF con mínimo 3 referencias."


# ---------- Servidor ----------

def test_health(client):
    data = client.get("/api/health").get_json()
    assert data["status"] == "ok"
    assert data["database"] == "ok"
    assert data["ai_enabled"] is False


def test_inicio_sin_sesion_redirige_a_login(client):
    response = client.get("/")
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_archivos_estaticos(client):
    assert client.get("/login").status_code == 200
    assert client.get("/static/css/styles.css").status_code == 200
    assert client.get("/static/js/script.js").status_code == 200
    assert client.get("/static/js/login.js").status_code == 200
    assert client.get("/app.py").status_code == 404  # no expone el código
    assert client.get("/static/../app.py").status_code == 404
    assert client.get("/backend/database.py").status_code == 404


# ---------- Autenticación ----------

def test_registro_inicia_sesion(client):
    response = register(client)
    assert response.status_code == 201
    assert response.get_json()["user"]["email"] == "ana@example.com"
    assert "password_hash" not in response.get_json()["user"]
    assert client.get("/api/auth/me").status_code == 200


def test_registro_validaciones(client):
    assert register(client, email="no-es-correo").status_code == 400
    assert register(client, password="corta").status_code == 400
    assert register(client, nombre="").status_code == 400


def test_registro_correo_duplicado(client):
    register(client)
    assert register(client, email="ANA@example.com").status_code == 409


def test_login_y_logout(client):
    register(client)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401

    bad = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "mala1234"})
    assert bad.status_code == 401

    ok = client.post("/api/auth/login", json={"email": "ana@example.com", "password": "secreta123"})
    assert ok.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_rutas_protegidas_sin_sesion(client):
    assert client.post("/api/analyze", json={"instructions": "x"}).status_code == 401
    assert client.get("/api/analyses").status_code == 401
    assert client.patch("/api/tasks/1", json={"completada": True}).status_code == 401


# ---------- Análisis ----------

def test_analisis_vacio(logged_client):
    assert logged_client.post("/api/analyze", json={"instructions": "   "}).status_code == 400
    assert logged_client.post("/api/analyze", data="no json").status_code == 400


def test_analisis_demasiado_largo(logged_client):
    response = logged_client.post("/api/analyze", json={"instructions": "a" * 10_001})
    assert response.status_code == 413


def test_analisis_se_guarda_y_aparece_en_historial(logged_client):
    response = logged_client.post("/api/analyze", json={"instructions": INSTRUCCIONES})
    assert response.status_code == 201
    analysis = response.get_json()["analysis"]

    assert analysis["metodo"] == "reglas"
    assert analysis["objetivo"] == "Elaborar un ensayo"
    assert any("PDF" in r for r in analysis["requisitos"])
    assert all(t["completada"] is False for t in analysis["tareas"])

    history = logged_client.get("/api/analyses").get_json()["analyses"]
    assert len(history) == 1
    assert history[0]["id"] == analysis["id"]
    assert history[0]["total_tareas"] == len(analysis["tareas"])

    detail = logged_client.get(f"/api/analyses/{analysis['id']}").get_json()["analysis"]
    assert detail["instrucciones"] == INSTRUCCIONES


def test_marcar_tarea(logged_client):
    analysis = logged_client.post("/api/analyze", json={"instructions": INSTRUCCIONES}).get_json()["analysis"]
    task_id = analysis["tareas"][0]["id"]

    assert logged_client.patch(f"/api/tasks/{task_id}", json={"completada": True}).status_code == 200
    assert logged_client.patch(f"/api/tasks/{task_id}", json={"completada": "si"}).status_code == 400

    history = logged_client.get("/api/analyses").get_json()["analyses"]
    assert history[0]["tareas_completadas"] == 1


def test_eliminar_analisis(logged_client):
    analysis_id = logged_client.post("/api/analyze", json={"instructions": INSTRUCCIONES}).get_json()["analysis"]["id"]
    assert logged_client.delete(f"/api/analyses/{analysis_id}").status_code == 200
    assert logged_client.get(f"/api/analyses/{analysis_id}").status_code == 404
    assert logged_client.get("/api/analyses").get_json()["analyses"] == []


def test_un_usuario_no_ve_datos_de_otro(app):
    ana = app.test_client()
    register(ana)
    analysis = ana.post("/api/analyze", json={"instructions": INSTRUCCIONES}).get_json()["analysis"]

    beto = app.test_client()
    register(beto, email="beto@example.com", nombre="Beto")
    assert beto.get("/api/analyses").get_json()["analyses"] == []
    assert beto.get(f"/api/analyses/{analysis['id']}").status_code == 404
    assert beto.delete(f"/api/analyses/{analysis['id']}").status_code == 404
    task_id = analysis["tareas"][0]["id"]
    assert beto.patch(f"/api/tasks/{task_id}", json={"completada": True}).status_code == 404


# ---------- Seguridad ----------

def test_cabeceras_de_seguridad(client):
    response = client.get("/login")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "default-src 'self'" in response.headers["Content-Security-Policy"]
    assert client.get("/api/health").headers["Cache-Control"] == "no-store"


def test_errores_de_api_en_json(logged_client):
    response = logged_client.get("/api/no-existe")
    assert response.status_code == 404
    assert response.get_json()["status"] == "error"

    grande = logged_client.post("/api/analyze", data="x" * 300_000,
                                content_type="application/json")
    assert grande.status_code == 413
    assert grande.get_json()["status"] == "error"


def test_contrasena_debe_tener_letras_y_numeros(client):
    assert register(client, password="solamenteletras").status_code == 400
    assert register(client, password="12345678").status_code == 400
    assert register(client, password="x1" * 70).status_code == 400  # demasiado larga


def test_nombre_demasiado_largo(client):
    assert register(client, nombre="A" * 81).status_code == 400


def test_limite_de_intentos_de_login(client):
    register(client)
    client.post("/api/auth/logout")
    datos = {"email": "ana@example.com", "password": "incorrecta1"}
    for _ in range(5):
        assert client.post("/api/auth/login", json=datos).status_code == 401
    bloqueado = client.post("/api/auth/login",
                            json={"email": "ana@example.com", "password": "secreta123"})
    assert bloqueado.status_code == 429


def test_login_correcto_reinicia_el_contador(client):
    register(client)
    client.post("/api/auth/logout")
    malo = {"email": "ana@example.com", "password": "incorrecta1"}
    for _ in range(4):
        client.post("/api/auth/login", json=malo)
    ok = {"email": "ana@example.com", "password": "secreta123"}
    assert client.post("/api/auth/login", json=ok).status_code == 200
    for _ in range(4):
        assert client.post("/api/auth/login", json=malo).status_code == 401


def test_clave_secreta_se_genera_si_es_de_ejemplo(tmp_path, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module, "INSTANCE_DIR", tmp_path / "instance")
    monkeypatch.setenv("SECRET_KEY", "cambia-esta-clave")
    primera = app_module.load_secret_key()
    assert primera != "cambia-esta-clave" and len(primera) == 64
    assert app_module.load_secret_key() == primera  # se reutiliza la guardada
    monkeypatch.setenv("SECRET_KEY", "una-clave-propia")
    assert app_module.load_secret_key() == "una-clave-propia"


# ---------- Cuenta ----------

def test_cambiar_contrasena(logged_client):
    assert logged_client.patch("/api/auth/password",
                               json={"actual": "mala1234", "nueva": "nueva1234"}).status_code == 403
    assert logged_client.patch("/api/auth/password",
                               json={"actual": "secreta123", "nueva": "corta"}).status_code == 400
    assert logged_client.patch("/api/auth/password",
                               json={"actual": "secreta123", "nueva": "nueva1234"}).status_code == 200

    logged_client.post("/api/auth/logout")
    vieja = {"email": "ana@example.com", "password": "secreta123"}
    nueva = {"email": "ana@example.com", "password": "nueva1234"}
    assert logged_client.post("/api/auth/login", json=vieja).status_code == 401
    assert logged_client.post("/api/auth/login", json=nueva).status_code == 200


def test_eliminar_cuenta_borra_sus_datos(app, logged_client):
    logged_client.post("/api/analyze", json={"instructions": INSTRUCCIONES})
    assert logged_client.delete("/api/auth/account",
                                json={"password": "mala1234"}).status_code == 403
    assert logged_client.delete("/api/auth/account",
                                json={"password": "secreta123"}).status_code == 200
    assert logged_client.get("/api/auth/me").status_code == 401

    import sqlite3
    conn = sqlite3.connect(app.config["DATABASE"])
    for tabla in ("usuarios", "analisis", "tareas", "requisitos", "advertencias"):
        assert conn.execute(f"SELECT COUNT(*) FROM {tabla}").fetchone()[0] == 0
    conn.close()


def test_sesion_de_usuario_borrado_no_sirve(app):
    ana = app.test_client()
    register(ana)
    copia = app.test_client()
    with ana.session_transaction() as s:
        user_id = s["user_id"]
    with copia.session_transaction() as s:
        s["user_id"] = user_id
    ana.delete("/api/auth/account", json={"password": "secreta123"})
    assert copia.post("/api/analyze", json={"instructions": "Hacer algo"}).status_code == 401


# ---------- Tareas propias ----------

def test_agregar_y_eliminar_tarea_propia(logged_client):
    analysis = logged_client.post("/api/analyze", json={"instructions": INSTRUCCIONES}).get_json()["analysis"]
    url = f"/api/analyses/{analysis['id']}/tasks"

    assert logged_client.post(url, json={"descripcion": "   "}).status_code == 400
    assert logged_client.post(url, json={"descripcion": "x" * 301}).status_code == 400
    creada = logged_client.post(url, json={"descripcion": "Pedir la rúbrica"})
    assert creada.status_code == 201
    task = creada.get_json()["task"]

    detalle = logged_client.get(f"/api/analyses/{analysis['id']}").get_json()["analysis"]
    assert detalle["tareas"][-1] == task
    assert len(detalle["tareas"]) == len(analysis["tareas"]) + 1

    assert logged_client.delete(f"/api/tasks/{task['id']}").status_code == 200
    assert logged_client.delete(f"/api/tasks/{task['id']}").status_code == 404
    assert logged_client.post("/api/analyses/9999/tasks",
                              json={"descripcion": "x"}).status_code == 404


def test_otro_usuario_no_modifica_tareas_ajenas(app):
    ana = app.test_client()
    register(ana)
    analysis = ana.post("/api/analyze", json={"instructions": INSTRUCCIONES}).get_json()["analysis"]

    beto = app.test_client()
    register(beto, email="beto@example.com", nombre="Beto")
    assert beto.post(f"/api/analyses/{analysis['id']}/tasks",
                     json={"descripcion": "intruso"}).status_code == 404
    assert beto.delete(f"/api/tasks/{analysis['tareas'][0]['id']}").status_code == 404
