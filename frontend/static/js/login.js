const loginTab = document.getElementById("loginTab");
const registerTab = document.getElementById("registerTab");
const form = document.getElementById("authForm");
const nameField = document.getElementById("nameField");
const nameInput = document.getElementById("nombre");
const emailInput = document.getElementById("email");
const passwordInput = document.getElementById("password");
const passwordHint = document.getElementById("passwordHint");
const togglePassword = document.getElementById("togglePassword");
const authError = document.getElementById("authError");
const submitButton = document.getElementById("submitButton");
const authSwitch = document.getElementById("authSwitch");

const EMAIL_RE = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

let mode = "login";

function setMode(newMode) {
    mode = newMode;
    const isRegister = mode === "register";

    loginTab.classList.toggle("active", !isRegister);
    registerTab.classList.toggle("active", isRegister);
    loginTab.setAttribute("aria-selected", String(!isRegister));
    registerTab.setAttribute("aria-selected", String(isRegister));

    nameField.hidden = !isRegister;
    passwordHint.hidden = !isRegister;
    passwordInput.autocomplete = isRegister ? "new-password" : "current-password";
    submitButton.textContent = isRegister ? "Crear cuenta" : "Iniciar sesión";

    authSwitch.replaceChildren(
        document.createTextNode(isRegister ? "¿Ya tienes cuenta? " : "¿Primera vez aquí? "),
        switchButton(isRegister ? "Inicia sesión" : "Crea una cuenta",
                     isRegister ? "login" : "register")
    );
    showError("");
    (isRegister ? nameInput : emailInput).focus();
}

function switchButton(text, target) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "link-button inline";
    button.textContent = text;
    button.addEventListener("click", () => setMode(target));
    return button;
}

function showError(message) {
    authError.textContent = message;
    authError.hidden = !message;
}

// Validación en el navegador; el servidor vuelve a validar todo.
function validate(payload) {
    if (mode === "register" && !payload.nombre) {
        return "Escribe tu nombre.";
    }
    if (!EMAIL_RE.test(payload.email)) {
        return "Escribe un correo válido, por ejemplo nombre@tectijuana.edu.mx.";
    }
    if (!payload.password) {
        return "Escribe tu contraseña.";
    }
    if (mode === "register") {
        if (payload.password.length < 8) {
            return "La contraseña debe tener al menos 8 caracteres.";
        }
        if (!/[A-Za-zÁÉÍÓÚÑáéíóúñ]/.test(payload.password) || !/\d/.test(payload.password)) {
            return "La contraseña debe incluir al menos una letra y un número.";
        }
    }
    return "";
}

loginTab.addEventListener("click", () => setMode("login"));
registerTab.addEventListener("click", () => setMode("register"));
document.getElementById("switchLink").addEventListener("click", () => setMode("register"));

togglePassword.addEventListener("click", () => {
    const visible = passwordInput.type === "text";
    passwordInput.type = visible ? "password" : "text";
    togglePassword.textContent = visible ? "Mostrar" : "Ocultar";
    togglePassword.setAttribute("aria-pressed", String(!visible));
});

form.addEventListener("submit", async (event) => {
    event.preventDefault();

    const payload = {
        email: emailInput.value.trim(),
        password: passwordInput.value
    };
    if (mode === "register") {
        payload.nombre = nameInput.value.trim();
    }

    const problem = validate(payload);
    if (problem) {
        showError(problem);
        return;
    }
    showError("");

    submitButton.disabled = true;
    submitButton.setAttribute("aria-busy", "true");
    try {
        const response = await fetch(`/api/auth/${mode}`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(payload)
        });
        const data = await response.json().catch(() => ({}));

        if (!response.ok) {
            throw new Error(data.message || "No se pudo completar la solicitud.");
        }
        window.location.href = "/";
    } catch (error) {
        showError(error instanceof TypeError
            ? "No se pudo conectar con el servidor. Revisa que esté en ejecución."
            : error.message);
    } finally {
        submitButton.disabled = false;
        submitButton.removeAttribute("aria-busy");
    }
});
