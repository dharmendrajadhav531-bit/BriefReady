/* Shared helpers for Requirement Approvals, Scope Diff refresh, and Contextual AI Assistants. */

(function () {
  "use strict";

  function csrfToken() {
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  }

  function postJson(url, payload) {
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRF-Token": csrfToken(),
      },
      body: JSON.stringify(payload || {}),
    }).then(function (r) {
      return r.json().then(function (data) { return { ok: r.ok, data: data }; });
    });
  }

  function initAssistantWidget() {
    var forms = document.querySelectorAll("[data-assistant-form]");
    forms.forEach(function (form) {
      var endpoint = form.getAttribute("data-endpoint");
      var reqId = form.getAttribute("data-request-id") || "";
      var input = form.querySelector("[data-assistant-input]");
      var output = form.parentElement.querySelector("[data-assistant-output]");
      var errEl = form.parentElement.querySelector("[data-assistant-error]");
      var btn = form.querySelector("button[type='submit']");

      form.parentElement.querySelectorAll("[data-quick-prompt]").forEach(function (chip) {
        chip.addEventListener("click", function () {
          if (input) input.value = chip.getAttribute("data-quick-prompt") || "";
          form.dispatchEvent(new Event("submit", { cancelable: true }));
        });
      });

      form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!endpoint || !input) return;
        var prompt = input.value.trim();
        if (!prompt) return;
        if (errEl) { errEl.hidden = true; errEl.textContent = ""; }
        if (btn) btn.disabled = true;

        var payload = { prompt: prompt };
        if (reqId) payload.request_id = Number(reqId);

        postJson(endpoint, payload)
          .then(function (res) {
            if (!res.ok) {
              if (errEl) { errEl.textContent = res.data.message || "Assistant error."; errEl.hidden = false; }
            } else if (output) {
              output.hidden = false;
              output.textContent = res.data.message || "";
            }
          })
          .catch(function () {
            if (errEl) { errEl.textContent = "Unable to reach assistant endpoint."; errEl.hidden = false; }
          })
          .finally(function () {
            if (btn) btn.disabled = false;
          });
      });
    });
  }

  function initRequirementApprovals() {
    var panel = document.getElementById("requirements-panel");
    if (!panel) return;
    var reqId = panel.getAttribute("data-request-id");
    var addForm = document.getElementById("add-requirement-form");
    var feedback = document.getElementById("req-feedback");

    function setMsg(msg, isError) {
      if (!feedback) return;
      feedback.hidden = !msg;
      feedback.className = "alert " + (isError ? "alert-error" : "alert-success");
      feedback.textContent = msg;
    }

    if (addForm && reqId) {
      addForm.addEventListener("submit", function (e) {
        e.preventDefault();
        var desc = addForm.querySelector("[name='description']").value.trim();
        var cat = addForm.querySelector("[name='category']").value.trim();
        postJson("/api/requests/" + encodeURIComponent(reqId) + "/requirements", {
          description: desc,
          category: cat || "Scope Addition",
        }).then(function (res) {
          if (!res.ok) {
            setMsg(res.data.message || "Could not add requirement.", true);
            return;
          }
          setMsg("Requirement added. Refreshing tracker…", false);
          window.location.reload();
        });
      });
    }

    panel.querySelectorAll("[data-req-status-btn]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var id = btn.getAttribute("data-req-id");
        var status = btn.getAttribute("data-req-status-btn");
        postJson("/api/requirements/" + encodeURIComponent(id) + "/update", {
          status: status,
          note: "Updated via approval tracker",
        }).then(function (res) {
          if (!res.ok) {
            setMsg(res.data.message || "Unable to update status.", true);
            return;
          }
          window.location.reload();
        });
      });
    });

    panel.querySelectorAll("[data-req-edit-form]").forEach(function (f) {
      f.addEventListener("submit", function (e) {
        e.preventDefault();
        var id = f.getAttribute("data-req-edit-form");
        var desc = f.querySelector("input[name='description']").value.trim();
        postJson("/api/requirements/" + encodeURIComponent(id) + "/update", {
          description: desc,
          note: "Edited requirement wording",
        }).then(function (res) {
          if (!res.ok) {
            setMsg(res.data.message || "Unable to save edit.", true);
            return;
          }
          window.location.reload();
        });
      });
    });

    panel.querySelectorAll("[data-req-remove-btn]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var id = btn.getAttribute("data-req-remove-btn");
        postJson("/api/requirements/" + encodeURIComponent(id) + "/remove", {
          note: "Removed from active scope",
        }).then(function (res) {
          if (!res.ok) {
            setMsg(res.data.message || "Unable to remove requirement.", true);
            return;
          }
          window.location.reload();
        });
      });
    });
  }

  function init() {
    initAssistantWidget();
    initRequirementApprovals();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
