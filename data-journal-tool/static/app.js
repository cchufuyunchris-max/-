const $ = (id) => document.getElementById(id);
let jobId = null;

const fileInput = $("manuscript");
const dropzone = $("dropzone");
const inspectBtn = $("inspectBtn");
const metadataPanel = $("metadataPanel");
const uploadPanel = $("uploadPanel");
const resultPanel = $("resultPanel");
const batchPanel = $("batchPanel");
const batchResultPanel = $("batchResultPanel");

function resetToStart(mode = "single") {
  jobId = null;
  metadataPanel.classList.add("hidden");
  resultPanel.classList.add("hidden");
  batchResultPanel.classList.add("hidden");
  document.querySelectorAll(".step").forEach((step) => step.classList.remove("active"));
  document.querySelector('[data-step="1"]').classList.add("active");
  if (mode === "batch") {
    uploadPanel.classList.add("hidden");
    batchPanel.classList.remove("hidden");
    $("batchMetadata").value = "";
    $("batchManuscripts").value = "";
    $("batchBuildBtn").disabled = true;
    $("batchMetadataName").textContent = "选择填写后的模板";
    $("batchManuscriptsName").textContent = "可一次选择多份 DOCX";
    $("singleMode").classList.remove("active");
    $("batchMode").classList.add("active");
  } else {
    batchPanel.classList.add("hidden");
    uploadPanel.classList.remove("hidden");
    $("batchMode").classList.remove("active");
    $("singleMode").classList.add("active");
    fileInput.value = "";
    inspectBtn.disabled = true;
    $("uploadTitle").textContent = "拖入文件，或点击选择";
    $("uploadHint").textContent = "文件不会上传到互联网，只在本机处理";
  }
  window.scrollTo({ top: 0, behavior: "smooth" });
}

$("singleMode").addEventListener("click", () => resetToStart("single"));
$("batchMode").addEventListener("click", () => resetToStart("batch"));

function toast(message) {
  const node = $("toast");
  node.textContent = message;
  node.classList.remove("hidden");
  clearTimeout(node._timer);
  node._timer = setTimeout(() => node.classList.add("hidden"), 5000);
}

function setBusy(button, busy, label) {
  if (busy) {
    button.dataset.label = button.textContent;
    button.textContent = label;
    button.disabled = true;
  } else {
    button.textContent = button.dataset.label || button.textContent;
    button.disabled = false;
  }
}

function selectFile(file) {
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".docx")) {
    toast("请选择 DOCX 文件");
    return;
  }
  const transfer = new DataTransfer();
  transfer.items.add(file);
  fileInput.files = transfer.files;
  $("uploadTitle").textContent = file.name;
  $("uploadHint").textContent = `${(file.size / 1024 / 1024).toFixed(2)} MB · 准备识别`;
  inspectBtn.disabled = false;
}

fileInput.addEventListener("change", () => selectFile(fileInput.files[0]));
["dragenter", "dragover"].forEach((name) => dropzone.addEventListener(name, (event) => {
  event.preventDefault(); dropzone.classList.add("drag");
}));
["dragleave", "drop"].forEach((name) => dropzone.addEventListener(name, (event) => {
  event.preventDefault(); dropzone.classList.remove("drag");
}));
dropzone.addEventListener("drop", (event) => selectFile(event.dataTransfer.files[0]));

inspectBtn.addEventListener("click", async () => {
  const file = fileInput.files[0];
  if (!file) return;
  setBusy(inspectBtn, true, "正在识别稿件…");
  const body = new FormData();
  body.append("manuscript", file);
  try {
    const response = await fetch("/api/inspect", { method: "POST", body });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "识别失败");
    jobId = data.job_id;
    const report = data.inspection;
    $("title").value = report.title_candidate || "";
    const years = (report.title_candidate || "").match(/(?:19|20)\d{2}\s*[–—-]\s*(?:19|20)\d{2}/);
    $("running_title").value = years ? years[0].replace(/[–—]/g, "-").replace(/\s/g, "") : "";
    const author = (report.data_corresponding_author_candidates || [])[0] || {};
    $("author_name").value = author.name || "";
    $("author_email").value = author.email || "";
    const dois = report.dois_found || [];
    $("dataset_doi").value = dois.find((doi) => doi.includes("sciencedb")) || dois[0] || "";
    $("access_date").value = new Date().toISOString().slice(0, 10);
    uploadPanel.classList.add("hidden");
    metadataPanel.classList.remove("hidden");
    document.querySelector('[data-step="1"]').classList.remove("active");
    document.querySelector('[data-step="2"]').classList.add("active");
    window.scrollTo({ top: metadataPanel.offsetTop - 24, behavior: "smooth" });
  } catch (error) {
    toast(error.message);
  } finally {
    setBusy(inspectBtn, false);
  }
});

$("topic_enabled").addEventListener("change", (event) => {
  $("topicNameField").classList.toggle("hidden", !event.target.checked);
  $("topic_name").required = event.target.checked;
});

function updateVolume() {
  const value = $("online_date").value.trim();
  const match = value.match(/^(\d{4})-(\d{2}|\*\*)-(\d{2}|\*\*)$/);
  if (!match) {
    $("volumeIssue").textContent = "请填写有效日期";
    return;
  }
  const year = Number(match[1]);
  const volume = 11 + year - 2026;
  const issue = match[2] === "**" ? "期号待定" : `第 ${Math.floor((Number(match[2]) - 1) / 3) + 1} 期`;
  $("volumeIssue").textContent = `${year} 年 · 第 ${volume} 卷 · ${issue}`;
}
$("online_date").addEventListener("input", updateVolume);

$("resetBtn").addEventListener("click", () => window.location.reload());
$("nextBtn").addEventListener("click", () => resetToStart("single"));
$("nextBatchBtn").addEventListener("click", () => resetToStart("batch"));

metadataPanel.addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = $("buildBtn");
  setBusy(button, true, "正在排版与质检…");
  const ids = [
    "title", "running_title", "classification", "topic_name", "article_doi",
    "article_cstr", "dataset_doi", "received_date", "accepted_date", "online_date",
    "author_name", "author_email", "email_aliases", "citation_authors",
    "dataset_version", "dataset_year", "access_date"
  ];
  const payload = { job_id: jobId, topic_enabled: $("topic_enabled").checked };
  ids.forEach((id) => payload[id] = $(id).value);
  try {
    const response = await fetch("/api/build", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "生成失败");
    $("downloadLink").href = data.download_url;
    $("reportLink").href = data.report_url;
    $("checks").innerHTML = data.report.layout.checks.map((item) =>
      `<div class="check"><strong>✓ ${item.name}</strong><span>${item.detail}</span></div>`
    ).join("");
    metadataPanel.classList.add("hidden");
    resultPanel.classList.remove("hidden");
    document.querySelector('[data-step="2"]').classList.remove("active");
    document.querySelector('[data-step="3"]').classList.add("active");
    window.scrollTo({ top: resultPanel.offsetTop - 24, behavior: "smooth" });
  } catch (error) {
    toast(error.message);
  } finally {
    setBusy(button, false);
  }
});

function updateBatchReady() {
  const metadata = $("batchMetadata").files[0];
  const manuscripts = $("batchManuscripts").files;
  $("batchBuildBtn").disabled = !(metadata && manuscripts.length);
  $("batchMetadataName").textContent = metadata ? metadata.name : "选择填写后的模板";
  $("batchManuscriptsName").textContent = manuscripts.length
    ? `已选择 ${manuscripts.length} 份 DOCX`
    : "可一次选择多份 DOCX";
}
$("batchMetadata").addEventListener("change", updateBatchReady);
$("batchManuscripts").addEventListener("change", updateBatchReady);

$("batchBuildBtn").addEventListener("click", async () => {
  const button = $("batchBuildBtn");
  setBusy(button, true, "正在逐篇排版与质检…");
  const body = new FormData();
  body.append("metadata", $("batchMetadata").files[0]);
  Array.from($("batchManuscripts").files).forEach((file) => body.append("manuscripts", file));
  try {
    const response = await fetch("/api/batch", { method: "POST", body });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "批量排版失败");
    $("batchDownloadLink").href = data.download_url;
    $("batchResultTitle").textContent = `已完成 ${data.summary.success} 篇终稿`;
    $("batchResultText").textContent = data.summary.failed
      ? `${data.summary.failed} 篇未通过，详细原因已写入 ZIP 内的汇总报告。`
      : "全部稿件均已通过固定版式和内容覆盖检查。";
    batchPanel.classList.add("hidden");
    batchResultPanel.classList.remove("hidden");
    document.querySelector('[data-step="1"]').classList.remove("active");
    document.querySelector('[data-step="3"]').classList.add("active");
    window.scrollTo({ top: batchResultPanel.offsetTop - 24, behavior: "smooth" });
  } catch (error) {
    toast(error.message);
  } finally {
    setBusy(button, false);
  }
});
