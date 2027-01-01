(function () {
  "use strict";

  const { el, clearNode, copyText } = window.BriefReadyUI;
  const API_URL = "/api/ai/clarify";
  const SAMPLE_REQUEST =
    "I need a modern website for my clothing business. Customers should browse products and contact me. I haven't decided my budget or how many pages I need.";

  document.addEventListener("DOMContentLoaded", function () {
    const form = document.getElementById("clarify-form");
    if (!form) return;

    const ideaInput = document.getElementById("idea-input");
    const charCount = document.getElementById("idea-char-count");
    const loadExampleBtn = document.getElementById("load-example-btn");
    const analyzeBtn = document.getElementById("analyze-btn");
    const resetBtn = document.getElementById("reset-btn");
    const resetBottomBtn = document.getElementById("reset-bottom-btn");

    const errorBox = document.getElementById("clarify-error");
    const errorText = document.getElementById("clarify-error-text");
    const loadingCard = document.getElementById("clarify-loading");
    const resultsWrap = document.getElementById("clarify-results");

    const briefWarningBanner = document.getElementById("brief-warning-banner");
    const briefWarningText = document.getElementById("brief-warning-text");
    const briefGuidanceList = document.getElementById("brief-guidance-list");

    const resultEngineBadge = document.getElementById("result-engine-badge");
    const resultAnalysisNote = document.getElementById("result-analysis-note");
    const snapshotGrid = document.getElementById("result-snapshot");

    const sectionOriginal = document.getElementById("section-original");
    const sectionConfirmed = document.getElementById("section-confirmed");
    const sectionUnclear = document.getElementById("section-unclear");
    const sectionMissing = document.getElementById("section-missing");
    const sectionDeliverables = document.getElementById("section-deliverables");
    const sectionQuestions = document.getElementById("section-questions");

    const countConfirmed = document.getElementById("count-confirmed");
    const countUnclear = document.getElementById("count-unclear");
    const countMissing = document.getElementById("count-missing");
    const countDeliverables = document.getElementById("count-deliverables");
    const countQuestions = document.getElementById("count-questions");

    const editableBrief = document.getElementById("editable-brief");
    const briefEditedPill = document.getElementById("brief-edited-pill");
    const restoreBriefBtn = document.getElementById("restore-brief-btn");
    const copyBriefBtn = document.getElementById("copy-brief-btn");
    const copyBriefTopBtn = document.getElementById("copy-brief-top-btn");
    const copyStatus = document.getElementById("copy-status");

    let generatedBriefSnapshot = "";
    let copyTimer = null;

    function updateCharCount() {
      charCount.textContent = String(ideaInput.value.length);
    }

    function showError(message) {
      errorText.textContent = message;
      errorBox.hidden = false;
    }

    function clearError() {
      errorBox.hidden = true;
      errorText.textContent = "";
    }

    function setLoading(isLoading) {
      analyzeBtn.disabled = isLoading;
      analyzeBtn.classList.toggle("is-loading", isLoading);
      analyzeBtn.setAttribute("aria-busy", String(isLoading));
      const label = analyzeBtn.querySelector(".btn-label");
      if (label) {
        label.textContent = isLoading ? "Analyzing..." : "Analyze Requirements";
      }
      loadingCard.hidden = !isLoading;
      if (isLoading) {
        resultsWrap.hidden = true;
      }
    }

    function renderSnapshot(ctx) {
      clearNode(snapshotGrid);
      const items = [
        { label: "Business Type", value: ctx.business_type },
        { label: "Design Style", value: ctx.design_style },
        { label: "Pages / Sitemap", value: ctx.pages_summary },
        { label: "Budget", value: ctx.budget },
        { label: "Timeline", value: ctx.timeline },
        { label: "Integrations", value: ctx.integrations_summary },
      ];
      items.forEach(function (item) {
        const card = el("div", "snapshot-item");
        const isTbc = String(item.value).toLowerCase().includes("to be confirmed");
        card.appendChild(el("div", "snapshot-label", item.label));
        const val = el(
          "div",
          isTbc ? "snapshot-value is-tbc" : "snapshot-value",
          item.value
        );
        card.appendChild(val);
        snapshotGrid.appendChild(card);
      });
    }

    function renderEmptyItem(listNode, message) {
      const li = el("li", "clarify-item clarify-item-empty", message);
      listNode.appendChild(li);
    }

    function renderResults(data) {
      const sections = data.sections || {};
      const quality = data.input_quality || {};
      const ctx = data.detected_context || {};

      resultEngineBadge.textContent = data.llm_connected
        ? "Live LLM Connected"
        : "Local Rule-Based Analysis";
      resultAnalysisNote.textContent = data.analysis_note || "";

      // Brief / short input guidance banner
      if (quality.status === "too_brief") {
        briefWarningText.textContent =
          " (" +
          quality.word_count +
          " words). Please add a few more details so freelancers can estimate accurately:";
        clearNode(briefGuidanceList);
        (quality.guidance || []).forEach(function (tip) {
          briefGuidanceList.appendChild(el("li", "", tip));
        });
        briefWarningBanner.hidden = false;
      } else {
        briefWarningBanner.hidden = true;
        clearNode(briefGuidanceList);
      }

      renderSnapshot(ctx);

      // A. Original Request (verbatim)
      sectionOriginal.textContent = sections.original_request || "";

      // B. Confirmed Requirements
      clearNode(sectionConfirmed);
      const confirmed = sections.confirmed_requirements || [];
      countConfirmed.textContent = String(confirmed.length);
      if (!confirmed.length) {
        renderEmptyItem(
          sectionConfirmed,
          "No explicit requirements could be confirmed yet. Add details about your business, pages, or features."
        );
      } else {
        confirmed.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("span", "pill pill-success", item.category));
          top.appendChild(el("strong", "", item.detail));
          li.appendChild(top);
          li.appendChild(
            el("div", "clarify-item-meta", 'Stated in request: "' + item.source_phrase + '"')
          );
          sectionConfirmed.appendChild(li);
        });
      }

      // C. Unclear Requirements
      clearNode(sectionUnclear);
      const unclear = sections.unclear_requirements || [];
      countUnclear.textContent = String(unclear.length);
      if (!unclear.length) {
        renderEmptyItem(
          sectionUnclear,
          "No ambiguous phrases flagged in the provided wording, pending full scope review."
        );
      } else {
        unclear.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.topic));
          top.appendChild(el("span", "pill pill-warning", item.current_status));
          li.appendChild(top);
          li.appendChild(el("p", "clarify-item-desc", item.issue));
          sectionUnclear.appendChild(li);
        });
      }

      // D. Missing Decisions
      clearNode(sectionMissing);
      const missing = sections.missing_decisions || [];
      countMissing.textContent = String(missing.length);
      if (!missing.length) {
        renderEmptyItem(sectionMissing, "No missing decisions detected.");
      } else {
        missing.forEach(function (item) {
          const li = el("li", "clarify-item");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.item));
          top.appendChild(el("span", "pill pill-purple", item.status));
          li.appendChild(top);
          li.appendChild(el("p", "clarify-item-desc", item.reason));
          sectionMissing.appendChild(li);
        });
      }

      // E. Deliverables Checklist
      clearNode(sectionDeliverables);
      const deliverables = sections.deliverables_checklist || [];
      countDeliverables.textContent = String(deliverables.length);
      if (!deliverables.length) {
        renderEmptyItem(sectionDeliverables, "Deliverables will appear after requirements are analyzed.");
      } else {
        deliverables.forEach(function (item) {
          const li = el("li", "clarify-item clarify-check-item");
          const isTbc = String(item.status).toLowerCase().includes("to be confirmed");
          const marker = el("span", isTbc ? "check-marker is-tbc" : "check-marker", isTbc ? "?" : "✓");
          marker.setAttribute("aria-hidden", "true");
          const body = el("div", "clarify-check-body");
          const top = el("div", "clarify-item-top");
          top.appendChild(el("strong", "", item.item));
          top.appendChild(
            el("span", isTbc ? "pill pill-neutral" : "pill pill-blue", item.status)
          );
          body.appendChild(top);
          body.appendChild(el("div", "clarify-item-meta", item.basis));
          li.appendChild(marker);
          li.appendChild(body);
          sectionDeliverables.appendChild(li);
        });
      }

      // F. Questions to Ask the Client
      clearNode(sectionQuestions);
      const questions = sections.questions_to_ask_client || [];
      countQuestions.textContent = String(questions.length);
      if (!questions.length) {
        const li = el("li", "clarify-question-item", "No additional clarification questions generated.");
        sectionQuestions.appendChild(li);
      } else {
        questions.forEach(function (q, index) {
          const li = el("li", "clarify-question-item");
          const num = el("span", "question-num", String(index + 1));
          const body = el("div", "question-body");
          const head = el("div", "question-head");
          head.appendChild(el("span", "pill pill-blue", q.category));
          if (q.priority) {
            const pCls = q.priority === "High" ? "pill-warning" : (q.priority === "Low" ? "pill-neutral" : "pill-purple");
            head.appendChild(el("span", "pill " + pCls, q.priority + " priority"));
          }
          body.appendChild(head);
          body.appendChild(el("strong", "question-text", q.question));
          body.appendChild(el("p", "clarify-item-meta", "Why it matters: " + q.why_it_matters));
          li.appendChild(num);
          li.appendChild(body);
          sectionQuestions.appendChild(li);
        });
      }

      // Readiness Indicator (7 transparent criteria)
      const readinessCard = document.getElementById("readiness-card");
      const readiness = data.readiness_indicator;
      if (readinessCard && readiness && Array.isArray(readiness.criteria)) {
        readinessCard.hidden = false;
        const scorePill = document.getElementById("readiness-score-pill");
        const fill = document.getElementById("readiness-progress-fill");
        const formula = document.getElementById("readiness-formula");
        const disclaimer = document.getElementById("readiness-disclaimer");
        const grid = document.getElementById("readiness-criteria-grid");
        if (scorePill) scorePill.textContent = readiness.score + "% · " + readiness.overall_status;
        if (fill) fill.style.width = Math.max(0, Math.min(100, Number(readiness.score || 0))) + "%";
        if (formula) formula.textContent = readiness.formula || "";
        if (disclaimer) disclaimer.textContent = readiness.disclaimer || "";
        if (grid) {
          clearNode(grid);
          readiness.criteria.forEach(function (c) {
            const box = el("div", "readiness-item");
            const head = el("div", "readiness-item-head");
            head.appendChild(el("strong", "", c.label));
            const sCls = c.status === "Confirmed" ? "pill-success" : (c.status === "Partially Confirmed" ? "pill-blue" : (c.status === "To Be Discussed" ? "pill-purple" : "pill-warning"));
            head.appendChild(el("span", "pill " + sCls, c.status));
            box.appendChild(head);
            box.appendChild(el("p", "clarify-item-meta", c.evidence || ""));
            grid.appendChild(box);
          });
        }
      }

      // Assumptions Requiring Confirmation (never auto-confirmed)
      const assumptionsCard = document.getElementById("assumptions-card");
      const assumptionsList = document.getElementById("section-assumptions");
      const assumptionsCount = document.getElementById("count-assumptions");
      const assumptions = data.assumptions_requiring_confirmation || [];
      if (assumptionsCard && assumptionsList) {
        if (assumptions.length) {
          assumptionsCard.hidden = false;
          if (assumptionsCount) assumptionsCount.textContent = String(assumptions.length);
          clearNode(assumptionsList);
          assumptions.forEach(function (a) {
            const li = el("li", "clarify-item");
            const top = el("div", "clarify-item-top");
            top.appendChild(el("strong", "", a.topic));
            top.appendChild(el("span", "pill pill-warning", a.status || "Requires confirmation"));
            li.appendChild(top);
            li.appendChild(el("p", "clarify-item-desc", a.assumption || ""));
            if (a.confirmation_question) {
              li.appendChild(el("div", "clarify-item-meta", "Confirm: " + a.confirmation_question));
            }
            assumptionsList.appendChild(li);
          });
        } else {
          assumptionsCard.hidden = true;
        }
      }

      // G. Editable Structured Project Brief
      generatedBriefSnapshot = sections.structured_project_brief || "";
      editableBrief.value = generatedBriefSnapshot;
      briefEditedPill.hidden = true;
      restoreBriefBtn.hidden = true;
      copyStatus.textContent = "";

      resultsWrap.hidden = false;
      resultsWrap.scrollIntoView({ behavior: "smooth", block: "start" });
    }

    async function handleAnalyze(event) {
      event.preventDefault();
      clearError();

      const rawText = ideaInput.value;
      if (!rawText.trim()) {
        showError("Please describe your website idea before clicking Analyze Requirements.");
        ideaInput.focus();
        return;
      }

      setLoading(true);
      try {
        const response = await fetch(API_URL, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            Accept: "application/json",
          },
          body: JSON.stringify({ request: rawText }),
        });

        let payload = null;
        try {
          payload = await response.json();
        } catch (_parseErr) {
          payload = null;
        }

        if (!response.ok) {
          const message =
            (payload && payload.message) ||
            "Could not analyze your request (HTTP " + response.status + ").";
          showError(message);
          return;
        }

        renderResults(payload);
      } catch (_networkErr) {
        showError("Network error while contacting the BriefReady server. Please confirm Flask is running.");
      } finally {
        setLoading(false);
      }
    }

    async function handleCopyBrief(triggerBtn) {
      const content = editableBrief.value;
      if (!content.trim()) {
        copyStatus.textContent = "Nothing to copy yet.";
        return;
      }

      const copied = await copyText(content);

      if (copied) {
        copyStatus.textContent = "Project brief copied to clipboard.";
        const originalText = triggerBtn.textContent;
        triggerBtn.textContent = "Copied!";
        if (copyTimer) window.clearTimeout(copyTimer);
        copyTimer = window.setTimeout(function () {
          triggerBtn.textContent = originalText;
        }, 1800);
      } else {
        copyStatus.textContent = "Could not copy automatically. Please select the brief text and press Ctrl+C.";
      }
    }

    function handleReset() {
      ideaInput.value = "";
      updateCharCount();
      clearError();
      loadingCard.hidden = true;
      resultsWrap.hidden = true;
      editableBrief.value = "";
      generatedBriefSnapshot = "";
      briefEditedPill.hidden = true;
      restoreBriefBtn.hidden = true;
      copyStatus.textContent = "";
      ideaInput.focus();
      window.scrollTo({ top: 0, behavior: "smooth" });
    }

    ideaInput.addEventListener("input", updateCharCount);

    loadExampleBtn.addEventListener("click", function () {
      ideaInput.value = SAMPLE_REQUEST;
      updateCharCount();
      clearError();
      ideaInput.focus();
    });

    form.addEventListener("submit", handleAnalyze);

    editableBrief.addEventListener("input", function () {
      const isEdited = editableBrief.value !== generatedBriefSnapshot;
      briefEditedPill.hidden = !isEdited;
      restoreBriefBtn.hidden = !isEdited;
    });

    restoreBriefBtn.addEventListener("click", function () {
      editableBrief.value = generatedBriefSnapshot;
      briefEditedPill.hidden = true;
      restoreBriefBtn.hidden = true;
      copyStatus.textContent = "Restored the generated brief.";
    });

    copyBriefBtn.addEventListener("click", function () {
      handleCopyBrief(copyBriefBtn);
    });

    copyBriefTopBtn.addEventListener("click", function () {
      handleCopyBrief(copyBriefTopBtn);
    });

    resetBtn.addEventListener("click", handleReset);
    resetBottomBtn.addEventListener("click", handleReset);

    updateCharCount();
  });
})();
