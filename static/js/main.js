/* BriefReady client-side interactions (Stage 1) */

(function () {
  "use strict";

  const THEME_STORAGE_KEY = "briefready-theme";

  function applyTheme(theme) {
    const normalized = theme === "dark" ? "dark" : "light";
    document.documentElement.setAttribute("data-theme", normalized);
    try {
      window.localStorage.setItem(THEME_STORAGE_KEY, normalized);
    } catch (_err) {
      // Ignore storage errors (e.g., private browsing restrictions).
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

    const currentTheme = document.documentElement.getAttribute("data-theme") || "light";
    applyTheme(currentTheme);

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
        const targetId = button.getAttribute("data-toggle-password");
        const input = document.getElementById(targetId);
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
        if (alert) {
          alert.remove();
        }
      });
    });
  }

  function initRoleHintSync() {
    const roleHint = document.getElementById("role-context-hint");
    const roleInputs = document.querySelectorAll('input[name="role"]');
    if (!roleHint || !roleInputs.length) return;

    const messages = {
      client: "Client accounts unlock design discovery, AI requirement briefs (upcoming), and freelancer quotes.",
      freelancer: "Freelancer accounts unlock design uploads, custom pricing controls, and incoming project requests.",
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

  document.addEventListener("DOMContentLoaded", function () {
    initThemeToggle();
    initMobileNav();
    initPasswordToggles();
    initAlertDismiss();
    initRoleHintSync();
  });
})();
