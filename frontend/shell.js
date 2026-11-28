/* ══════════════════════════════════════════════════════════════════════════
   Facturador FL · shell.js
   Arma el menú lateral y la barra superior en todas las pantallas (menos el login)
   y expone utilidades comunes en window.FL: íconos, avisos (toast) y escape de texto.
   Cada página pone <body data-page="clave" data-title="Título"> y los contenedores
   <aside id="side"> y <header id="topbar">. No toca la lógica de cada pantalla.
   ══════════════════════════════════════════════════════════════════════════ */
(function () {
  "use strict";

  // ── Íconos de línea (trazos estilo Lucide), un solo grosor ──
  const ICONS = {
    pulse:   '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
    home:    '<path d="M3 10.5 12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    steth:   '<path d="M11 2v2M5 2v2M5 3H4a2 2 0 0 0-2 2v4a6 6 0 0 0 12 0V5a2 2 0 0 0-2-2h-1"/><path d="M8 15a6 6 0 0 0 12 0v-3"/><circle cx="20" cy="10" r="2"/>',
    receipt: '<path d="M4 2v20l2-1 2 1 2-1 2 1 2-1 2 1 2-1 2 1V2l-2 1-2-1-2 1-2-1-2 1-2-1-2 1Z"/><path d="M16 8H8M16 12H8M13 16H8"/>',
    tasks:   '<path d="m9 11 3 3L22 4"/><path d="M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>',
    users:   '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
    userPlus:'<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M19 8v6M22 11h-6"/>',
    shield:  '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    logout:  '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><path d="m16 17 5-5-5-5"/><path d="M21 12H9"/>',
    menu:    '<path d="M4 6h16M4 12h16M4 18h16"/>',
    plus:    '<path d="M12 5v14M5 12h14"/>',
    upload:  '<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m17 8-5-5-5 5"/><path d="M12 3v12"/>',
    download:'<path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><path d="m7 10 5 5 5-5"/><path d="M12 15V3"/>',
    pen:     '<path d="M17 3a2.85 2.85 0 1 1 4 4L7.5 20.5 2 22l1.5-5.5Z"/>',
    trash:   '<path d="M3 6h18M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6M8 6V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2"/>',
    search:  '<circle cx="11" cy="11" r="8"/><path d="m21 21-4.3-4.3"/>',
    file:    '<path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M9 13h6M9 17h6"/>',
    money:   '<path d="M12 2v20M17 5H9.5a3.5 3.5 0 0 0 0 7h5a3.5 3.5 0 0 1 0 7H6"/>',
    tag:     '<path d="M12.6 2.6A2 2 0 0 0 11.2 2H4a2 2 0 0 0-2 2v7.2a2 2 0 0 0 .6 1.4l8.7 8.7a2.4 2.4 0 0 0 3.4 0l6.6-6.6a2.4 2.4 0 0 0 0-3.4z"/><circle cx="7.5" cy="7.5" r="1.5"/>',
    more:    '<circle cx="5" cy="12" r="1"/><circle cx="12" cy="12" r="1"/><circle cx="19" cy="12" r="1"/>',
    clock:   '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
    alert:   '<path d="m21.7 18-8-14a2 2 0 0 0-3.5 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.7-3Z"/><path d="M12 9v4M12 17h.01"/>',
    ok:      '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
    bad:     '<circle cx="12" cy="12" r="10"/><path d="m15 9-6 6M9 9l6 6"/>',
    lock:    '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/>',
    unlock:  '<rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 9.9-1"/>',
    refresh: '<path d="M21 12a9 9 0 1 1-3-6.7L21 8"/><path d="M21 3v5h-5"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l4 2"/>',
    x:       '<path d="M18 6 6 18M6 6l12 12"/>',
    arrow:   '<path d="M5 12h14M12 5l7 7-7 7"/>',
    chat:    '<path d="M7.9 20A9 9 0 1 0 4 16.1L2 22Z"/>',
    eye:     '<path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    external:'<path d="M15 3h6v6M10 14 21 3M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6"/>',
    calendar:'<rect x="3" y="4" width="18" height="18" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/>'
  };
  /** Devuelve el SVG de un ícono por nombre (clase .ico para tamaño y trazo). */
  function icon(name, extra) {
    return `<svg class="ico${extra ? " " + extra : ""}" viewBox="0 0 24 24" aria-hidden="true">${ICONS[name] || ""}</svg>`;
  }

  /** Escapa texto antes de insertarlo en HTML. */
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

  /** Aviso breve arriba a la derecha. kind: "" (verde) | "err" (rojo) | "info" (gris). */
  function toast(msg, kind = "") {
    document.querySelectorAll(".toast").forEach((t) => t.remove()); // uno a la vez, sin amontonar
    const d = document.createElement("div");
    d.className = "toast" + (kind ? " " + kind : "");
    d.setAttribute("role", "status");
    d.textContent = msg;
    document.body.appendChild(d);
    setTimeout(() => d.remove(), 2800);
  }

  /**
   * Visor de factura: muestra un PDF (Blob) en un modal grande antes de descargar.
   * opts = { title, blob, actions: [{ label, ico, cls, onClick }] }
   * Fondo y ventana entran/salen juntos (250/200 ms). En celulares que no muestran PDF
   * dentro de la página queda el botón "Abrir en pestaña nueva".
   */
  function preview(opts) {
    const url = URL.createObjectURL(opts.blob);
    const ov = document.createElement("div");
    ov.className = "overlay pv";
    ov.innerHTML = `
      <div class="dialog pv-dialog" role="dialog" aria-modal="true" aria-label="${esc(opts.title)}">
        <div class="pv-head">
          <span class="dialog-ico">${icon("file")}</span>
          <div class="pv-title"><h3>${esc(opts.title)}</h3><span>Vista previa · revisa antes de descargar</span></div>
          <a class="btn btn-sec btn-sm" href="${url}" target="_blank" rel="noopener">${icon("external")}<span class="pv-hide">Abrir en pestaña nueva</span></a>
          <button class="icon-btn pv-x" type="button" aria-label="Cerrar">${icon("x")}</button>
        </div>
        <iframe class="pv-frame" src="${url}#toolbar=1&view=FitH" title="Vista previa de la factura"></iframe>
        <div class="dialog-foot pv-foot"></div>
      </div>`;
    const foot = ov.querySelector(".pv-foot");
    const cerrar = () => {
      ov.classList.remove("show");
      document.removeEventListener("keydown", onKey);
      setTimeout(() => { ov.remove(); URL.revokeObjectURL(url); }, 220); // espera la salida (200 ms)
    };
    const onKey = (e) => { if (e.key === "Escape") cerrar(); };
    (opts.actions || []).forEach((a) => {
      const b = document.createElement("button");
      b.type = "button"; b.className = "btn " + (a.cls || "");
      b.innerHTML = (a.ico ? icon(a.ico) : "") + esc(a.label);
      b.onclick = async () => {
        b.disabled = true;
        try { await a.onClick(); }
        catch (err) { console.error("Acción del visor falló:", err); toast("No se pudo completar la acción", "err"); }
        finally { b.disabled = false; }
      };
      foot.appendChild(b);
    });
    ov.querySelector(".pv-x").onclick = cerrar;
    ov.addEventListener("click", (e) => { if (e.target === ov) cerrar(); });
    document.addEventListener("keydown", onKey);
    document.body.appendChild(ov);
    requestAnimationFrame(() => ov.classList.add("show"));
    return { close: cerrar };
  }

  /**
   * Confirmación propia (reemplaza la ventana gris del navegador): centrada, con el fondo desenfocado.
   * opts = { title, message, ok: "Eliminar", cancel: "Cancelar", danger: true }
   * Devuelve una promesa: true si confirma, false si cancela (Esc, clic fuera o Cancelar).
   */
  function confirmar(opts) {
    return new Promise((resolve) => {
      const o = Object.assign({ title: "¿Confirmar?", message: "", ok: "Aceptar", cancel: "Cancelar", danger: false }, opts);
      const ov = document.createElement("div");
      ov.className = "overlay";
      ov.innerHTML = `
        <div class="dialog cf" role="alertdialog" aria-modal="true" aria-labelledby="cfT" aria-describedby="cfM">
          <div class="cf-ico${o.danger ? " is-danger" : ""}">${icon(o.danger ? "alert" : "ok")}</div>
          <h3 id="cfT">${esc(o.title)}</h3>
          ${o.message ? `<p id="cfM">${esc(o.message)}</p>` : ""}
          <div class="cf-acts">
            <button type="button" class="btn btn-sec" data-r="0">${esc(o.cancel)}</button>
            <button type="button" class="btn ${o.danger ? "btn-rojo" : ""}" data-r="1">${esc(o.ok)}</button>
          </div>
        </div>`;
      // Cierra con salida animada (200 ms) y responde
      const fin = (r) => {
        document.removeEventListener("keydown", onKey);
        ov.classList.remove("show");
        setTimeout(() => ov.remove(), 220);
        resolve(r);
      };
      const onKey = (e) => { if (e.key === "Escape") fin(false); if (e.key === "Enter") fin(true); };
      ov.addEventListener("click", (e) => {
        if (e.target === ov) return fin(false);
        const b = e.target.closest("button[data-r]");
        if (b) fin(b.dataset.r === "1");
      });
      document.addEventListener("keydown", onKey);
      document.body.appendChild(ov);
      requestAnimationFrame(() => { ov.classList.add("show"); ov.querySelector('[data-r="0"]').focus(); });
    });
  }

  /** Descarga un Blob con un nombre de archivo. */
  function saveBlob(blob, name) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url; a.download = name; a.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  // ── Sesión guardada por el login ──
  let user = null;
  try { user = JSON.parse(localStorage.getItem("user") || "null"); }
  catch (e) { console.error("Sesión dañada en localStorage:", e); }
  const token = localStorage.getItem("token");

  // Opciones del menú (se muestran según los módulos del usuario; admin ve todo)
  const mods = (user && user.modules) || [];
  const isAdmin = !!user && user.role === "admin";
  const NAV = [
    { sec: "General" },
    { k: "dashboard", href: "/dashboard", ico: "home",    t: "Inicio",               s: "Resumen del día",          show: true },
    { sec: "Facturación" },
    { k: "medical",   href: "/medical",   ico: "steth",   t: "Facturación médica",   s: "Pacientes y estudios",     show: isAdmin || mods.includes("medical") },
    { k: "personal",  href: "/personal",  ico: "receipt", t: "Facturación personal", s: "Servicios y clientes",     show: isAdmin || mods.includes("personal") },
    { k: "tasks",     href: "/tasks",     ico: "tasks",   t: "Tareas",               s: "Pendientes y recordatorios", show: isAdmin || mods.includes("tasks") },
    { sec: "Sistema" },
    { k: "admin",     href: "/admin",     ico: "users",   t: "Usuarios",             s: "Accesos y permisos",       show: isAdmin },
    { k: "logs",      href: "/login-history", ico: "shield", t: "Sesiones",          s: "Historial de ingresos",    show: true }
  ];

  /** Pinta el menú lateral en <aside id="side">. */
  function renderSide(page) {
    const side = document.getElementById("side");
    if (!side || !user) return;
    // Quita títulos de sección que se quedaron sin opciones visibles
    const items = NAV.filter((n, i) => n.sec ? NAV.slice(i + 1).find((m) => m.sec || m.show)?.show === true : n.show);
    const name = user.name || user.username || "Usuario";
    side.className = "side";
    side.setAttribute("aria-label", "Menú principal");
    side.innerHTML = `
      <div class="side-head">
        <img class="side-logo" src="/icons/icon-192.png" alt="">
        <div><div class="side-name">Facturador FL</div><div class="side-sub">Gestión clínica</div></div>
      </div>
      <nav class="side-nav">
        ${items.map((n) => n.sec
          ? `<div class="side-label">${esc(n.sec)}</div>`
          : `<a class="nav-btn${n.k === page ? " is-active" : ""}" href="${n.href}"${n.k === page ? ' aria-current="page"' : ""}>
               <span class="nav-ico">${icon(n.ico)}</span>
               <span class="nav-txt">${esc(n.t)}<small>${esc(n.s)}</small></span></a>`).join("")}
      </nav>
      <div class="side-foot">
        <div class="side-user"><span class="avatar">${esc(name[0].toUpperCase())}</span>
          <div style="min-width:0"><b>${esc(name)}</b><span>${isAdmin ? "Administrador" : "Usuario"}</span></div></div>
        <button class="side-out" id="btnLogout" type="button">${icon("logout")} Cerrar sesión</button>
        <div class="side-brand">© 2026 Felix Linares</div>
      </div>`;
    // Fondo del cajón en celular (se cierra al tocar fuera)
    if (!document.querySelector(".side-backdrop")) {
      const bd = document.createElement("div");
      bd.className = "side-backdrop";
      bd.onclick = () => document.body.classList.remove("nav-open");
      side.after(bd);
    }
    document.getElementById("btnLogout").onclick = logout;
  }

  /** Pinta la barra superior en <header id="topbar">. */
  function renderTop(title) {
    const top = document.getElementById("topbar");
    if (!top) return;
    top.className = "topbar";
    const fecha = new Date().toLocaleDateString("es-CO", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
    top.innerHTML = `
      <button class="menu-btn" type="button" aria-label="Abrir menú">${icon("menu")}</button>
      <div class="crumb"><span class="pre">Facturador FL / </span><b>${esc(title)}</b></div>
      <span class="spacer"></span>
      <span class="date">${esc(fecha)}</span>
      <a class="btn btn-sec btn-sm" href="https://wa.me/573183979833" target="_blank" rel="noopener">${icon("chat")}<span class="lbl-sop">Soporte</span></a>`;
    top.querySelector(".menu-btn").onclick = () => document.body.classList.toggle("nav-open");
  }

  /** Cierra la sesión en el servidor y vuelve al login. */
  async function logout() {
    try { await fetch("/api/auth/logout", { method: "POST", headers: { Authorization: `Bearer ${token}` } }); }
    catch (e) { console.error("Cierre de sesión falló:", e); }
    localStorage.clear();
    window.location.href = "/";
  }

  // Escape cierra el cajón del menú en celular
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") document.body.classList.remove("nav-open"); });

  // App instalable: registra el service worker (red primero; no guarda datos de la API)
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch((e) => console.error("Service worker no registrado:", e));
  }

  window.FL = { icon, esc, toast, preview, saveBlob, confirm: confirmar, user, token, isAdmin };

  // Este archivo se carga al final del <body>: el DOM ya está listo
  renderSide(document.body.dataset.page || "");
  renderTop(document.body.dataset.title || "");
  // Rellena los íconos declarados en el HTML: <i data-ico="plus"></i>
  document.querySelectorAll("[data-ico]").forEach((el) => { el.outerHTML = icon(el.dataset.ico); });
})();
