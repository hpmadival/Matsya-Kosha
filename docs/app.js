(() => {
  const STORAGE_KEY = "ck_seafood_community_drafts_v1";
  const TIER_ORDER = {
    hyper_local_niche: 0,
    regional_staple: 1,
    widely_known_icon: 2,
  };
  const TIER_LABELS = {
    hyper_local_niche: "Hyper-Local Niche",
    regional_staple: "Regional Staple",
    widely_known_icon: "Widely Known Icon",
  };
  const CATEGORY_LABELS = {
    finfish: "Finfish",
    prawns: "Prawns",
    crabs: "Crabs",
    clams_mussels: "Clams & Mussels",
    squid_cuttlefish: "Squid & Cuttlefish",
    intertidal_estuarine: "Intertidal & Estuarine",
  };

  const config = window.CK_SITE_CONFIG || {};
  const state = {
    species: [],
    recipes: [],
    drafts: loadDrafts(),
    tier: "all",
    district: "all",
    category: "all",
    status: "all",
    sort: "least_to_most",
    search: "",
    activeSpeciesId: null,
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function loadDrafts() {
    try {
      const raw = localStorage.getItem(STORAGE_KEY);
      return raw ? JSON.parse(raw) : [];
    } catch {
      return [];
    }
  }

  function saveDrafts() {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(state.drafts));
    updateDraftCounter();
  }

  function updateDraftCounter() {
    const el = document.getElementById("draft-count");
    if (el) el.textContent = String(state.drafts.length);
  }

  function buildIssueUrl(title, body, labels) {
    const repo = (config.githubRepo || "").trim();
    if (!repo) return null;
    const params = new URLSearchParams({
      title,
      body,
      labels: labels.join(","),
    });
    return `https://github.com/${repo}/issues/new?${params.toString()}`;
  }

  function addDraft(draft) {
    state.drafts.unshift({
      ...draft,
      id: `draft-${Date.now()}`,
      created_at: new Date().toISOString(),
    });
    saveDrafts();
  }

  function formatLanguageNames(latin, script) {
    const parts = [...(latin || []), ...(script || [])].filter(Boolean);
    return parts.length ? parts.join(" · ") : "";
  }

  function getFilteredSpecies() {
    const q = state.search.trim().toLowerCase();
    const filtered = state.species.filter((item) => {
      if (state.tier !== "all" && item.familiarity_tier !== state.tier) return false;
      if (state.category !== "all" && item.category !== state.category) return false;
      if (state.district !== "all" && !(item.districts || []).includes(state.district)) return false;
      if (state.status === "verified" && !item.is_verified) return false;
      if (state.status === "needs_review" && item.is_verified) return false;

      if (!q) return true;
      const haystack = [
        item.english_name,
        item.scientific_name,
        ...(item.kannada_name_latin || []),
        ...(item.kannada_name_script || []),
        ...(item.konkani_name_latin || []),
        ...(item.konkani_name_script || []),
        ...(item.tulu_name_latin || []),
        ...(item.tulu_name_script || []),
        item.dialect_notes,
        ...(item.culinary_uses || []),
      ]
        .join(" ")
        .toLowerCase();
      return haystack.includes(q);
    });

    filtered.sort((a, b) => {
      if (state.sort === "least_to_most") {
        return (TIER_ORDER[a.familiarity_tier] ?? 9) - (TIER_ORDER[b.familiarity_tier] ?? 9);
      }
      if (state.sort === "most_to_least") {
        return (TIER_ORDER[b.familiarity_tier] ?? 9) - (TIER_ORDER[a.familiarity_tier] ?? 9);
      }
      if (state.sort === "needs_help") {
        return (b.review_flags || []).length - (a.review_flags || []).length;
      }
      return a.english_name.localeCompare(b.english_name);
    });
    return filtered;
  }

  function recipesForSpecies(canonicalId) {
    const published = state.recipes.filter((r) => r.canonical_id === canonicalId);
    const localRecipes = state.drafts
      .filter((d) => d.kind === "recipe" && d.canonical_id === canonicalId)
      .map((d) => ({ ...d.payload, is_local_draft: true }));
    return [...localRecipes, ...published];
  }

  function editsForSpecies(canonicalId) {
    return state.drafts.filter((d) => d.kind === "edit" && d.canonical_id === canonicalId);
  }

  function renderStats() {
    const verifiedCount = state.species.filter((s) => s.is_verified).length;
    const reviewCount = state.species.length - verifiedCount;
    const localRecipeDrafts = state.drafts.filter((d) => d.kind === "recipe").length;

    document.getElementById("stat-total").textContent = String(state.species.length);
    document.getElementById("stat-verified").textContent = String(verifiedCount);
    document.getElementById("stat-review").textContent = String(reviewCount);
    document.getElementById("stat-recipes").textContent = String(state.recipes.length + localRecipeDrafts);
  }

  function renderGrid() {
    const grid = document.getElementById("species-grid");
    const items = getFilteredSpecies();
    document.getElementById("results-count").textContent = `Showing ${items.length} of ${state.species.length} species`;

    if (!items.length) {
      grid.innerHTML = `<div class="wiki-section">No species match your current search/filters. Try clearing a filter or propose a missing species!</div>`;
      return;
    }

    grid.innerHTML = items
      .map((item) => {
        const tierBadgeClass =
          item.familiarity_tier === "hyper_local_niche"
            ? "badge-niche"
            : item.familiarity_tier === "regional_staple"
            ? "badge-staple"
            : "badge-icon";
        const kn = formatLanguageNames(item.kannada_name_latin, item.kannada_name_script);
        const kok = formatLanguageNames(item.konkani_name_latin, item.konkani_name_script);
        const tul = formatLanguageNames(item.tulu_name_latin, item.tulu_name_script);
        const localEditCount = editsForSpecies(item.canonical_id).length;
        const recipeCount = recipesForSpecies(item.canonical_id).length;

        const mediaSrc = item.image_path ? item.image_path : "";
        const mediaHtml = mediaSrc
          ? `<img src="${escapeHtml(mediaSrc)}" alt="${escapeHtml(item.english_name)}" loading="lazy" />`
          : `<div class="media-placeholder"><strong>${escapeHtml(
              CATEGORY_LABELS[item.category] || item.category
            )}</strong>Field / market photo needed — contribute via Edit</div>`;

        return `
          <article class="card">
            <div class="card-media">${mediaHtml}</div>
            <div class="card-body">
              <div class="badge-row">
                <span class="badge ${tierBadgeClass}">${escapeHtml(TIER_LABELS[item.familiarity_tier] || item.familiarity_tier)}</span>
                <span class="badge ${item.is_verified ? "badge-verified" : "badge-review"}">
                  ${item.is_verified ? "Verified" : "Needs Speaker Review"}
                </span>
                ${localEditCount ? `<span class="badge badge-draft">${localEditCount} Local Edit</span>` : ""}
              </div>
              <h3>${escapeHtml(item.english_name)}</h3>
              <div class="scientific">${escapeHtml(item.scientific_name)}</div>
              <div class="lang-box">
                <div class="lang-row"><span class="lang-tag">Kannada</span><span>${
                  kn ? escapeHtml(kn) : '<span class="lang-missing">Missing — add name</span>'
                }</span></div>
                <div class="lang-row"><span class="lang-tag">Konkani</span><span>${
                  kok ? escapeHtml(kok) : '<span class="lang-missing">Missing — add name</span>'
                }</span></div>
                <div class="lang-row"><span class="lang-tag">Tulu</span><span>${
                  tul ? escapeHtml(tul) : '<span class="lang-missing">Missing — add name</span>'
                }</span></div>
              </div>
              <div class="card-meta">
                Districts: <strong>${escapeHtml((item.districts || []).join(", ") || "—")}</strong> ·
                Forms: ${escapeHtml((item.processing_forms || []).join(", "))} ·
                Recipes: ${recipeCount}
              </div>
              <div class="card-footer">
                <button class="btn btn-primary open-wiki-btn" data-id="${escapeHtml(item.canonical_id)}" type="button">
                  Open Wiki &amp; Recipes
                </button>
              </div>
            </div>
          </article>
        `;
      })
      .join("");

    grid.querySelectorAll(".open-wiki-btn").forEach((btn) => {
      btn.addEventListener("click", () => openSpeciesModal(btn.dataset.id, "overview"));
    });
  }

  function openSpeciesModal(canonicalId, initialTab = "overview") {
    const item = state.species.find((s) => s.canonical_id === canonicalId);
    if (!item) return;
    state.activeSpeciesId = canonicalId;

    document.getElementById("modal-title").textContent = item.english_name;
    document.getElementById("modal-scientific").textContent = `${item.scientific_name} · ${
      CATEGORY_LABELS[item.category] || item.category
    }`;
    document.getElementById("modal-badges").innerHTML = `
      <span class="badge ${item.is_verified ? "badge-verified" : "badge-review"}">${
      item.is_verified ? "Verified Study Record" : "AI Draft — Pending Speaker Review"
    }</span>
      <span class="badge badge-staple">${escapeHtml(TIER_LABELS[item.familiarity_tier] || item.familiarity_tier)}</span>
      <span class="badge badge-niche">Confidence: ${Number(item.confidence_score || 0).toFixed(2)}</span>
    `;

    const kn = formatLanguageNames(item.kannada_name_latin, item.kannada_name_script) || "Missing — help contribute";
    const kok = formatLanguageNames(item.konkani_name_latin, item.konkani_name_script) || "Missing — help contribute";
    const tul = formatLanguageNames(item.tulu_name_latin, item.tulu_name_script) || "Missing — help contribute";
    const flagsHtml = (item.review_flags || []).length
      ? `<div class="flag-list">${item.review_flags
          .map((f) => `<span class="flag-chip">${escapeHtml(f)}</span>`)
          .join("")}</div>`
      : "<span>No open review flags.</span>";

    const recipes = recipesForSpecies(canonicalId);
    const localEdits = editsForSpecies(canonicalId);
    const recipesHtml = recipes.length
      ? recipes
          .map(
            (r) => `
          <div class="recipe-card">
            <div class="badge-row">
              <span class="badge badge-staple">${escapeHtml(r.language_region || "Coastal Karnataka")}</span>
              <span class="badge badge-niche">${escapeHtml(r.processing_form || "fresh")}</span>
              ${r.is_local_draft ? '<span class="badge badge-draft">Your Local Draft</span>' : ""}
            </div>
            <h4 style="margin-top:0.4rem;">${escapeHtml(r.title)}</h4>
            <p class="card-meta">By ${escapeHtml(r.contributor_name || "Community")} ${
              r.district ? `(${escapeHtml(r.district)})` : ""
            }</p>
            <strong>Ingredients</strong>
            <ul>${(r.ingredients || []).map((ing) => `<li>${escapeHtml(ing)}</li>`).join("")}</ul>
            <strong>Steps</strong>
            <ol>${(r.steps || []).map((st) => `<li>${escapeHtml(st)}</li>`).join("")}</ol>
          </div>`
          )
          .join("")
      : `<p class="card-meta">No full community recipes yet. Switch to the <strong>Write a Recipe</strong> tab to add the first one!</p>`;

    const editsHtml = localEdits.length
      ? `<div class="wiki-section"><h4>Your Pending Local Edits</h4>${localEdits
          .map(
            (e) => `<div class="recipe-card">
              <p><strong>Kannada:</strong> ${escapeHtml(e.payload.kannada || "—")} |
              <strong>Konkani:</strong> ${escapeHtml(e.payload.konkani || "—")} |
              <strong>Tulu:</strong> ${escapeHtml(e.payload.tulu || "—")}</p>
              <p>${escapeHtml(e.payload.facts || "")}</p>
            </div>`
          )
          .join("")}</div>`
      : "";

    const sourcesHtml = (item.source_urls || []).length
      ? `<ul>${item.source_urls
          .map(
            (u) =>
              `<li><a href="${escapeHtml(u)}" target="_blank" rel="noopener noreferrer">${escapeHtml(u)}</a></li>`
          )
          .join("")}</ul>`
      : "<p>No reference URLs attached yet.</p>";

    document.getElementById("tab-overview").innerHTML = `
      ${editsHtml}
      <div class="wiki-section">
        <h4>Trilingual Names &amp; Dialects (DK · Udupi · UK)</h4>
        <p><strong>Kannada:</strong> ${escapeHtml(kn)}</p>
        <p><strong>Konkani:</strong> ${escapeHtml(kok)}</p>
        <p><strong>Tulu:</strong> ${escapeHtml(tul)}</p>
        <p><strong>Dialect Notes:</strong> ${escapeHtml(item.dialect_notes || "None recorded yet.")}</p>
      </div>
      <div class="wiki-section">
        <h4>Habitat, Seasonality &amp; Taxonomy</h4>
        <p><strong>Habitat:</strong> ${escapeHtml(item.habitat_type)} | <strong>Processing:</strong> ${escapeHtml(
      (item.processing_forms || []).join(", ")
    )}</p>
        <p><strong>Seasonality:</strong> ${escapeHtml(item.seasonality || "Not recorded")}</p>
        <p><strong>Taxonomy Notes:</strong> ${escapeHtml(item.taxonomy_notes || "None")}</p>
      </div>
      <div class="wiki-section">
        <h4>Known Coastal Dishes &amp; Community Recipes</h4>
        <p><strong>Traditional Uses:</strong> ${escapeHtml((item.culinary_uses || []).join(" · ") || "None listed")}</p>
        ${recipesHtml}
      </div>
      <div class="wiki-section">
        <h4>Review Flags &amp; Media Rights</h4>
        <p><strong>Media Status:</strong> ${escapeHtml(item.license_status)} ${
      item.attribution ? `(${escapeHtml(item.attribution)})` : ""
    }</p>
        ${flagsHtml}
        <h4 style="margin-top:0.85rem;">Reference Sources</h4>
        ${sourcesHtml}
      </div>
    `;

    // Pre-fill edit fields with current values
    document.getElementById("edit-kannada").value = formatLanguageNames(
      item.kannada_name_latin,
      item.kannada_name_script
    );
    document.getElementById("edit-konkani").value = formatLanguageNames(
      item.konkani_name_latin,
      item.konkani_name_script
    );
    document.getElementById("edit-tulu").value = formatLanguageNames(
      item.tulu_name_latin,
      item.tulu_name_script
    );
    document.getElementById("edit-facts").value = "";
    document.getElementById("edit-photo-note").value = "";

    switchModalTab(initialTab);
    document.getElementById("species-modal").showModal();
  }

  function switchModalTab(tabName) {
    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.tab === tabName);
    });
    document.querySelectorAll(".tab-panel").forEach((panel) => {
      panel.classList.toggle("active", panel.id === `tab-${tabName}`);
    });
  }

  function openDraftsModal(highlightMessage = "") {
    const body = document.getElementById("drafts-body");
    const intro = highlightMessage
      ? `<div class="wiki-section"><strong>${escapeHtml(highlightMessage)}</strong></div>`
      : "";

    if (!state.drafts.length) {
      body.innerHTML =
        intro +
        `<p>You have no local edits or recipes yet. Open any species card to suggest a correction or write a recipe.</p>`;
      document.getElementById("drafts-modal").showModal();
      return;
    }

    const cards = state.drafts
      .map((draft, idx) => {
        const jsonPayload = JSON.stringify(draft, null, 2);
        const issueTitle =
          draft.kind === "recipe"
            ? `[Recipe] ${draft.payload.title} (${draft.canonical_id})`
            : draft.kind === "new_species"
            ? `[New Species] ${draft.payload.local_name}`
            : `[Species Edit] ${draft.canonical_id}`;
        const issueBody = `### Community Contribution (${draft.kind})\n\n\`\`\`json\n${jsonPayload}\n\`\`\``;
        const ghUrl = buildIssueUrl(issueTitle, issueBody, ["community-contribution", draft.kind]);

        return `
          <div class="draft-item">
            <div class="badge-row">
              <span class="badge badge-draft">${escapeHtml(draft.kind)}</span>
              ${draft.canonical_id ? `<span class="badge badge-staple">${escapeHtml(draft.canonical_id)}</span>` : ""}
            </div>
            <pre style="white-space:pre-wrap;font-size:0.78rem;margin:0.5rem 0 0;">${escapeHtml(jsonPayload)}</pre>
            <div class="draft-actions">
              ${
                ghUrl
                  ? `<a class="btn btn-primary" href="${escapeHtml(ghUrl)}" target="_blank" rel="noopener noreferrer">Submit via GitHub Issue</a>`
                  : `<span class="card-meta">Set <code>githubRepo</code> in <code>docs/site-config.js</code> to enable 1-click GitHub Issue submission.</span>`
              }
              <button class="btn btn-outline copy-draft-btn" data-idx="${idx}" type="button">Copy JSON</button>
              <button class="btn btn-outline dl-draft-btn" data-idx="${idx}" type="button">Download .json</button>
              <button class="btn btn-outline del-draft-btn" data-idx="${idx}" type="button">Remove</button>
            </div>
          </div>
        `;
      })
      .join("");

    body.innerHTML = intro + cards;
    body.querySelectorAll(".copy-draft-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const draft = state.drafts[Number(btn.dataset.idx)];
        await navigator.clipboard.writeText(JSON.stringify(draft, null, 2));
        btn.textContent = "Copied!";
      });
    });
    body.querySelectorAll(".dl-draft-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const draft = state.drafts[Number(btn.dataset.idx)];
        const blob = new Blob([JSON.stringify(draft, null, 2)], { type: "application/json" });
        const a = document.createElement("a");
        a.href = URL.createObjectURL(blob);
        a.download = `${draft.kind}-${draft.canonical_id || "proposal"}.json`;
        a.click();
      });
    });
    body.querySelectorAll(".del-draft-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.drafts.splice(Number(btn.dataset.idx), 1);
        saveDrafts();
        renderStats();
        renderGrid();
        openDraftsModal();
      });
    });

    document.getElementById("drafts-modal").showModal();
  }

  function wireEvents() {
    document.getElementById("search-input").addEventListener("input", (e) => {
      state.search = e.target.value;
      renderGrid();
    });
    document.getElementById("category-filter").addEventListener("change", (e) => {
      state.category = e.target.value;
      renderGrid();
    });
    document.getElementById("status-filter").addEventListener("change", (e) => {
      state.status = e.target.value;
      renderGrid();
    });
    document.getElementById("sort-select").addEventListener("change", (e) => {
      state.sort = e.target.value;
      renderGrid();
    });

    document.querySelectorAll("[data-tier]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-tier]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.tier = btn.dataset.tier;
        renderGrid();
      });
    });

    document.querySelectorAll("[data-district]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-district]").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.district = btn.dataset.district;
        renderGrid();
      });
    });

    document.querySelectorAll(".tab-btn").forEach((btn) => {
      btn.addEventListener("click", () => switchModalTab(btn.dataset.tab));
    });

    document.getElementById("modal-close").addEventListener("click", () => {
      document.getElementById("species-modal").close();
    });
    document.getElementById("new-species-close").addEventListener("click", () => {
      document.getElementById("new-species-modal").close();
    });
    document.getElementById("drafts-close").addEventListener("click", () => {
      document.getElementById("drafts-modal").close();
    });

    document.getElementById("btn-propose-species").addEventListener("click", () => {
      document.getElementById("new-species-modal").showModal();
    });
    document.getElementById("btn-view-drafts").addEventListener("click", () => openDraftsModal());

    document.getElementById("tab-edit").addEventListener("submit", (e) => {
      e.preventDefault();
      addDraft({
        kind: "edit",
        canonical_id: state.activeSpeciesId,
        payload: {
          kannada: document.getElementById("edit-kannada").value.trim(),
          konkani: document.getElementById("edit-konkani").value.trim(),
          tulu: document.getElementById("edit-tulu").value.trim(),
          district: document.getElementById("edit-district").value,
          facts: document.getElementById("edit-facts").value.trim(),
          photo_note: document.getElementById("edit-photo-note").value.trim(),
          contributor: document.getElementById("edit-contributor").value.trim() || "Anonymous",
        },
      });
      renderStats();
      renderGrid();
      document.getElementById("species-modal").close();
      openDraftsModal("Saved edit draft locally! Submit it via GitHub Issue or copy/download the JSON below.");
    });

    document.getElementById("tab-recipe").addEventListener("submit", (e) => {
      e.preventDefault();
      const splitLines = (txt) =>
        txt
          .split(/\r?\n/)
          .map((s) => s.trim())
          .filter(Boolean);
      addDraft({
        kind: "recipe",
        canonical_id: state.activeSpeciesId,
        payload: {
          canonical_id: state.activeSpeciesId,
          title: document.getElementById("recipe-title").value.trim(),
          language_region: document.getElementById("recipe-tradition").value.trim() || "Coastal Karnataka",
          processing_form: document.getElementById("recipe-form").value,
          prep_time_minutes: Number(document.getElementById("recipe-time").value) || null,
          ingredients: splitLines(document.getElementById("recipe-ingredients").value),
          steps: splitLines(document.getElementById("recipe-steps").value),
          contributor_name: document.getElementById("recipe-contributor").value.trim(),
          district: document.getElementById("recipe-district").value.trim(),
        },
      });
      e.target.reset();
      renderStats();
      renderGrid();
      document.getElementById("species-modal").close();
      openDraftsModal("Recipe saved locally and previewed on the species card! Submit it below for publishing.");
    });

    document.getElementById("new-species-form").addEventListener("submit", (e) => {
      e.preventDefault();
      addDraft({
        kind: "new_species",
        canonical_id: "",
        payload: {
          local_name: document.getElementById("new-local-name").value.trim(),
          languages: document.getElementById("new-languages").value.trim(),
          scientific_or_english: document.getElementById("new-sci-name").value.trim(),
          category: document.getElementById("new-category").value,
          notes: document.getElementById("new-notes").value.trim(),
          contributor: document.getElementById("new-contributor").value.trim() || "Anonymous",
        },
      });
      e.target.reset();
      document.getElementById("new-species-modal").close();
      renderStats();
      openDraftsModal("New species proposal prepared! Submit it via GitHub Issue or download the JSON.");
    });
  }

  async function init() {
    if (config.siteTitle) document.getElementById("site-title").textContent = config.siteTitle;
    if (config.siteSubtitle) document.getElementById("site-subtitle").textContent = config.siteSubtitle;
    if (!config.githubRepo) {
      document.getElementById("config-banner").textContent =
        "Repo slug not set yet in docs/site-config.js (local drafts & JSON export active).";
    }
    updateDraftCounter();
    wireEvents();

    try {
      const resp = await fetch("data/seafood.json");
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      const data = await resp.json();
      state.species = data.species || [];
      state.recipes = data.recipes || [];
      renderStats();
      renderGrid();
    } catch (err) {
      document.getElementById("species-grid").innerHTML = `<div class="wiki-section">
        Could not load <code>docs/data/seafood.json</code> (${escapeHtml(err.message)}).
        If opening locally via <code>file://</code>, serve <code>docs/</code> with a local web server
        (e.g. <code>python -m http.server -d docs 8000</code>) or publish on GitHub Pages.
      </div>`;
    }
  }

  init();
})();
