# ClariCopilot

ClariCopilot es una aplicación web para estudiantes. Pegas las instrucciones
que dejó tu profesor y la aplicación te devuelve el objetivo de la actividad,
los requisitos que detectó, una lista de tareas para avanzar y los puntos que
conviene confirmar antes de entregar. Cada análisis queda guardado y puedes ir
marcando las tareas que terminas.

Proyecto de la carrera de Ingeniería en Sistemas Computacionales del
Instituto Tecnológico de Tijuana (Tecnológico Nacional de México).

| Integrante | Número de control |
|---|---|
| Estephania Esqueda Cárdenas | 22211557 |
| Kevin Uriarte Parra | 22211668 |
| Yahir Antonio Velázquez Guevara | 21212061 |

## Funcionalidades

- Registro, inicio y cierre de sesión.
- Análisis de instrucciones: objetivo, requisitos, tareas y puntos por confirmar.
- Análisis con la API de Claude (Anthropic) cuando hay una clave configurada;
  sin clave, o si la IA falla, se usa el motor de reglas.
- Seguimiento del progreso: marcar tareas, agregar tareas propias y eliminarlas.
- Historial con búsqueda: abrir, continuar y eliminar análisis anteriores.
- Avance general de todas las actividades en la barra lateral.
- Impresión del plan de acción (o guardado como PDF desde el navegador).
- Cuenta: cambiar contraseña y eliminar la cuenta junto con todos sus datos.
- Diseño responsivo para computadora, tableta y celular.

## Tecnologías

El servidor está hecho en Python 3.10 o superior con Flask, y guarda los datos
en SQLite, que viene incluido con Python. La interfaz usa HTML, CSS y
JavaScript sin frameworks y no descarga nada de internet. El análisis con IA
usa la API de Claude a través del SDK oficial `anthropic` y es opcional. Las
pruebas automáticas están escritas con pytest.

## Instalación

Necesitas [Python 3.10 o superior](https://www.python.org/downloads/) y Git.
En Windows, durante la instalación de Python marca la casilla
"Add Python to PATH".

1. Clona el repositorio y entra a la carpeta:

   ```bash
   git clone https://github.com/ec21fannny/proyectoIA.git
   cd proyectoIA
   ```

2. Crea y activa un entorno virtual.

   Windows (PowerShell):

   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```

   Si PowerShell bloquea el script, ejecuta una vez
   `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` y vuelve a intentarlo.

   macOS o Linux:

   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. Instala las dependencias:

   ```bash
   pip install -r requirements.txt
   ```

4. (Opcional) Crea tu archivo de configuración copiando el ejemplo:

   ```bash
   copy .env.example .env      # Windows
   cp .env.example .env        # macOS o Linux
   ```

## Ejecución

```bash
python app.py
```

Abre http://127.0.0.1:5000 en el navegador, crea una cuenta y pulsa
**Usar un ejemplo** y luego **Organizar instrucciones**.

La base de datos `claricopilot.db` se crea sola la primera vez. Para detener
el servidor presiona `Ctrl + C` en la terminal.

Para usar la aplicación desde otro equipo de la misma red (por ejemplo, en
una presentación), pon `HOST=0.0.0.0` en `.env` y entra desde el otro equipo a
`http://IP-DE-TU-COMPUTADORA:5000`. Es posible que el firewall pida permiso.

## Configuración

Todas las variables son opcionales y se leen del archivo `.env` o de la
terminal. El archivo `.env` contiene secretos: está en `.gitignore` y no debe
subirse a GitHub.

| Variable | Para qué sirve | Valor por defecto |
|---|---|---|
| `ANTHROPIC_API_KEY` | Activa el análisis con IA | vacía (solo reglas) |
| `CLARICOPILOT_MODEL` | Modelo de Claude | `claude-opus-5-5` |
| `CLARICOPILOT_AI_TIMEOUT` | Segundos de espera de la IA | `60` |
| `SECRET_KEY` | Firma de las sesiones | se genera en `instance/secret_key` |
| `DATABASE` | Ruta de la base de datos | `claricopilot.db` |
| `HOST` / `PORT` | Dirección del servidor | `127.0.0.1` / `5000` |
| `FLASK_DEBUG` | `1` activa el modo depuración | `0` |
| `SESSION_COOKIE_SECURE` | `1` si se publica con HTTPS | `0` |

### Activar la inteligencia artificial

1. Crea una clave en https://console.anthropic.com (el uso de la API tiene
   costo según los tokens consumidos; sin clave la aplicación funciona igual
   con el motor de reglas).
2. Escríbela en `.env`:

   ```
   ANTHROPIC_API_KEY=tu-clave
   ```

3. Reinicia el servidor. Arriba a la derecha aparecerá
   "Análisis con IA activo".

## Cómo funciona el análisis

`backend/analyzer.py` tiene dos motores con la misma salida
(`objetivo`, `requisitos`, `tareas`, `advertencias`, `metodo`):

- IA (Claude): envía las instrucciones al modelo y pide una respuesta con
  formato JSON fijo (salida estructurada). El texto del estudiante va
  delimitado para que el modelo lo trate como datos y no como órdenes. La
  respuesta se limpia antes de guardarse: se quitan duplicados y elementos
  vacíos, y se limita el número y el largo de los elementos.
- Reglas: analiza el texto sin servicios externos. Detecta fechas
  ("viernes 30 de octubre", "15 de noviembre", "20/11/2026"), hora límite,
  extensión (cuartillas, páginas, diapositivas, palabras), formato de archivo,
  tipografía e interlineado, estilo de citas, número de referencias, apartados,
  modalidad (individual o en equipo), medio de entrega y criterios de
  evaluación. Convierte en tareas las oraciones que ya son pasos ("Leer el
  capítulo 3") y señala lo que falta o es ambiguo.

Si la IA no responde, devuelve un error o se agota el tiempo de espera, el
análisis se hace con reglas y se agrega un aviso en los puntos por confirmar.

## Seguridad y protección de datos

- Las contraseñas se guardan como hash scrypt (`werkzeug.security`). Deben tener de 8 a 128 caracteres, con letras y números.
- Tras 5 intentos fallidos de inicio de sesión, ese correo queda bloqueado
  15 minutos desde la misma dirección IP.
- Cada usuario solo puede ver y modificar sus propios análisis y tareas; el
  servidor lo comprueba en cada consulta.
- Todas las consultas SQL usan parámetros (sin concatenar texto del usuario).
- La cookie de sesión es `HttpOnly` y `SameSite=Lax`, lo que impide que otros
  sitios hagan peticiones con la sesión del usuario.
- Cabeceras de seguridad: `Content-Security-Policy`, `X-Frame-Options`,
  `X-Content-Type-Options` y `Referrer-Policy`.
- El frontend inserta el texto con `textContent`, así que el navegador no
  interpreta como HTML lo que escribe el usuario o devuelve la IA.
- Se validan longitudes en el servidor: instrucciones (10 000 caracteres),
  nombre, correo, tareas y tamaño total de la petición.
- La clave de la API y la `SECRET_KEY` se leen de variables de entorno. Si no
  hay `SECRET_KEY`, se genera una aleatoria y se guarda en `instance/`, que
  tampoco se sube al repositorio.
- El modo depuración de Flask está apagado por defecto.
- Los registros del servidor no guardan el texto de las instrucciones.
- El usuario puede eliminar su cuenta; se borran también todos sus análisis,
  requisitos, tareas y advertencias.

## Pruebas

```bash
python -m pytest -v
```

Las pruebas usan una base de datos temporal y no llaman a la API real de
Claude. Simulan sus respuestas; una de ellas pasa por el SDK oficial con un
transporte HTTP falso. Cubren el motor de reglas, el respaldo
cuando falla la IA, el registro, el inicio de sesión, el límite de intentos,
el análisis, el historial, las tareas, la cuenta, la separación de datos entre
usuarios y las cabeceras de seguridad.

## Estructura del proyecto

```
proyectoIA/
├── app.py                  Servidor Flask: rutas, sesión, validaciones y seguridad
├── backend/
│   ├── analyzer.py         Motores de análisis (reglas e IA) con respaldo automático
│   ├── database.py         Consultas a SQLite
│   └── schema.sql          Tablas: usuarios, analisis, requisitos, tareas, advertencias
├── frontend/
│   ├── index.html          Pantalla principal
│   ├── login.html          Inicio de sesión y registro
│   └── static/
│       ├── css/styles.css
│       ├── img/favicon.svg
│       └── js/
│           ├── script.js   Lógica de la pantalla principal
│           └── login.js    Lógica del acceso
├── tests/                  Pruebas automáticas (pytest)
├── docs/evidencias/        Capturas de pantalla del Avance 2
├── requirements.txt
└── .env.example            Plantilla de configuración
```

## Base de datos

```
usuarios (id, nombre, email, password_hash, creado_en)
   └── analisis (id, usuario_id, instrucciones, objetivo, metodo, creado_en)
          ├── requisitos   (id, analisis_id, descripcion, orden)
          ├── tareas       (id, analisis_id, descripcion, orden, completada)
          └── advertencias (id, analisis_id, descripcion, orden)
```

Las relaciones usan `ON DELETE CASCADE`: al borrar un análisis o un usuario
se borra todo lo que depende de él.

## API

Todas las rutas responden JSON. Excepto `health`, `register` y `login`,
requieren sesión iniciada.

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/api/health` | Estado del servidor, de la base de datos y de la IA |
| POST | `/api/auth/register` | Crear cuenta `{nombre, email, password}` |
| POST | `/api/auth/login` | Iniciar sesión `{email, password}` |
| POST | `/api/auth/logout` | Cerrar sesión |
| GET | `/api/auth/me` | Usuario actual |
| PATCH | `/api/auth/password` | Cambiar contraseña `{actual, nueva}` |
| DELETE | `/api/auth/account` | Eliminar la cuenta y sus datos `{password}` |
| POST | `/api/analyze` | Analizar y guardar `{instructions}` |
| GET | `/api/analyses` | Historial del usuario |
| GET | `/api/analyses/<id>` | Detalle de un análisis |
| DELETE | `/api/analyses/<id>` | Eliminar un análisis |
| POST | `/api/analyses/<id>/tasks` | Agregar una tarea propia `{descripcion}` |
| PATCH | `/api/tasks/<id>` | Marcar una tarea `{completada: true/false}` |
| DELETE | `/api/tasks/<id>` | Eliminar una tarea |

## Solución de problemas

| Problema | Qué hacer |
|---|---|
| `python` no se reconoce | Reinstala Python marcando "Add Python to PATH", o usa `py` en Windows. |
| `ModuleNotFoundError: flask` | Activa el entorno virtual y vuelve a correr `pip install -r requirements.txt`. |
| "Address already in use" | Otro programa usa el puerto 5000: cambia `PORT=5001` en `.env`. |
| Dice "IA sin configurar" | Revisa que `.env` esté en la carpeta del proyecto y tenga `ANTHROPIC_API_KEY`, y reinicia el servidor. |
| El resultado dice "El servicio de IA no respondió" | La clave es inválida, no hay internet o se agotó el saldo; el análisis se hizo con reglas. Revisa la terminal para ver el error. |
| Quiero empezar con la base de datos vacía | Detén el servidor y borra `claricopilot.db`. |
