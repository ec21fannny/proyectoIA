"""Pruebas del motor de reglas y del respaldo cuando falla la IA."""

from backend import analyzer

EJEMPLO = """Elaborar un reporte de investigación sobre una problemática tecnológica.
El documento debe incluir portada, introducción, metodología, conclusiones
y mínimo 5 referencias en formato APA.
Entregar el viernes 30 de octubre en PDF.
Revisar ortografía."""


def test_objetivo_usa_la_oracion_con_verbo_de_accion():
    assert analyzer.identify_objective(EJEMPLO).startswith("Elaborar un reporte")


def test_objetivo_sin_verbo_usa_la_primera_oracion():
    assert analyzer.identify_objective("Tema libre. Algo más.") == "Tema libre"


def test_requisitos_detectados():
    req = " ".join(analyzer.identify_requirements(EJEMPLO))
    assert "PDF" in req
    assert "APA" in req
    assert "mínimo 5 referencias" in req
    assert "Posible fecha de entrega: viernes 30 de octubre." in req  # sin "en PDF"
    assert "portada" in req and "metodología" in req


def test_sin_requisitos_da_mensaje_de_revision():
    req = analyzer.identify_requirements("hola")
    assert len(req) == 1 and "No se detectaron requisitos" in req[0]


def test_tareas_sin_duplicados_y_con_revision_final():
    tareas = analyzer.generate_tasks(EJEMPLO)
    assert len(tareas) == len(set(tareas))
    assert tareas[-1].startswith("Comparar el resultado final")
    assert "Reunir las referencias o fuentes necesarias." in tareas


def test_advertencia_fecha_imprecisa_y_sin_rubrica():
    adv = " ".join(analyzer.detect_ambiguities("Entregar la próxima semana un ensayo."))
    assert "fecha exacta" in adv
    assert "No se detectó una fecha clara" in adv
    assert "criterios de evaluación" in adv


def test_fecha_numerica_cuenta_como_fecha():
    adv = " ".join(analyzer.detect_ambiguities("Entregar el 15/11 según la rúbrica."))
    assert "No se detectó una fecha clara" not in adv
    assert "criterios de evaluación" not in adv


def test_sin_api_key_usa_reglas(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert analyzer.analyze(EJEMPLO)["metodo"] == "reglas"


def test_con_api_key_usa_ia(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    falso = {"objetivo": "X", "requisitos": [], "tareas": ["Hacer X"],
             "advertencias": [], "metodo": "ia"}
    monkeypatch.setattr(analyzer, "analyze_with_ai", lambda text: falso)
    assert analyzer.analyze(EJEMPLO)["metodo"] == "ia"


def test_si_la_ia_falla_se_usan_reglas(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")

    def falla(_text):
        raise ConnectionError("sin red")

    monkeypatch.setattr(analyzer, "analyze_with_ai", falla)
    resultado = analyzer.analyze(EJEMPLO)
    assert resultado["metodo"] == "reglas"
    assert "IA no respondió" in resultado["advertencias"][-1]


class _ClienteFalso:
    """Imita anthropic.Anthropic para probar analyze_with_ai sin red."""

    def __init__(self, respuesta):
        self.llamadas = []
        cliente = self

        class _Messages:
            def parse(self, **kwargs):
                cliente.llamadas.append(kwargs)
                return respuesta

        class _Beta:
            messages = _Messages()

        self.beta = _Beta()


def test_analyze_with_ai_convierte_la_respuesta(monkeypatch):
    import anthropic
    from types import SimpleNamespace

    salida = analyzer.AIAnalysis(objetivo="Escribir un ensayo", requisitos=["PDF"],
                                 tareas=["Investigar", "Redactar"], advertencias=[])
    falso = _ClienteFalso(SimpleNamespace(stop_reason="end_turn", parsed_output=salida))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: falso)

    resultado = analyzer.analyze_with_ai("Escribir un ensayo en PDF")
    assert resultado == {"objetivo": "Escribir un ensayo", "requisitos": ["PDF"],
                         "tareas": ["Investigar", "Redactar"], "advertencias": [],
                         "metodo": "ia"}
    llamada = falso.llamadas[0]
    assert llamada["output_format"] is analyzer.AIAnalysis
    # El texto del estudiante va delimitado para que no se confunda con órdenes.
    assert llamada["messages"][0]["content"] == (
        "<instrucciones>\nEscribir un ensayo en PDF\n</instrucciones>"
    )


def test_analyze_with_ai_rechazo_lanza_error(monkeypatch):
    import anthropic
    import pytest
    from types import SimpleNamespace

    falso = _ClienteFalso(SimpleNamespace(stop_reason="refusal", parsed_output=None))
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: falso)
    with pytest.raises(RuntimeError):
        analyzer.analyze_with_ai("texto")


# ---------- Motor de reglas: casos agregados en la versión final ----------

def test_fold_conserva_la_longitud():
    texto = "Metodología, Introducción y Ñandú"
    assert len(analyzer.fold(texto)) == len(texto)
    assert analyzer.fold(texto) == "metodologia, introduccion y nandu"


def test_no_corta_numeros_decimales():
    texto = "Ensayo individual de 3 a 5 cuartillas, Arial 12, interlineado 1.5. Enviar por correo."
    assert analyzer.identify_objective(texto).endswith("interlineado 1.5")


def test_objetivo_con_etiqueta_proposito():
    assert analyzer.identify_objective(
        "Propósito: practicar comandos de Linux.\n1. Instalar Ubuntu."
    ) == "Practicar comandos de Linux"


def test_divide_listas_y_descarta_encabezados():
    texto = "Instrucciones:\n- Instalar Ubuntu en VirtualBox\n- Crear un usuario nuevo"
    assert analyzer.split_sentences(texto) == [
        "Instalar Ubuntu en VirtualBox", "Crear un usuario nuevo",
    ]


def test_requisitos_extension_formato_modalidad_y_medio():
    texto = ("Realizar una presentación en equipos de 3 personas. Mínimo 10 diapositivas, "
             "Arial 12. Subir a Classroom antes del 15 de noviembre a las 23:59.")
    req = " ".join(analyzer.identify_requirements(texto))
    assert "Extensión: mínimo 10 diapositivas." in req
    assert "Modalidad: en equipos de 3 personas." in req
    assert "Medio de entrega: Google Classroom." in req
    assert "Posible fecha de entrega: 15 de noviembre." in req
    assert "Hora límite mencionada: a las 23:59." in req
    assert "Arial 12" in req


def test_fecha_numerica_y_porcentaje_en_requisitos():
    texto = "Investigar los sistemas operativos. Entrega: 20/11/2026. Vale 40% de la rúbrica."
    req = " ".join(analyzer.identify_requirements(texto))
    assert "Posible fecha de entrega: 20/11/2026." in req
    assert "40%" in req and "rúbrica" in req
    adv = " ".join(analyzer.detect_ambiguities(texto))
    assert "criterios de evaluación" not in adv


def test_rango_de_cuartillas_no_es_fecha():
    texto = "Ensayo de 3-5 cuartillas."
    assert not any("fecha" in r for r in analyzer.identify_requirements(texto))


def test_tareas_salen_de_las_instrucciones():
    texto = "Leer el capítulo 3. Contestar el cuestionario. Entrega: 20/11/2026. Se deben capturar pantallas."
    tareas = analyzer.generate_tasks(texto)
    assert "Leer el capítulo 3." in tareas
    assert "Contestar el cuestionario." in tareas
    assert "Capturar pantallas." in tareas
    assert not any(t.startswith("Entrega:") for t in tareas)
    assert tareas[-1].startswith("Comparar el resultado final")


def test_tareas_de_entrega_van_al_final():
    texto = "Entregar el viernes 30 de octubre en PDF. Elaborar un ensayo. Revisar ortografía."
    tareas = analyzer.generate_tasks(texto)
    assert tareas.index("Elaborar un ensayo.") < tareas.index("Revisar ortografía.")
    assert tareas.index("Revisar ortografía.") < tareas.index("Entregar el viernes 30 de octubre en PDF.")


def test_advertencias_nuevas():
    adv = " ".join(analyzer.detect_ambiguities(
        "Hacer un ensayo en equipo con referencias, formato libre, etc. Para el lunes."
    ))
    assert "Se menciona el lunes sin fecha exacta" in adv
    assert "extensión" in adv
    assert "estilo de citas" in adv
    assert "cuántos integrantes" in adv
    assert "a tu criterio" in adv
    assert "etc." in adv


# ---------- IA: petición real del SDK con un transporte HTTP simulado ----------

def _sdk_simulado(monkeypatch, handler):
    import anthropic
    import pytest
    try:
        import httpx2 as httpx  # versiones recientes del SDK
    except ImportError:
        httpx = pytest.importorskip("httpx")

    original = anthropic.Anthropic
    monkeypatch.setattr(anthropic, "Anthropic", lambda **kw: original(
        api_key="clave-de-prueba",
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
        **{**kw, "max_retries": 0},
    ))
    return httpx


def test_analyze_with_ai_con_el_sdk_real_limpia_la_respuesta(monkeypatch):
    import json
    peticiones = []

    def handler(request):
        peticiones.append(json.loads(request.content))
        salida = {"objetivo": "  Escribir   un ensayo ", "requisitos": ["PDF", "pdf", "  "],
                  "tareas": ["Investigar   el tema", "Redactar"], "advertencias": []}
        return httpx.Response(200, json={
            "id": "msg_1", "type": "message", "role": "assistant", "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": json.dumps(salida)}],
            "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        })

    httpx = _sdk_simulado(monkeypatch, handler)
    monkeypatch.setenv("CLARICOPILOT_MODEL", "")  # vacío = modelo por defecto
    resultado = analyzer.analyze_with_ai("Escribir un ensayo en PDF")

    assert resultado == {"objetivo": "Escribir un ensayo", "requisitos": ["PDF"],
                         "tareas": ["Investigar el tema", "Redactar"],
                         "advertencias": [], "metodo": "ia"}
    cuerpo = peticiones[0]
    assert cuerpo["model"] == analyzer.DEFAULT_MODEL
    assert cuerpo["output_config"]["format"]["type"] == "json_schema"


def test_error_del_api_usa_reglas(monkeypatch):
    def handler(request):
        return httpx.Response(400, json={"type": "error", "error": {
            "type": "invalid_request_error", "message": "modelo no válido"}})

    httpx = _sdk_simulado(monkeypatch, handler)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "clave-de-prueba")
    resultado = analyzer.analyze(EJEMPLO)
    assert resultado["metodo"] == "reglas"
    assert "IA no respondió" in resultado["advertencias"][-1]


def test_listas_de_ia_se_limitan():
    largas = [f"Tarea {i}" for i in range(50)]
    assert len(analyzer._clean_list(largas, analyzer.MAX_ITEMS["tareas"])) == 12
    assert len(analyzer._clean_text("x" * 5000)) == analyzer.MAX_ITEM_CHARS


def test_ai_enabled_ignora_clave_vacia(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "   ")
    assert analyzer.ai_enabled() is False
