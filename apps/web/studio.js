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

async function selectProject(projectId) {
  selectedProjectId = projectId;
  renderProjects();
  byId("import-project").value = projectId;
  const project = projects.find(item => item.project_id === projectId);
  showNotice(project ? `Selected “${project.name}” for the next media import.` : "");
}

async function loadProjects() {
  try {
    projects = await request("/projects?limit=100");
    if (selectedProjectId && !projects.some(item => item.project_id === selectedProjectId)) selectedProjectId = null;
    renderProjects();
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
    showNotice(`Imported ${result.filename}${durationText}. Source media is stored locally.`, "success");
  } catch (error) {
    showNotice(error.message, "error");
  } finally {
    button.disabled = false;
  }
});

loadProjects();