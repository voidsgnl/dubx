const API = "/api/v1";
const byId = (id) => document.getElementById(id);
let projects = [];
let selectedProjectId = null;

async function request(path, options = {}) {
  const response = await fetch(API + path, options);
  const type = response.headers.get("content-type") || "";
  const payload = type.includes("application/json") ? await response.json() : await response.text();
  if (!response.ok) {
    const detail = payload && typeof payload === "object" ? payload.detail : payload;
    throw new Error(detail || `Request failed (${response.status})`);
  }
  return payload;
}

function showNotice(message, kind = "") {
  const notice = byId("notice");
  notice.textContent = message;
  notice.className = `notice ${kind}`;
}

function formatDate(value) {
  if (!value) return "Recently updated";
  const date = new Date(value);
  return Number.isNaN(date.getTime()) ? "Recently updated" : date.toLocaleDateString(undefined, {year:"numeric",month:"short",day:"numeric"});
}

function renderProjects() {
  const list = byId("project-list");
  byId("project-count").textContent = `${projects.length} PROJECT${projects.length === 1 ? "" : "S"}`;
  list.replaceChildren();
  if (!projects.length) {
    const empty = document.createElement("div");
    empty.className = "empty-state";
    empty.textContent = "No projects yet. Create a project to start your first localization.";
    list.append(empty);
  }
  for (const project of projects) {
    const card = document.createElement("button");
    card.type = "button";
    card.className = "project-card" + (project.project_id === selectedProjectId ? " selected" : "");
    const top = document.createElement("div"); top.className = "project-top";
    const icon = document.createElement("span"); icon.className = "project-icon"; icon.textContent = "▣";
    const status = document.createElement("span"); status.className = "project-status"; status.textContent = (project.status || "active").toUpperCase();
    top.append(icon,status);
    const name = document.createElement("h3"); name.textContent = project.name;
    const meta = document.createElement("span"); meta.className = "project-meta"; meta.textContent = formatDate(project.updated_at);
    card.append(top,name,meta);
    card.addEventListener("click", () => selectProject(project.project_id));
    list.append(card);
  }
  const select = byId("import-project");
  const current = selectedProjectId || select.value;
  select.replaceChildren(new Option("Select a project", ""));
  for (const project of projects.filter(item => item.status === "active")) {
    select.add(new Option(project.name, project.project_id));
  }
  if (current && projects.some(item => item.project_id === current && item.status === "active")) select.value = current;
  else if (projects.some(item => item.status === "active")) select.value = projects.find(item => item.status === "active").project_id;
}

async function loadProjectMedia(projectId) {
  const list = byId("media-list");
  list.replaceChildren();
  if (!projectId) {
    byId("asset-count").textContent = "0 ASSETS";
    const empty = document.createElement("div"); empty.className = "asset-empty"; empty.textContent = "Select a project to view its imported media."; list.append(empty);
    return;
  }
  try {
    const assets = await request(`/projects/${encodeURIComponent(projectId)}/media?limit=100`);
    byId("asset-count").textContent = `${assets.length} ASSET${assets.length === 1 ? "" : "S"}`;
    if (!assets.length) {
      const empty = document.createElement("div"); empty.className = "asset-empty"; empty.textContent = "No source media in this project yet. Import a video above."; list.append(empty);
      return;
    }
    for (const asset of assets) {
      const row = document.createElement("div"); row.className = "asset-row";
      const icon = document.createElement("span"); icon.className = "asset-icon"; icon.textContent = "▶";
      const details = document.createElement("div"); details.className = "asset-details";
      const name = document.createElement("strong"); name.textContent = asset.filename;
      const duration = Number(asset.duration_seconds || 0);
      const meta = document.createElement("small");
      const size = Number(asset.size_bytes || 0);
      const sizeText = size >= 1073741824 ? (size/1073741824).toFixed(2)+" GB" : size >= 1048576 ? (size/1048576).toFixed(1)+" MB" : (size/1024).toFixed(0)+" KB";
      meta.textContent = `${duration ? Math.floor(duration/60)+"m "+Math.floor(duration%60)+"s · " : ""}${sizeText} · ${(asset.status || "imported").toUpperCase()}`;
      details.append(name,meta);
      const format = document.createElement("span"); format.className = "asset-format"; format.textContent = (asset.format || "VIDEO").split(",")[0].toUpperCase();
      row.append(icon,details,format); list.append(row);
    }
  } catch (error) {
    byId("asset-count").textContent = "—";
    const empty = document.createElement("div"); empty.className = "asset-empty error-text"; empty.textContent = "Could not load project media: " + error.message; list.append(empty);
  }
}

async function selectProject(projectId) {
  selectedProjectId = projectId;
  renderProjects();
  byId("import-project").value = projectId;
  const project = projects.find(item => item.project_id === projectId);
  showNotice(project ? `Selected “${project.name}” for the next media import.` : "");
  await loadProjectMedia(projectId);
}

async function loadProjects() {
  try {
    projects = await request("/projects?limit=100");
    if (selectedProjectId && !projects.some(item => item.project_id === selectedProjectId)) selectedProjectId = null;
    if (!selectedProjectId) selectedProjectId = projects.find(item => item.status === "active")?.project_id || null;
    renderProjects();
    await loadProjectMedia(selectedProjectId);
  } catch (error) {
    byId("project-list").textContent = "Could not load projects: " + error.message;
    showNotice(error.message, "error");
  }
}

byId("new-project-open").addEventListener("click", () => {
  byId("project-form").reset();
  byId("project-dialog").showModal();
  byId("project-name").focus();
});

byId("project-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const button = byId("create-project-button");
  button.disabled = true;
  try {
    const project = await request("/projects", {
      method: "POST",
      headers: {"Content-Type":"application/json"},
      body: JSON.stringify({name:byId("project-name").value,description:byId("project-description").value || null})
    });
    selectedProjectId = project.project_id;
    byId("project-dialog").close();
    await loadProjects();
    await selectProject(project.project_id);
    showNotice(`Project “${project.name}” created.`, "success");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    button.disabled = false;
  }
});

byId("import-project").addEventListener("change", (event) => {
  if (event.target.value) selectProject(event.target.value);
});

byId("media-file").addEventListener("change", (event) => {
  const file = event.target.files[0];
  byId("file-label").textContent = file ? file.name : "Choose a video file";
});

byId("import-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const file = byId("media-file").files[0];
  const projectId = byId("import-project").value;
  if (!file || !projectId) {
    showNotice("Choose a destination project and a video file.", "error");
    return;
  }
  const button = byId("import-button");
  button.disabled = true;
  showNotice("Importing and inspecting media with FFprobe. Large files may take a while.");
  try {
    const form = new FormData();
    form.append("file", file);
    const result = await request(`/media/import?project_id=${encodeURIComponent(projectId)}`, {method:"POST",body:form});
    byId("media-file").value = "";
    byId("file-label").textContent = "Choose a video file";
    const duration = Number(result.duration_seconds || 0);
    const durationText = duration ? ` · ${Math.floor(duration/60)}m ${Math.floor(duration%60)}s` : "";
    await loadProjectMedia(projectId);
    showNotice(`Imported ${result.filename}${durationText}. Source media is stored locally.`, "success");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    button.disabled = false;
  }
});

loadProjects();