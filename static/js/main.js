(function () {
  "use strict";

  const THEME_STORAGE_KEY = "briefready-theme";

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function clearNode(node) {
    while (node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function fallbackCopyText(text) {
    const temp = document.createElement("textarea");
    temp.value = text;
    temp.setAttribute("readonly", "");
    temp.style.position = "fixed";
    temp.style.left = "-9999px";
    document.body.appendChild(temp);
    temp.select();
    let ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (_err) {
      ok = false;
    }
    document.body.removeChild(temp);
    return ok;
  }

  async function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch (_err) {
        return fallbackCopyText(text);
      }
    }
    return fallbackCopyText(text);
  }

  function getCsrfToken() {
    const meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  }

  // Shared helpers reused by clarify.js and customize.js to avoid duplication.
  window.BriefReadyUI = { el, clearNode, copyText, getCsrfToken };

  function applyTheme(theme) {
    const normalized = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", normalized);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, normalized);
    } catch (_err) {
      // Storage may be unavailable in restricted browsing contexts.
    }

    const toggle = document.getElementById("theme-toggle");
    if (toggle) {
      const nextLabel = normalized === "dark" ? "Switch to light theme" : "Switch to dark theme";
      toggle.setAttribute("aria-label", nextLabel);
      toggle.setAttribute("title", nextLabel);
    }
  }

  function initThemeToggle() {
    const toggle = document.getElementById("theme-toggle");
    if (!toggle) return;

    applyTheme(document.documentElement.getAttribute("data-theme") || "light");

    toggle.addEventListener("click", function () {
      const active = document.documentElement.getAttribute("data-theme") === "dark" ? "dark" : "light";
      applyTheme(active === "dark" ? "light" : "dark");
    });
  }

  function initMobileNav() {
    const navToggle = document.getElementById("nav-toggle");
    const navMenu = document.getElementById("nav-menu");
    if (!navToggle || !navMenu) return;

    function closeMenu() {
      navMenu.classList.remove("is-open");
      navToggle.setAttribute("aria-expanded", "false");
    }

    navToggle.addEventListener("click", function () {
      const isOpen = navMenu.classList.toggle("is-open");
      navToggle.setAttribute("aria-expanded", String(isOpen));
    });

    navMenu.querySelectorAll("a").forEach(function (link) {
      link.addEventListener("click", closeMenu);
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && navMenu.classList.contains("is-open")) {
        closeMenu();
        navToggle.focus();
      }
    });
  }

  function initPasswordToggles() {
    document.querySelectorAll("[data-toggle-password]").forEach(function (button) {
      button.addEventListener("click", function () {
        const input = document.getElementById(button.getAttribute("data-toggle-password"));
        if (!input) return;

        const isHidden = input.type === "password";
        input.type = isHidden ? "text" : "password";
        button.textContent = isHidden ? "Hide" : "Show";
        button.setAttribute("aria-pressed", String(isHidden));
      });
    });
  }

  function initAlertDismiss() {
    document.querySelectorAll("[data-dismiss-alert]").forEach(function (button) {
      button.addEventListener("click", function () {
        const alert = button.closest(".alert");
        if (alert) alert.remove();
      });
    });
  }

  function initRoleHintSync() {
    const roleHint = document.getElementById("role-context-hint");
    const roleInputs = document.querySelectorAll('input[name="role"]');
    if (!roleHint || !roleInputs.length) return;

    const messages = {
      client: "Client accounts unlock design discovery, rule-based brief clarification, customization requests, and freelancer quotes.",
      freelancer: "Freelancer accounts unlock profile editing, design uploads, custom pricing controls, and quotation management.",
    };

    function updateHint() {
      const checked = document.querySelector('input[name="role"]:checked');
      if (checked && messages[checked.value]) {
        roleHint.textContent = messages[checked.value];
      }
    }

    roleInputs.forEach(function (input) {
      input.addEventListener("change", updateHint);
    });
    updateHint();
  }

  function initConfirmForms() {
    document.querySelectorAll("form[data-confirm]").forEach(function (form) {
      form.addEventListener("submit", function (event) {
        const message = form.getAttribute("data-confirm");
        if (message && !window.confirm(message)) {
          event.preventDefault();
        }
      });
    });
  }

  document.addEventListener("DOMContentLoaded", function () {
    initThemeToggle();
    initMobileNav();
    initPasswordToggles();
    initAlertDismiss();
    initRoleHintSync();
    initConfirmForms();
  });
})();
