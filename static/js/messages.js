/* WhatsApp-style near-real-time messaging client with polling & secure attachments. */

(function () {
  "use strict";

  var ui = window.BriefReadyUI || {};

  function formatIstTimestamp(value) {
    var raw = String(value || "").trim();
    if (!raw) return "";
    var date = new Date(raw.replace(" ", "T") + "Z");
    if (Number.isNaN(date.getTime())) return raw;
    var parts = new Intl.DateTimeFormat("en-IN", {
      timeZone: "Asia/Kolkata",
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      hour12: true,
    }).formatToParts(date).reduce(function (result, part) {
      result[part.type] = part.value;
      return result;
    }, {});
    return parts.day + "-" + parts.month + "-" + parts.year + " " + parts.hour + ":" + parts.minute + " " + parts.dayPeriod;
  }

  function getCsrf() {
    if (ui.getCsrfToken) return ui.getCsrfToken();
    var meta = document.querySelector('meta[name="csrf-token"]');
    return meta ? meta.getAttribute("content") || "" : "";
  }

  function init() {
    var app = document.getElementById("messaging-app");
    if (!app) return;

    var convId = app.getAttribute("data-conversation-id");
    var currentUserId = Number(app.getAttribute("data-current-user-id") || 0);
    var threadEl = document.getElementById("msg-thread");
    var formEl = document.getElementById("msg-send-form");
    var bodyInput = document.getElementById("msg-body-input");
    var fileInput = document.getElementById("msg-file-input");
    var fileLabel = document.getElementById("msg-file-label");
    var errorEl = document.getElementById("msg-error");
    var loadMoreBtn = document.getElementById("msg-load-more");
    var lastDateRendered = app.getAttribute("data-last-date") || "";
    var lastMsgId = Number(app.getAttribute("data-last-id") || 0);
    var firstMsgId = Number(app.getAttribute("data-first-id") || 0);

    if (threadEl) threadEl.scrollTop = threadEl.scrollHeight;

    if (fileInput && fileLabel) {
      fileInput.addEventListener("change", function () {
        if (fileInput.files && fileInput.files.length) {
          fileLabel.textContent = "Attached: " + fileInput.files[0].name;
        } else {
          fileLabel.textContent = "Attach";
        }
      });
    }

    function showError(msg) {
      if (!errorEl) return;
      errorEl.textContent = msg || "";
      errorEl.hidden = !msg;
    }

    function formatSize(bytes) {
      if (bytes < 1024) return bytes + " B";
      if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + " KB";
      return (bytes / (1024 * 1024)).toFixed(1) + " MB";
    }

    function buildMessageNode(msg) {
      var isSent = Number(msg.sender_id) === currentUserId;
      var row = document.createElement("div");
      row.className = "msg-bubble-row " + (isSent ? "is-sent" : "is-received");
      row.setAttribute("data-msg-id", String(msg.id));

      var bubble = document.createElement("div");
      bubble.className = "msg-bubble";
      if (msg.body) {
        var textNode = document.createElement("div");
        textNode.textContent = msg.body;
        bubble.appendChild(textNode);
      }

      if (msg.attachments && msg.attachments.length) {
        msg.attachments.forEach(function (att) {
          var url = "/attachments/" + encodeURIComponent(String(att.id));
          if (att.is_image) {
            var link = document.createElement("a");
            link.href = url;
            link.target = "_blank";
            link.rel = "noopener noreferrer";
            var img = document.createElement("img");
            img.src = url;
            img.alt = att.original_filename;
            img.className = "msg-att-img";
            link.appendChild(img);
            bubble.appendChild(link);
          } else {
            var dl = document.createElement("a");
            dl.href = url + "?download=1";
            dl.className = "msg-att-link";
            dl.textContent = "Download " + att.original_filename + " (" + formatSize(att.size_bytes) + ")";
            bubble.appendChild(dl);
          }
        });
      }

      var meta = document.createElement("div");
      meta.className = "msg-meta";
      var timeStr = formatIstTimestamp(msg.created_at);
      var receipt = "";
      if (isSent) {
        receipt = msg.read_at ? " · Seen" : (msg.delivered_at ? " · Delivered" : "");
      }
      meta.textContent = (isSent ? "You" : (msg.sender_name || "Participant")) + " · " + timeStr + receipt;

      row.appendChild(bubble);
      row.appendChild(meta);
      return row;
    }

    function appendMessages(list, scrollBottom) {
      if (!threadEl || !list || !list.length) return;
      list.forEach(function (msg) {
        if (threadEl.querySelector('[data-msg-id="' + msg.id + '"]')) return;
        var msgDate = String(msg.created_date || String(msg.created_at || "").slice(0, 10));
        if (msgDate && msgDate !== lastDateRendered) {
          var sep = document.createElement("div");
          sep.className = "msg-date-sep";
          sep.textContent = msgDate;
          threadEl.appendChild(sep);
          lastDateRendered = msgDate;
        }
        threadEl.appendChild(buildMessageNode(msg));
        if (Number(msg.id) > lastMsgId) lastMsgId = Number(msg.id);
        if (!firstMsgId || Number(msg.id) < firstMsgId) firstMsgId = Number(msg.id);
      });
      if (scrollBottom) threadEl.scrollTop = threadEl.scrollHeight;
    }

    if (formEl && convId) {
      formEl.addEventListener("submit", function (e) {
        e.preventDefault();
        showError("");
        var body = bodyInput ? bodyInput.value.trim() : "";
        var hasFile = fileInput && fileInput.files && fileInput.files.length > 0;
        if (!body && !hasFile) {
          showError("Enter a message or choose a supported file (PNG, JPG, WebP, GIF, PDF, TXT).");
          return;
        }
        var fd = new FormData();
        fd.append("csrf_token", getCsrf());
        fd.append("body", body);
        if (hasFile) fd.append("attachment", fileInput.files[0]);

        fetch("/api/messages/" + encodeURIComponent(convId) + "/send", {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-CSRF-Token": getCsrf() },
          body: fd,
        })
          .then(function (r) {
            return r.json().then(function (data) { return { ok: r.ok, data: data }; });
          })
          .then(function (res) {
            if (!res.ok) {
              showError(res.data.message || "Unable to send message.");
              return;
            }
            appendMessages([res.data.message], true);
            if (bodyInput) bodyInput.value = "";
            if (fileInput) fileInput.value = "";
            if (fileLabel) fileLabel.textContent = "Attach";
          })
          .catch(function () {
            showError("Network error while sending message.");
          });
      });
    }

    if (loadMoreBtn && convId) {
      loadMoreBtn.addEventListener("click", function () {
        if (!firstMsgId) return;
        loadMoreBtn.disabled = true;
        fetch("/api/messages/" + encodeURIComponent(convId) + "?before_id=" + firstMsgId + "&limit=40&mark_read=0", {
          credentials: "same-origin",
        })
          .then(function (r) { return r.json(); })
          .then(function (data) {
            if (data.messages && data.messages.length && threadEl) {
              var frag = document.createDocumentFragment();
              data.messages.forEach(function (msg) {
                if (!threadEl.querySelector('[data-msg-id="' + msg.id + '"]')) {
                  frag.appendChild(buildMessageNode(msg));
                  if (!firstMsgId || Number(msg.id) < firstMsgId) firstMsgId = Number(msg.id);
                }
              });
              threadEl.insertBefore(frag, loadMoreBtn.nextSibling);
            }
            if (!data.has_more) loadMoreBtn.hidden = true;
            loadMoreBtn.disabled = false;
          })
          .catch(function () { loadMoreBtn.disabled = false; });
      });
    }

    // Near-real-time polling every 4 seconds while tab is visible
    if (convId) {
      setInterval(function () {
        if (document.hidden) return;
        var url = "/api/messages/" + encodeURIComponent(convId) + "?after_id=" + lastMsgId + "&mark_read=1";
        fetch(url, { credentials: "same-origin" })
          .then(function (r) { return r.ok ? r.json() : null; })
          .then(function (data) {
            if (data && data.messages && data.messages.length) {
              appendMessages(data.messages, true);
            }
          })
          .catch(function () { /* ignore transient poll errors */ });
      }, 4000);
    }
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
