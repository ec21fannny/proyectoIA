const $ = (id) => document.getElementById(id);

const instructionsInput = $("instructions");
const analyzeButton = $("analyzeButton");
const charCount = $("charCount");

const emptyState = $("emptyState");
const loadingState = $("loadingState");
const loadingText = $("loadingText");
const results = $("results");
const printButton = $("printButton");
const statusMessage = $("statusMessage");

const taskList = $("taskList");
const historyList = $("historyList");
const historyEmpty = $("historyEmpty");
const historySearch = $("historySearch");

const MAX_CHARS = 10000;
const ANALYZE_LABEL = "Organizar instrucciones";

// Estado de la pantalla.
let currentAnalysis = null;
let history = [];
let aiEnabled = false;

// Instrucción de ejemplo para probar la aplicación.
const exampleInstructions = `Elaborar un reporte de investigación sobre una problemática tecnológica.

El documento debe incluir portada, introducción, planteamiento
del problema, objetivo general, tres objetivos específicos,
metodología, conclusiones y mínimo 5 referencias en formato APA.

Extensión de 5 a 8 cuartillas, Arial 12, interlineado 1.5.
Entregar el viernes 30 de octubre en PDF por Classroom.
Revisar ortografía y comprobar que todas las secciones estén completas.`;

// ---------- Comunicación con el servidor ----------

async function api(path, options = {}) {
    let response;
    try {
        response = await fetch(path, {
            headers: { "Content-Type": "application/json" },
            ...options
        });
    } catch {
        throw new Error("No se pudo conectar con el servidor.");
    }

    if (response.status === 401) {
        window.location.href = "/login";
        throw new Error("Tu sesión terminó. Inicia sesión de nuevo.");
    }

    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
        throw new Error(data.message || "Error del servidor.");
    }
    return data;
}

// ---------- Utilidades de interfaz ----------

function showStatus(message) {
    statusMessage.textContent = message;
    statusMessage.hidden = !message;
}

let toastTimer;
function toast(message) {
    const element = $("toast");
    element.textContent = message;
    element.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => { element.hidden = true; }, 3200);
}

function formatDate(value) {
    // SQLite guarda "AAAA-MM-DD HH:MM:SS" en hora local del servidor.
    const date = new Date(String(value).replace(" ", "T"));
    if (Number.isNaN(date.getTime())) {
        return value;
    }
    return date.toLocaleString("es-MX", { dateStyle: "medium", timeStyle: "short" });
}

function confirmAction(title, text, acceptLabel = "Eliminar") {
    const dialog = $("confirmDialog");
    $("confirmTitle").textContent = title;
    $("confirmText").textContent = text;
    $("confirmAccept").textContent = acceptLabel;

    return new Promise(resolve => {
        const finish = (value) => {
            dialog.close();
            $("confirmAccept").onclick = null;
            $("confirmCancel").onclick = null;
            dialog.onclose = null;
            resolve(value);
        };
        $("confirmAccept").onclick = () => finish(true);
        $("confirmCancel").onclick = () => finish(false);
        dialog.onclose = () => resolve(false);
        dialog.showModal();
        $("confirmCancel").focus();
    });
}

function setView(view) {
    emptyState.hidden = view !== "empty";
    loadingState.hidden = view !== "loading";
    results.hidden = view !== "results";
    printButton.hidden = view !== "results";
}

function updateCharCount() {
    const length = instructionsInput.value.length;
    charCount.textContent = length.toLocaleString("es-MX") + " / 10 000";
    charCount.classList.toggle("near-limit", length > MAX_CHARS * 0.9);
}

// ---------- Inicio ----------

async function init() {
    try {
        const [{ user }, health] = await Promise.all([
            api("/api/auth/me"),
            api("/api/health")
        ]);

        const firstName = user.nombre.split(" ")[0];
        $("greeting").textContent = `Hola, ${firstName}. Vamos a aclarar tu tarea`;
        $("userName").textContent = user.nombre;
        $("userEmail").textContent = user.email;
        $("userInitial").textContent = user.nombre.charAt(0).toUpperCase();

        aiEnabled = health.ai_enabled;
        const engine = $("engineBadge");
        engine.dataset.engine = aiEnabled ? "ia" : "reglas";
        engine.textContent = aiEnabled
            ? "Análisis con IA activo"
            : "Análisis con reglas (IA sin configurar)";
        engine.title = aiEnabled
            ? "Modelo: " + health.ai_model
            : "Define ANTHROPIC_API_KEY en el archivo .env para activar la IA.";

        await loadHistory();
    } catch (error) {
        showStatus(error.message);
    }
}

// ---------- Entrada ----------

instructionsInput.addEventListener("input", updateCharCount);

instructionsInput.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) {
        event.preventDefault();
        analyze();
    }
});

$("exampleButton").addEventListener("click", () => {
    instructionsInput.value = exampleInstructions;
    updateCharCount();
    instructionsInput.focus();
});

$("clearButton").addEventListener("click", () => {
    instructionsInput.value = "";
    updateCharCount();
    currentAnalysis = null;
    taskList.replaceChildren();
    showStatus("");
    setView("empty");
    instructionsInput.focus();
});

$("logoutButton").addEventListener("click", async () => {
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {});
    window.location.href = "/login";
});

printButton.addEventListener("click", () => window.print());

analyzeButton.addEventListener("click", analyze);

async function analyze() {
    const text = instructionsInput.value.trim();

    if (!text) {
        showStatus("Primero escribe o pega las instrucciones de tu actividad.");
        instructionsInput.focus();
        return;
    }
    if (text.length > MAX_CHARS) {
        showStatus("Las instrucciones superan los 10 000 caracteres. Recórtalas un poco.");
        return;
    }

    analyzeButton.disabled = true;
    analyzeButton.setAttribute("aria-busy", "true");
    analyzeButton.textContent = "Analizando…";
    loadingText.textContent = aiEnabled
        ? "Analizando con IA. Puede tardar unos segundos…"
        : "Analizando las instrucciones…";
    showStatus("");
    setView("loading");

    try {
        const data = await api("/api/analyze", {
            method: "POST",
            body: JSON.stringify({ instructions: text })
        });
        showAnalysis(data.analysis);
        await loadHistory();
        toast("Análisis guardado en tu historial");
        if (window.matchMedia("(max-width: 1100px)").matches) {
            $("resultado").scrollIntoView({ behavior: "smooth" });
        }
    } catch (error) {
        setView(currentAnalysis ? "results" : "empty");
        showStatus("No se pudo analizar: " + error.message);
    } finally {
        analyzeButton.disabled = false;
        analyzeButton.removeAttribute("aria-busy");
        analyzeButton.textContent = ANALYZE_LABEL;
    }
}

// ---------- Resultado ----------

function fillList(element, items, renderItem) {
    element.replaceChildren(...items.map(text => {
        const item = document.createElement("li");
        renderItem ? renderItem(item, text) : (item.textContent = text);
        return item;
    }));
}

// "Extensión: de 3 a 5 cuartillas." → etiqueta en negritas + valor.
function renderRequirement(item, text) {
    const match = text.match(/^([^:]{2,40}):\s+(.+)$/);
    if (!match) {
        item.textContent = text;
        return;
    }
    const label = document.createElement("strong");
    label.textContent = match[1];
    const value = document.createElement("span");
    value.textContent = match[2].replace(/\.$/, "");
    item.append(label, value);
}

function showAnalysis(analysis) {
    currentAnalysis = analysis;

    $("objective").textContent = analysis.objetivo;
    fillList($("requirements"), analysis.requisitos, renderRequirement);
    fillList(
        $("warnings"),
        analysis.advertencias.length
            ? analysis.advertencias
            : ["No hay puntos pendientes por confirmar."]
    );
    renderTasks();

    const badge = $("methodBadge");
    badge.textContent = analysis.metodo === "ia" ? "Analizado con IA" : "Analizado con reglas";
    badge.dataset.method = analysis.metodo;
    $("resultDate").textContent = "Guardado el " + formatDate(analysis.creado_en);

    setView("results");
}

function renderTasks() {
    taskList.replaceChildren(...currentAnalysis.tareas.map(taskItem));
    updateProgress();
}

function taskItem(task) {
    const item = document.createElement("li");
    item.className = "task-item";
    item.classList.toggle("completed", task.completada);

    const label = document.createElement("label");
    const checkbox = document.createElement("input");
    checkbox.type = "checkbox";
    checkbox.checked = task.completada;
    const text = document.createElement("span");
    text.textContent = task.descripcion;
    label.append(checkbox, text);

    checkbox.addEventListener("change", async () => {
        task.completada = checkbox.checked;
        item.classList.toggle("completed", task.completada);
        updateProgress();
        try {
            await api("/api/tasks/" + task.id, {
                method: "PATCH",
                body: JSON.stringify({ completada: task.completada })
            });
            await loadHistory();
        } catch (error) {
            // Revertir si no se pudo guardar.
            task.completada = !task.completada;
            checkbox.checked = task.completada;
            item.classList.toggle("completed", task.completada);
            updateProgress();
            showStatus("No se pudo guardar la tarea: " + error.message);
        }
    });

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "icon-button task-delete";
    remove.textContent = "×";
    remove.setAttribute("aria-label", "Eliminar tarea: " + task.descripcion);
    remove.addEventListener("click", async () => {
        try {
            await api("/api/tasks/" + task.id, { method: "DELETE" });
            currentAnalysis.tareas = currentAnalysis.tareas.filter(t => t.id !== task.id);
            renderTasks();
            await loadHistory();
            toast("Tarea eliminada");
        } catch (error) {
            showStatus("No se pudo eliminar la tarea: " + error.message);
        }
    });

    item.append(label, remove);
    return item;
}

$("addTaskForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = $("newTask");
    const descripcion = input.value.trim();
    if (!descripcion || !currentAnalysis) {
        input.focus();
        return;
    }
    try {
        const { task } = await api(`/api/analyses/${currentAnalysis.id}/tasks`, {
            method: "POST",
            body: JSON.stringify({ descripcion })
        });
        currentAnalysis.tareas.push(task);
        renderTasks();
        input.value = "";
        await loadHistory();
        toast("Tarea agregada");
    } catch (error) {
        showStatus("No se pudo agregar la tarea: " + error.message);
    }
});

function updateProgress() {
    const tasks = currentAnalysis ? currentAnalysis.tareas : [];
    const completed = tasks.filter(task => task.completada).length;
    const total = tasks.length;
    const percentage = total > 0 ? Math.round((completed / total) * 100) : 0;

    $("progressBar").style.width = percentage + "%";
    $("progressText").textContent = `${completed} de ${total} tareas completadas`;
    $("progressPercent").textContent = percentage + "%";
}

// ---------- Historial ----------

async function loadHistory() {
    const data = await api("/api/analyses");
    history = data.analyses;
    renderHistory();
    updateOverall();
}

function renderHistory() {
    const query = historySearch.value.trim().toLowerCase();
    const visible = history.filter(a => a.objetivo.toLowerCase().includes(query));

    historyEmpty.hidden = visible.length > 0;
    historyEmpty.textContent = history.length === 0
        ? "Aún no tienes análisis guardados. El primero aparecerá aquí."
        : "Ningún análisis coincide con la búsqueda.";
    historyList.replaceChildren(...visible.map(historyItem));
}

function updateOverall() {
    const total = history.reduce((sum, a) => sum + a.total_tareas, 0);
    const done = history.reduce((sum, a) => sum + a.tareas_completadas, 0);
    const percentage = total ? Math.round((done / total) * 100) : 0;

    $("overallBar").style.width = percentage + "%";
    $("overallText").textContent = total
        ? `${done} de ${total} tareas en ${history.length} ${history.length === 1 ? "actividad" : "actividades"}`
        : "Sin tareas todavía";
}

historySearch.addEventListener("input", renderHistory);

function historyItem(analysis) {
    const item = document.createElement("li");
    item.className = "history-item";
    item.classList.toggle("active", currentAnalysis?.id === analysis.id);

    const open = document.createElement("button");
    open.type = "button";
    open.className = "history-open";

    const title = document.createElement("strong");
    title.textContent = analysis.objetivo;

    const meta = document.createElement("span");
    meta.className = "history-meta";
    const date = document.createElement("span");
    date.textContent = formatDate(analysis.creado_en);
    const method = document.createElement("span");
    method.className = "method-badge small";
    method.dataset.method = analysis.metodo;
    method.textContent = analysis.metodo === "ia" ? "IA" : "Reglas";
    meta.append(date, method);

    const total = analysis.total_tareas;
    const done = analysis.tareas_completadas;
    const progress = document.createElement("span");
    progress.className = "history-progress";
    const bar = document.createElement("span");
    bar.className = "mini-track";
    const fill = document.createElement("span");
    fill.className = "mini-fill";
    fill.style.width = (total ? Math.round((done / total) * 100) : 0) + "%";
    bar.append(fill);
    const count = document.createElement("span");
    count.textContent = `${done}/${total}`;
    progress.append(bar, count);

    open.append(title, meta, progress);
    open.addEventListener("click", async () => {
        try {
            const data = await api("/api/analyses/" + analysis.id);
            instructionsInput.value = data.analysis.instrucciones;
            updateCharCount();
            showStatus("");
            showAnalysis(data.analysis);
            renderHistory();
            $("resultado").scrollIntoView({ behavior: "smooth" });
        } catch (error) {
            showStatus("No se pudo abrir el análisis: " + error.message);
        }
    });

    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "button ghost small danger-text";
    remove.textContent = "Eliminar";
    remove.setAttribute("aria-label", "Eliminar análisis: " + analysis.objetivo);
    remove.addEventListener("click", async () => {
        const ok = await confirmAction(
            "¿Eliminar este análisis?",
            "Se borrarán también sus tareas y tu avance. No se puede deshacer."
        );
        if (!ok) {
            return;
        }
        try {
            await api("/api/analyses/" + analysis.id, { method: "DELETE" });
            if (currentAnalysis?.id === analysis.id) {
                currentAnalysis = null;
                setView("empty");
            }
            await loadHistory();
            toast("Análisis eliminado");
        } catch (error) {
            showStatus("No se pudo eliminar: " + error.message);
        }
    });

    item.append(open, remove);
    return item;
}

// ---------- Mi cuenta ----------

const accountDialog = $("accountDialog");

$("accountButton").addEventListener("click", () => {
    $("passwordForm").reset();
    $("deleteAccountForm").reset();
    $("passwordError").hidden = true;
    $("deleteError").hidden = true;
    accountDialog.showModal();
});

accountDialog.querySelector("[data-close]").addEventListener("click", () => accountDialog.close());

function formError(id, message) {
    $(id).textContent = message;
    $(id).hidden = !message;
}

$("passwordForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    formError("passwordError", "");
    try {
        await api("/api/auth/password", {
            method: "PATCH",
            body: JSON.stringify({
                actual: $("currentPassword").value,
                nueva: $("newPassword").value
            })
        });
        accountDialog.close();
        toast("Contraseña actualizada");
    } catch (error) {
        formError("passwordError", error.message);
    }
});

$("deleteAccountForm").addEventListener("submit", async (event) => {
    event.preventDefault();
    formError("deleteError", "");
    const password = $("deletePassword").value;
    if (!password) {
        formError("deleteError", "Escribe tu contraseña para confirmar.");
        return;
    }
    try {
        await api("/api/auth/account", {
            method: "DELETE",
            body: JSON.stringify({ password })
        });
        window.location.href = "/login";
    } catch (error) {
        formError("deleteError", error.message);
    }
});

updateCharCount();
init();
