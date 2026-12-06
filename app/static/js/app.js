// Tutorela: integra el token CSRF en las peticiones HTMX y confirma acciones sensibles.
(function () {
  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") : "";
  }
  document.addEventListener("htmx:configRequest", function (event) {
    event.detail.headers["X-CSRF-Token"] = csrfToken();
  });
  // Muestra el mensaje de error del servidor en el contenedor indicado por data-error-target.
  document.addEventListener("htmx:responseError", function (event) {
    var target = event.detail.elt.closest("[data-error-target]");
    var box = target ? document.querySelector(target.getAttribute("data-error-target")) : null;
    if (!box) { box = document.getElementById("global-error"); }
    if (box) {
      var raw = event.detail.xhr.responseText || "";
      var text = "Ocurrió un error. Inténtalo de nuevo.";
      try {
        var data = JSON.parse(raw);
        text = (data.error && data.error.message) || text;
      } catch (e) {
        // Respuesta HTML escapada por el servidor: se toma solo su texto.
        var doc = new DOMParser().parseFromString(raw, "text/html");
        text = (doc.body.textContent || "").trim() || text;
      }
      box.innerHTML = "";
      var div = document.createElement("div");
      div.className = "rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-red-800";
      div.setAttribute("role", "alert");
      div.textContent = text;
      box.appendChild(div);
      box.scrollIntoView({ behavior: "smooth", block: "center" });
    }
  });
  // Confirmación para formularios normales con data-confirm.
  document.addEventListener("submit", function (event) {
    var form = event.target;
    var msg = form.getAttribute && form.getAttribute("data-confirm");
    if (msg && !window.confirm(msg)) { event.preventDefault(); }
  });
  // Comportamientos sin JavaScript en línea (CSP script-src 'self').
  document.addEventListener("change", function (event) {
    var el = event.target;
    if (el.hasAttribute && el.hasAttribute("data-autosubmit") && el.form) {
      el.form.requestSubmit();
    }
    var toggle = el.getAttribute && el.getAttribute("data-toggle-new");
    if (toggle) {
      var section = document.querySelector(toggle);
      if (section) { section.hidden = el.value !== "new"; }
    }
  });
  // Botones de duración rápida en el registro de clases.
  document.addEventListener("click", function (event) {
    var btn = event.target.closest("[data-set-value]");
    if (!btn) { return; }
    var input = document.querySelector(btn.getAttribute("data-target"));
    if (input) {
      input.value = btn.getAttribute("data-set-value");
      input.dispatchEvent(new Event("change", { bubbles: true }));
      document.querySelectorAll('[data-target="' + btn.getAttribute("data-target") + '"]')
        .forEach(function (b) { b.classList.remove("ring-2", "ring-brand-500", "bg-brand-50"); });
      btn.classList.add("ring-2", "ring-brand-500", "bg-brand-50");
    }
  });
})();
