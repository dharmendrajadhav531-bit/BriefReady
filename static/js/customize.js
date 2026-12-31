(function () {
  "use strict";

  const { el, clearNode, copyText, getCsrfToken } = window.BriefReadyUI;
  const SAMPLE_CUSTOMIZATION = {
    color_changes: "Switch accents to darker navy and warm cream",
    font_preferences: "Clean modern sans-serif",
    layout_changes: "Keep hero simpler and highlight featured products near the top",
    pages_changes: "Add an FAQ page; not sure if I need a blog yet",
    features_to_add: "Customers should browse products with search and contact me via WhatsApp",
    content_changes: "Replace demo photos and text with my clothing brand story",
    reference_url: "https://example.com",
    additional_instructions: "I haven't decided my customization budget or launch timeline yet.",
  };

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("customize-form");
    if (!form) return;

    const analyzeUrl = form.getAttribute("data-analyze-url");
    const saveUrl = form.getAttribute("data-save-url");

    const fieldNames = [
      "color_changes",
      "font_preferences",
      "layout_changes",
      "pages_changes",
      "features_to_add",
      "content_changes",
      "reference_url",
      "additional_instructions",
    ];

    const loadExampleBtn = document.getElementById("load-custom-example-btn");
    const resetBtn = document.getElementById("custom-reset-btn");
    const analyzeBtn = document.getElementById("custom-analyze-btn");
    const saveBtn = document.getElementById("custom-save-btn");
    const copyBtn = document.getElementById("custom-copy-btn");
    const restoreBtn = document.getElementById("custom-restore-btn");

    const errorBox = document.getElementById("custom-error");
    const errorText = document.getElementById("custom-error-text");
    const successBox = document.getElementById("custom-success");
    const successTitle = document.getElementById("custom-success-title");
    const successText = document.getElementById("custom-success-text");
    const successLink = document.getElementById("custom-success-link");

    const loadingCard = document.getElementById("custom-loading");
    const resultsWrap = document.getElementById("custom-results");
    const warningBanner = document.getElementById("custom-brief-warning");
    const warningText = document.getElementById("custom-brief-warning-text");
    const guidanceList = document.getElementById("custom-guidance-list");

    const engineBadge = document.getElementById("custom-engine-badge");
    const analysisNote = document.getElementById("custom-analysis-note");

    const originalEl = document.getElementById("custom-original");
    const confirmedEl = document.getElementById("custom-confirmed");
    const unclearEl = document.getElementById("custom-unclear");
    const missingEl = document.getElementById("custom-missing");
    const deliverablesEl = document.getElementById("custom-deliverables");
    const questionsEl = document.getElementById("custom-questions");

    const countConfirmed = document.getElementById("custom-count-confirmed");
    const countUnclear = document.getElementById("custom-count-unclear");
    const countMissing = document.getElementById("custom-count-missing");
    const countDeliverables = document.getElementById("custom-count-deliverables");
    const countQuestions = document.getElementById("custom-count-questions");

    const editableBrief = document.getElementById("custom-editable-brief");
    const editedPill = document.getElementById("custom-edited-pill");
    const copyStatus = document.getElementById("custom-copy-status");

    let generatedBriefSnapshot = "";
    let copyTimer = null;

    function getPayload() {
      const data = {};
      fieldNames.forEach(function (name) {
        const input = document.getElementById(name);
        data[name] = input ? input.value.trim() : "";
      });
      return data;
    }

    function hasAnyField(payload) {
      return fieldNames.some(function (name) {
        return Boolean(payload[name]);
      });
    }

    function showError(message) {
      errorText.textContent = message;
      errorBox.hidden = false;
      successBox.hidden = true;
    }

    function clearAlerts() {
      errorBox.hidden = true;
      errorText.textContent = "";
      successBox.hidden = true;
    }

    function setButtonLoading(btn, isLoading, busyLabel, idleLabel) {
      btn.disabled = isLoading;
      btn.classList.toggle("is-loading", isLoading);
      btn.setAttribute("aria-busy", String(isLoading));
      const label = btn.querySelector(".btn-label");
      if (label) label.textContent = isLoading ? busyLabel : idleLabel;
    }

    function renderEmpty(listNode, message) {
      listNode.appendChild(el("li", "clarify-item clarify-item-empty", message));
    }

    function renderAnalysis(data) {
      const sections = data.sections || {};
      const quality = data.input_quality || {};

      engineBadge.textContent = data.llm_connected
        ? "Live LLM Connected"
        : "Local Rule-Based Analysis";
      analysisNote.textContent = data.analysis_note || "";

      if (quality.status === "too_brief") {
        warningText.textContent =
          " (" + quality.word_count + " words). Add more detail for an accurate quote:";
        clearNode(guidanceList);
        (quality.guidance || []).forEach(function (tip) {
          guidanceList.appendChild(el("li", "", tip));
        });
        warningBanner.hidden = false;
      } else {
        warningBanner.hidden = true;
        clearNode(guidanceList);
      }

      originalEl.textContent = sections.original_request || "";

      // Confirmed
      clearNode(confirmedEl);
      const confirmed = sections.confirmed_requirements || [];
      countConfirmed.textContent = String(confirmed.length);
      if (!confirmed.length) {
        renderEmpty(confirmedEl, "No confirmed requirements yet.");
      } else {
        confirmed.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("span", "pill pill-success", item.category));
          top.appendChild(el("strong", "", item.detail));
          li.appendChild(top);
          if (item.source_field) {
            li.appendChild(el("div", "clarify-item-meta", "Source: " + item.source_field));
          }
          confirmedEl.appendChild(li);
        });
      }

      // Unclear
      clearNode(unclearEl);
      const unclear = sections.unclear_requirements || [];
      countUnclear.textContent = String(unclear.length);
      if (!unclear.length) {
        renderEmpty(unclearEl, "No ambiguous phrases flagged, pending freelancer review.");
      } else {
        unclear.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.topic));
          top.appendChild(el("span", "pill pill-warning", item.current_status));
          li.appendChild(top);
          li.appendChild(el("p", "clarify-item-desc", item.issue));
          unclearEl.appendChild(li);
        });
      }

      // Missing
      clearNode(missingEl);
      const missing = sections.missing_decisions || [];
      countMissing.textContent = String(missing.length);
      if (!missing.length) {
        renderEmpty(missingEl, "No missing decisions flagged.");
      } else {
        missing.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.item));
          top.appendChild(el("span", "pill pill-purple", item.status));
          li.appendChild(top);
          li.appendChild(el("p", "clarify-item-desc", item.reason));
          missingEl.appendChild(li);
        });
      }

      // Deliverables
      clearNode(deliverablesEl);
      const deliverables = sections.deliverables_checklist || [];
      countDeliverables.textContent = String(deliverables.length);
      if (!deliverables.length) {
        renderEmpty(deliverablesEl, "No deliverables generated.");
      } else {
        deliverables.forEach(function (item) {
          const li = el("li", "clarify-item clarify-check-item");
          const isTbc = String(item.status).toLowerCase().includes("to be confirmed");
          const marker = el("span", isTbc ? "check-marker is-tbc" : "check-marker", isTbc ? "?" : "✓");
          marker.setAttribute("aria-hidden", "true");
          const body = el("div", "clarify-check-body");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.item));
          top.appendChild(el("span", isTbc ? "pill pill-neutral" : "pill pill-blue", item.status));
          body.appendChild(top);
          body.appendChild(el("div", "clarify-item-meta", item.basis));
          li.appendChild(marker);
          li.appendChild(body);
          deliverablesEl.appendChild(li);
        });
      }

      // Questions
      clearNode(questionsEl);
      const questions = sections.questions_to_ask_client || [];
      countQuestions.textContent = String(questions.length);
      if (!questions.length) {
        questionsEl.appendChild(el("li", "clarify-question-item", "No additional questions generated."));
      } else {
        questions.forEach(function (q, index) {
          const li = el("li", "clarify-question-item");
          li.appendChild(el("span", "question-num", String(index + 1)));
          const body = el("div", "question-body");
          const head = el("div", "question-head");
          head.appendChild(el("span", "pill pill-blue", q.category));
          body.appendChild(head);
          body.appendChild(el("strong", "question-text", q.question));
          body.appendChild(el("p", "clarify-item-meta", "Why it matters: " + q.why_it_matters));
          li.appendChild(body);
          questionsEl.appendChild(li);
        });
      }

      generatedBriefSnapshot = sections.structured_project_brief || "";
      editableBrief.value = generatedBriefSnapshot;
      editedPill.hidden = true;
      restoreBtn.hidden = true;
      copyStatus.textContent = "";

      resultsWrap.hidden = false;
      resultsWrap.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    async function handleAnalyze(event) {
      event.preventDefault();
      clearAlerts();
      const payload = getPayload();
      if (!hasAnyField(payload)) {
        showError("Please describe at least one customization change before running analysis.");
        document.getElementById("color_changes").focus();
        return;
      }

      setButtonLoading(analyzeBtn, true, "Analyzing...", "Analyze Customization");
      loadingCard.hidden = false;
      resultsWrap.hidden = true;

      try {
        const res = await fetch(analyzeUrl, {
          method: "POST",
          headers: { "Content-Type": "application/json", Accept: "application/json" },
          body: JSON.stringify(payload),
        });
        let data = null;
        try {
          data = await res.json();
        } catch (_err) {
          data = null;
        }
        if (!res.ok) {
          showError((data && data.message) || "Unable to analyze customization (HTTP " + res.status + ").");
          return;
        }
        renderAnalysis(data);
      } catch (_err) {
        showError("Network error while contacting the BriefReady server. Please verify Flask is running.");
      } finally {
        setButtonLoading(analyzeBtn, false, "Analyzing...", "Analyze Customization");
        loadingCard.hidden = true;
      }
    }

    async function handleSave() {
      clearAlerts();
      const payload = getPayload();
      if (!hasAnyField(payload)) {
        showError("Please fill in at least one customization detail before saving.");
        return;
      }
      payload.structured_brief = editableBrief.value.trim();

      setButtonLoading(saveBtn, true, "Saving...", "Save Request");
      try {
        const res = await fetch(saveUrl, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
            "X-CSRF-Token": getCsrfToken(),
          },
          body: JSON.stringify(payload),
        });
        let data = null;
        try {
          data = await res.json();
        } catch (_err) {
          data = null;
        }
        if (!res.ok) {
          showError((data && data.message) || "Unable to save request (HTTP " + res.status + ").");
          return;
        }
        successTitle.textContent = "Saved as Request #" + data.id + ". ";
        successText.textContent =
          "Base price snapshot locked at " +
          data.currency +
          " " +
          Number(data.design_base_price_snapshot).toFixed(2) +
          ".";
        successLink.href = data.view_url;
        successBox.hidden = false;
        copyStatus.textContent = "Saved to SQLite as Request #" + data.id + ".";
        successBox.scrollIntoView({ behavior: "smooth", block: "center" });
      } catch (_err) {
        showError("Network error while saving your customization request.");
      } finally {
        setButtonLoading(saveBtn, false, "Saving...", "Save Request");
      }
    }

    async function handleCopy() {
      const content = editableBrief.value;
      if (!content.trim()) {
        copyStatus.textContent = "Nothing to copy yet.";
        return;
      }
      const copied = await copyText(content);
      if (copied) {
        copyStatus.textContent = "Customization brief copied to clipboard.";
        const prev = copyBtn.textContent;
        copyBtn.textContent = "Copied!";
        if (copyTimer) window.clearTimeout(copyTimer);
        copyTimer = window.setTimeout(function () {
          copyBtn.textContent = prev;
        }, 1800);
      } else {
        copyStatus.textContent = "Select the brief text and press Ctrl+C to copy.";
      }
    }

    function handleReset() {
      form.reset();
      clearAlerts();
      loadingCard.hidden = true;
      resultsWrap.hidden = true;
      editableBrief.value = "";
      generatedBriefSnapshot = "";
      editedPill.hidden = true;
      restoreBtn.hidden = true;
      copyStatus.textContent = "";
      document.getElementById("color_changes").focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    form.addEventListener("submit", handleAnalyze);
    saveBtn.addEventListener("click", handleSave);
    copyBtn.addEventListener("click", handleCopy);
    resetBtn.addEventListener("click", handleReset);

    loadExampleBtn.addEventListener("click", function () {
      fieldNames.forEach(function (name) {
        const input = document.getElementById(name);
        if (input && SAMPLE_CUSTOMIZATION[name] !== undefined) {
          input.value = SAMPLE_CUSTOMIZATION[name];
        }
      });
      clearAlerts();
    });

    editableBrief.addEventListener("input", function () {
      const isEdited = editableBrief.value !== generatedBriefSnapshot;
      editedPill.hidden = !isEdited;
      restoreBtn.hidden = !isEdited;
    });

    restoreBtn.addEventListener("click", function () {
      editableBrief.value = generatedBriefSnapshot;
      editedPill.hidden = true;
      restoreBtn.hidden = true;
      copyStatus.textContent = "Restored the generated brief.";
    });
  });
})();
