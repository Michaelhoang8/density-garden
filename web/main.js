import { Scatter, PALETTE, colorScale } from "./plot.js";
const $ = (id) => document.getElementById(id);
const esc = (text) =>
  String(text).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const fmt = (number) => Number(number).toLocaleString("en-CA");
let meta,
  study,
  gene,
  view = "tsne",
  selected = new Set(),
  focused = null,
  epoch = 0,
  geneEpoch = 0,
  busy = false,
  jobId = null,
  polling = null,
  area = false;
const form = $("settings-form");
const scatter = new Scatter(
  $("scatter"),
  (ids, single) => {
    selected = new Set(ids);
    if (single && ids.length) {
      focused = ids[0];
      panel("cell");
    }
    renderPlot();
    renderCell();
    renderCohort();
  },
  (point, pos) => {
    const tip = $("tooltip");
    tip.hidden = !point;
    if (!point) return;
    tip.innerHTML = `${esc(study.barcodes[point.id])}<br>${fmt(study.qc.total_umis[point.id])} UMIs · ${fmt(study.qc.detected_genes[point.id])} genes`;
    tip.style.left = `${Math.max(5, Math.min(pos.x + 14, $("scatter").clientWidth - 245))}px`;
    tip.style.top = `${Math.max(5, pos.y - 66)}px`;
  },
);
async function api(path, options = {}) {
  const response = await fetch(path, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || `HTTP ${response.status}`);
  return data;
}
const post = (path, data) =>
  api(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
function notice(text = "") {
  $("notice").hidden = !text;
  $("notice").textContent = text;
}
function enable() {
  document
    .querySelectorAll(
      "#settings-form input,#settings-form select,#run-analysis,#study-select,#color-by,#gene-query,#gene-form button,#select-area",
    )
    .forEach((x) => (x.disabled = !study || busy));
  $("clear-selection").disabled = !selected.size;
  $("export-cohort").disabled = !selected.size || !gene;
}
function config() {
  return Object.fromEntries(
    [...form.elements]
      .filter((x) => x.name)
      .map((x) => [x.name, Number(x.value)]),
  );
}
function dirty() {
  if (!study) return;
  const changed =
    JSON.stringify(config()) !==
    JSON.stringify(
      Object.fromEntries(
        Object.keys(config()).map((k) => [k, study.settings[k]]),
      ),
    );
  $("draft-state").textContent = changed
    ? "Draft parameters · plot remains the accepted study"
    : "Accepted parameters";
  $("draft-state").classList.toggle("changed", changed);
}
function details(open) {
  $("workspace").classList.toggle("details-closed", !open);
  $("details-toggle").setAttribute("aria-expanded", String(open));
}
$("details-toggle").onclick = () =>
  details($("details-toggle").getAttribute("aria-expanded") !== "true");
function panel(name) {
  details(true);
  document
    .querySelectorAll("[data-panel]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.panel === name)),
    );
  $("analysis-panel").hidden = name !== "analysis";
  $("cell-panel").hidden = name !== "cell";
}
function renderMetadata() {
  const previous = study?.run_id || meta.baseline;
  $("study-select").innerHTML = meta.studies
    .map(
      (x, i) =>
        `<option value="${x.run_id}">${i === 0 ? "Baseline" : "Study " + (i + 1)} · ε ${x.settings.epsilon} · ${fmt(x.accepted)} cells</option>`,
    )
    .join("");
  $("study-select").value = previous;
}
async function loadStudy(id) {
  const ticket = ++epoch;
  geneEpoch++;
  busy = true;
  enable();
  notice();
  try {
    const result = await api(`/api/studies/${id}`);
    if (ticket !== epoch) return;
    study = result;
    gene = null;
    selected.clear();
    focused = null;
    for (const [key, value] of Object.entries(study.settings))
      form.elements[key].value = String(value);
    $("study-select").value = id;
    $("download-study").href = `/api/studies/${id}/download`;
    try {
      localStorage.setItem("density-garden-study", id);
    } catch {}
    renderStudy();
    await chooseGene("MS4A1");
  } catch (error) {
    if (ticket === epoch) notice(error.message);
  } finally {
    if (ticket === epoch) {
      busy = false;
      enable();
    }
  }
}
function renderStudy() {
  const n = study.qc.accepted.length;
  $("population").textContent =
    `${fmt(n)} retained / ${fmt(study.barcodes.length)} source barcodes`;
  $("qc-summary").textContent = `${study.qc.excluded} excluded`;
  $("variance-note").textContent =
    `${(100 * study.pca.explained_variance_ratio.reduce((a, b) => a + b, 0)).toFixed(1)}% of selected-gene variance retained. Unwhitened scores.`;
  $("exclusions").innerHTML = Object.entries(study.qc.exclusion_counts)
    .filter(([, n]) => n)
    .map(
      ([reason, n]) =>
        `<button type="button" data-reason="${reason}">${n} ${reason.replaceAll("_", " ")}</button>`,
    )
    .join("");
  $("exclusions")
    .querySelectorAll("button")
    .forEach(
      (b) =>
        (b.onclick = () => {
          selected = new Set(
            study.qc.exclusion_reasons.flatMap((r, i) =>
              r.includes(b.dataset.reason) ? [i] : [],
            ),
          );
          view = "qc";
          setView();
          renderCohort();
        }),
    );
  $("sensitivity-rows").innerHTML = study.sensitivity
    .map(
      (x) =>
        `<tr><td>${x.epsilon.toFixed(2)}</td><td>${x.clusters}</td><td>${fmt(x.noise)}</td></tr>`,
    )
    .join("");
  renderPlot();
  renderCell();
  renderCohort();
  dirty();
}
function setView() {
  document
    .querySelectorAll("[data-view]")
    .forEach((b) =>
      b.setAttribute("aria-pressed", String(b.dataset.view === view)),
    );
  $("plot-title").textContent =
    view === "qc"
      ? "Count quality"
      : view === "pca"
        ? "Principal components"
        : "Single-cell expression";
  renderPlot();
}
function renderPlot() {
  if (!study) return;
  const color = $("color-by").value;
  const index = new Map(study.qc.accepted.map((id, i) => [id, i]));
  const ids =
    view === "qc" ? study.barcodes.map((_, i) => i) : study.qc.accepted;
  const vals = ids.map((id) =>
    color === "expression"
      ? gene?.log_normalized[id] || 0
      : color === "mito"
        ? study.qc.mitochondrial_percent[id]
        : Math.log1p(study.qc.total_umis[id]),
  );
  const max = Math.max(...vals, 0);
  const points = ids.map((id, k) => {
    const i = index.get(id);
    let xy =
      view === "qc"
        ? [study.qc.detected_genes[id], study.qc.mitochondrial_percent[id]]
        : view === "pca"
          ? study.pca_scores[i].slice(0, 2)
          : study.display.points[i];
    let c =
      color === "cluster"
        ? i === undefined
          ? "#ff8d98"
          : study.clustering.labels[i] < 0
            ? "#71687f"
            : PALETTE[study.clustering.labels[i] % PALETTE.length]
        : colorScale(vals[k], max);
    return { id, x: xy[0], y: xy[1], color: c };
  });
  scatter.set(points, selected);
  $("plot-caption").textContent =
    view === "tsne"
      ? "t-SNE coordinates · display only"
      : view === "pca"
        ? "Unwhitened PCA coordinates"
        : `${study.qc.excluded} exclusions · thresholds use all-gene counts`;
  $("axis-x").textContent =
    view === "tsne"
      ? "t-SNE 1"
      : view === "pca"
        ? `PC1 · ${(study.pca.explained_variance_ratio[0] * 100).toFixed(1)}%`
        : "Detected genes";
  $("axis-y").textContent =
    view === "tsne"
      ? "t-SNE 2"
      : view === "pca"
        ? `PC2 · ${(study.pca.explained_variance_ratio[1] * 100).toFixed(1)}%`
        : "Mitochondrial UMIs (%)";
  if (color === "cluster") {
    $("legend").innerHTML =
      study.clustering.cluster_sizes
        .map(
          (n, i) =>
            `<button data-cluster="${i}"><span class="swatch c${i % PALETTE.length}"></span>Cluster ${i + 1} · ${fmt(n)}</button>`,
        )
        .join("") +
      `<button data-cluster="-1"><span class="swatch noise"></span>Noise · ${fmt(study.clustering.noise)}</button>`;
    $("legend")
      .querySelectorAll("button")
      .forEach(
        (b) =>
          (b.onclick = () => {
            selected = new Set(
              study.qc.accepted.filter(
                (_, i) =>
                  study.clustering.labels[i] === Number(b.dataset.cluster),
              ),
            );
            renderPlot();
            renderCohort();
          }),
      );
  } else {
    $("legend").innerHTML =
      `<div class="scale-legend"><span>0</span><span class="scale-bar"></span><span>${max.toFixed(2)} ${color === "expression" ? "log1p(UMIs per 10,000)" : color === "mito" ? "% mitochondrial UMIs" : "log1p(total UMIs)"}</span></div>`;
  }
  enable();
}
function renderCohort() {
  if (!study) return;
  $("selected-count").textContent = fmt(selected.size);
  const accepted = new Set(study.qc.accepted),
    passed = [...selected].filter((x) => accepted.has(x)).length;
  $("cohort-detail").textContent = selected.size
    ? `${passed} retained, ${selected.size - passed} excluded. CSV contains source rows, QC, PCA-cluster membership and ${gene?.gene.symbol || "selected-gene"} counts.`
    : "Select points, a cluster, or a QC exclusion.";
  enable();
}
function renderCell() {
  if (!study || focused === null) {
    $("cell-detail").innerHTML =
      "<h2>Select a cell</h2><p>Choose a point or enter a source barcode.</p>";
    return;
  }
  const i = focused,
    j = study.qc.accepted.indexOf(i),
    pass = j >= 0;
  const label = pass ? study.clustering.labels[j] : -1;
  const rows = [
    ["Source row", i + 1],
    ["Total UMIs", fmt(study.qc.total_umis[i])],
    ["Detected genes", fmt(study.qc.detected_genes[i])],
    ["Mitochondrial UMIs", fmt(study.qc.mitochondrial_umis[i])],
    [
      "Mitochondrial fraction",
      study.qc.mitochondrial_percent[i].toFixed(3) + "%",
    ],
  ];
  if (pass)
    rows.push(
      ["PCA neighbors", study.clustering.neighbor_counts[j]],
      [
        "Density role",
        label < 0 ? "noise" : study.clustering.core[j] ? "core" : "border",
      ],
      [
        "Candidate clusters",
        study.clustering.candidate_clusters[j].map((x) => x + 1).join(", ") ||
          "none",
      ],
    );
  $("cell-detail").innerHTML =
    `<h2>${esc(study.barcodes[i])}</h2><span class="badge">${pass ? (label < 0 ? "Retained · density noise" : `Retained · cluster ${label + 1}`) : "Excluded from analysis"}</span><dl>${rows.map(([k, v]) => `<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join("")}</dl>${!pass ? `<p>${esc(study.qc.exclusion_reasons[i].join(", ").replaceAll("_", " "))}</p>` : ""}${gene ? `<h2>${esc(gene.gene.symbol)} <span class="muted">${esc(gene.gene.id)}</span></h2><div class="gene-value">${gene.raw_umis[i]} <span>UMIs</span></div><p>${gene.log_normalized[i].toFixed(6)} log1p(UMIs per 10,000). Raw zero means not detected in this matrix; it does not establish biological absence.</p>` : ""}`;
}
async function chooseGene(query) {
  const ticket = ++geneEpoch,
    run = study?.run_id;
  if (!run) return;
  const hits = await api(`/api/genes?q=${encodeURIComponent(query)}`);
  if (ticket !== geneEpoch || study?.run_id !== run) return;
  if (!hits.length) throw new Error("No matching gene symbol or Ensembl ID");
  await loadGene(hits[0], ticket, run);
}
async function loadGene(item, ticket = ++geneEpoch, run = study.run_id) {
  const result = await api(`/api/studies/${run}/gene?index=${item.index}`);
  if (ticket !== geneEpoch || study.run_id !== run) return;
  gene = result;
  $("gene-query").value = item.symbol;
  $("gene-results").hidden = true;
  $("gene-summary").innerHTML =
    `<strong>${esc(item.symbol)}</strong> · ${esc(item.id)}<br>Detected in ${fmt(result.detected_accepted)} / ${fmt(result.accepted)} retained cells`;
  renderPlot();
  renderCell();
  renderCohort();
}
form.oninput = dirty;
form.onsubmit = async (event) => {
  event.preventDefault();
  if (!form.reportValidity() || busy) return;
  notice();
  try {
    busy = true;
    enable();
    const result = await post("/api/analyses", { settings: config() });
    if (result.state === "complete") {
      await loadStudy(result.run_id);
      return;
    }
    jobId = result.id;
    $("progress").hidden = false;
    $("cancel-analysis").hidden = false;
    poll();
  } catch (error) {
    busy = false;
    enable();
    notice(error.message);
  }
};
async function poll() {
  clearTimeout(polling);
  try {
    const job = await api("/api/job");
    if (!job || job.id !== jobId) return;
    if (job.state === "running") {
      $("progress-text").textContent =
        `Running ${job.phase} · previous accepted plot retained`;
      document
        .querySelectorAll("[data-phase]")
        .forEach((x) =>
          x.classList.toggle("active", x.dataset.phase === job.phase),
        );
      polling = setTimeout(poll, 600);
    } else {
      busy = false;
      jobId = null;
      $("cancel-analysis").hidden = true;
      $("progress").hidden = true;
      if (job.state === "complete") {
        meta = await api("/api/meta");
        renderMetadata();
        await loadStudy(job.run_id);
        notice(
          "Analysis accepted. Its source, parameters and implementation are recorded in the download.",
        );
      } else {
        enable();
        notice(job.error || job.state);
      }
    }
  } catch (error) {
    busy = false;
    enable();
    notice(error.message);
  }
}
$("cancel-analysis").onclick = async () => {
  if (!jobId) return;
  try {
    await post("/api/cancel", { job_id: jobId });
    $("progress-text").textContent =
      "Cancellation requested; waiting for owned process cleanup";
  } catch (error) {
    notice(error.message);
  }
};
$("study-select").onchange = () => loadStudy($("study-select").value);
document.querySelectorAll("[data-view]").forEach(
  (b) =>
    (b.onclick = () => {
      view = b.dataset.view;
      setView();
    }),
);
document
  .querySelectorAll("[data-panel]")
  .forEach((b) => (b.onclick = () => panel(b.dataset.panel)));
$("color-by").onchange = renderPlot;
$("select-area").onclick = () => {
  area = !area;
  scatter.area = area;
  $("select-area").setAttribute("aria-pressed", String(area));
  $("scatter").parentElement.classList.toggle("selecting", area);
};
$("clear-selection").onclick = () => {
  selected.clear();
  renderPlot();
  renderCohort();
};
$("gene-form").onsubmit = async (event) => {
  event.preventDefault();
  const ticket = ++geneEpoch,
    run = study.run_id;
  try {
    const hits = await api(
      `/api/genes?q=${encodeURIComponent($("gene-query").value)}`,
    );
    if (ticket !== geneEpoch || run !== study.run_id) return;
    if (!hits.length) throw new Error("No matching gene");
    $("gene-results").innerHTML = hits
      .map(
        (x) =>
          `<button type="button" data-gene="${x.index}">${esc(x.symbol)}<small>${esc(x.id)}</small></button>`,
      )
      .join("");
    $("gene-results").hidden = false;
    $("gene-results")
      .querySelectorAll("button")
      .forEach(
        (b) =>
          (b.onclick = async () => {
            try {
              await loadGene(
                hits.find((x) => x.index === Number(b.dataset.gene)),
              );
              $("color-by").value = "expression";
              renderPlot();
            } catch (error) {
              notice(error.message);
            }
          }),
      );
  } catch (error) {
    notice(error.message);
  }
};
$("barcode-form").onsubmit = (event) => {
  event.preventDefault();
  if (!study) return;
  const q = $("barcode-query").value.trim();
  let i = /^[0-9]+$/.test(q) ? Number(q) - 1 : study.barcodes.indexOf(q);
  if (!Number.isInteger(i) || i < 0 || i >= study.barcodes.length) {
    notice("Barcode or source row not found");
    return;
  }
  notice();
  focused = i;
  selected = new Set([i]);
  if (!study.qc.accepted.includes(i)) {
    view = "qc";
    setView();
  }
  renderCell();
  renderPlot();
  renderCohort();
};
$("export-cohort").onclick = async () => {
  if (!study || !gene || !selected.size) return;
  try {
    const payload = {
      run_id: study.run_id,
      indices: [...selected],
      gene_index: gene.gene.index,
    };
    const response = await fetch("/api/cohort", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error((await response.json()).error);
    const blob = await response.blob(),
      url = URL.createObjectURL(blob),
      a = document.createElement("a");
    a.href = url;
    a.download = "density-garden-cohort.csv";
    a.click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (error) {
    notice(error.message);
  }
};
$("source-open").onclick = () => {
  if (!meta || !study) return;
  const m = meta.source;
  $("source-content").innerHTML =
    `<p><strong>${esc(m.dataset)}</strong> · ${esc(m.publisher)} · Cell Ranger ${esc(m.cell_ranger)}</p><dl><dt>Matrix</dt><dd>${fmt(study.source.genes)} genes × ${fmt(study.source.barcodes)} cell-associated barcodes · ${fmt(study.source.nonzeros)} nonzero entries · ${fmt(study.source.total_umis)} UMIs</dd><dt>Published / cohort</dt><dd>${esc(m.published)} · one healthy donor · hg19</dd><dt>Source SHA-256</dt><dd><code>${esc(m.archive.sha256)}</code></dd><dt>Study identity</dt><dd><code>${study.run_id}</code></dd></dl><p>${esc(m.attribution)} <a href="${esc(m.page)}" target="_blank" rel="noreferrer">Publisher dataset</a> · <a href="${esc(m.license_url)}" target="_blank" rel="noreferrer">License</a></p><h3>Counts and exclusions</h3><p>Original nonzero values are verified as exact positive integers. The publisher already selected cell-associated barcodes. Our separate QC keeps the declared gene-count range and mitochondrial fraction, with every excluded source row retained in the report. Mitochondrial genes are the ${study.qc.mitochondrial_gene_indices.length} source symbols beginning MT-.</p><h3>Normalization and PCA</h3><p>${esc(study.features.selection)} ${esc(study.features.scaling)} Full SVD produces ${study.settings.components} unwhitened components. Library denominators include all source genes, including mitochondrial genes.</p><h3>Clustering and display</h3><p>${esc(study.clustering.border_policy)} t-SNE uses seed743, perplexity30 and750 iterations on the same PCA scores. It is not the clustering space. Observed neighborhood trustworthiness at k15: ${study.display.summary.trustworthiness_k15.toFixed(4)}; this is not biological validation.</p><h3>Limits</h3><ul>${study.limits.map((x) => `<li>${esc(x)}</li>`).join("")}</ul>`;
  $("source-dialog").showModal();
};
$("features-open").onclick = () => {
  if (!study) return;
  $("feature-rows").innerHTML = study.selected_genes
    .map(
      (g, i) =>
        `<tr><td>${esc(g.symbol)}</td><td>${esc(g.id)}</td><td>${study.features.log_sample_variance[i].toFixed(5)}</td><td>${study.pca_loadings[0][i].toFixed(5)}</td></tr>`,
    )
    .join("");
  $("features-dialog").showModal();
};
document
  .querySelectorAll("[data-close]")
  .forEach((b) => (b.onclick = () => $(b.dataset.close).close()));
async function boot() {
  try {
    meta = await api("/api/meta");
    renderMetadata();
    let saved;
    try {
      saved = localStorage.getItem("density-garden-study");
    } catch {}
    await loadStudy(
      meta.studies.some((x) => x.run_id === saved) ? saved : meta.baseline,
    );
    if (meta.job?.state === "running") {
      busy = true;
      jobId = meta.job.id;
      $("progress").hidden = false;
      $("cancel-analysis").hidden = false;
      enable();
      poll();
    }
  } catch (error) {
    notice(`Initialization failed: ${error.message}`);
    enable();
  }
}
boot();
