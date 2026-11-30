const state = { projectId: null, sprintId: null, plan: null, revision: null, activeView: "overview" };
const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const response = await fetch(path, {headers: {"Content-Type":"application/json"}, ...options});
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || "Request failed");
  return data;
}
function toast(message) {
  const el = $("#toast"); el.textContent = message; el.classList.add("show");
  setTimeout(() => el.classList.remove("show"), 2600);
}
async function init() {
  const projects = await api("/api/projects");
  await refreshProjectSelector(projects);
  if (projects.length && !state.projectId) state.projectId = projects[0].id;
  await refreshProjectSprint();
  showView("overview");
}

async function refreshProjectSelector(projects){
  if (!projects) projects = await api("/api/projects");
  const selector = $("#projectSelector");
  if (!selector) return;
  selector.innerHTML = projects.length
    ? projects.map(project => `<option value="${project.id}" ${project.id === state.projectId ? "selected":""}>${project.name}</option>`).join("")
    : `<option value="">No projects</option>`;
  selector.disabled = projects.length === 0;
  selector.onchange = async () => {
    state.projectId = Number(selector.value);
    state.sprintId = null;
    state.revision = null;
    await refreshProjectSprint();
    await showView(state.activeView);
  };
}

async function refreshProjectSprint(){
  if (!state.projectId) {
    state.sprintId = null;
    return;
  }
  const sprints = await api("/api/sprints");
  const projectSprints = sprints.filter(sprint => sprint.project_id === state.projectId);
  state.sprintId = projectSprints.length ? projectSprints[0].id : null;
}

async function showView(name) {
  state.activeView = name;
  document.querySelectorAll(".nav").forEach(b => b.classList.toggle("active", b.dataset.view === name));
  $("#pageTitle").textContent = name[0].toUpperCase()+name.slice(1).replace("-", " ");
  const view = $("#view");
  if (name === "overview") return renderOverview(view);
  if (name === "planner") return renderPlanner(view);
  if (name === "board") return renderBoard(view);
  if (name === "calendar") return renderCalendar(view);
  if (name === "dependencies") return renderDependencies(view);
  if (name === "activity") return renderActivity(view);
  if (name === "reports") return renderReports(view);
  if (name === "settings") return renderSettings(view);
}

async function renderOverview(view) {
  if (!state.projectId) { view.innerHTML = `<div class="empty"><h2>Start with a project</h2><p>Load the sample project or create tasks in the planner.</p></div>`; return; }
  const data = await api(`/api/dashboard/${state.projectId}`);
  const m = data.metrics;
  view.innerHTML = `<div class="cards">
    <div class="card"><p class="muted">Total tasks</p><div class="metric">${m.total}</div></div>
    <div class="card"><p class="muted">Completed</p><div class="metric">${m.completed}</div></div>
    <div class="card"><p class="muted">In progress</p><div class="metric">${m.in_progress}</div></div>
    <div class="card"><p class="muted">Blocked</p><div class="metric">${m.blocked}</div></div>
  </div>
  <div class="grid-2" style="margin-top:16px">
    <div class="card"><h2>${data.project.name}</h2><p class="muted">Sprint progress: ${m.completion_percentage}%</p>
      <div class="actions"><button class="primary" onclick="showView('planner')">Generate plan</button><button class="secondary" onclick="showView('board')">Open task board</button></div></div>
    <div class="card"><h3>Recent agent activity</h3><div class="list">${data.recent_events.map(e=>`<div><span class="badge">${e.agent_name}</span> ${e.action}</div>`).join("") || '<p class="muted">No activity yet.</p>'}</div></div>
  </div>`;
}

async function renderPlanner(view) {
  if (!state.projectId) {
    view.innerHTML = `<div class="empty">Load the sample project before generating a sprint plan.</div>`; return;
  }
  const settings = await api("/api/settings");
  view.innerHTML = `<div class="grid-2"><div class="card"><h2>Describe the developer work</h2>
    <div class="form"><textarea id="taskText" placeholder="Fix login validation, implement password reset, test registration..."></textarea>
      <div class="row"><label>Start date<input id="startDate" type="date" value="${new Date().toISOString().slice(0,10)}"></label>
      <label>Sprint duration<select id="duration"><option value="7">1 week</option><option value="14">2 weeks</option><option value="10">Custom</option></select></label>
      <label>Hours per day<input id="hours" type="number" min="1" max="24" value="${settings.daily_hours}"></label></div>
      <button id="generateBtn" class="primary">Generate Plan</button></div></div>
    <div class="card"><h3>Planning status</h3><div id="planPreview" class="muted">No plan generated yet.</div></div></div>
    <div id="planResult" style="margin-top:16px"></div>`;
  $("#generateBtn").onclick = async () => {
    $("#generateBtn").disabled = true;
    try {
      const result = await api("/api/agent/plan",{method:"POST",body:JSON.stringify({project_id:state.projectId,text:$("#taskText").value,start_date:$("#startDate").value,duration_days:Number($("#duration").value),daily_hours:Number($("#hours").value)})});
      state.sprintId=result.sprint_id; state.plan=result.plan;
      $("#planPreview").innerHTML = `<span class="badge">WAITING FOR APPROVAL</span><p>${result.plan.schedule.length} tasks scheduled, ${result.plan.unscheduled.length} held.</p>`;
      $("#planResult").innerHTML = renderPlan(result);
      toast("Sprint plan proposed");
    } catch(e) { toast(e.message); } finally { $("#generateBtn").disabled=false; }
  };
}
function renderPlan(result) {
  return `<div class="card"><div class="row"><h2>Suggested plan</h2><div class="actions"><button class="primary" onclick="approvePlan()">Approve Plan</button><button class="danger" onclick="rejectPlan()">Reject Plan</button></div></div>
  ${result.plan.capacity_warning ? '<p class="badge blocked">Capacity warning</p>' : ''}
  <p class="muted">${result.plan.explanation}</p><div class="schedule">${result.plan.schedule.map(s=>`<div class="schedule-item"><strong>${s.title}</strong><p class="muted">${s.date} · ${s.hours||0}h</p></div>`).join("")}</div>
  ${result.plan.unscheduled.length ? `<h3>Unscheduled</h3>${result.plan.unscheduled.map(u=>`<p>${u.title} — <span class="muted">${u.reason}</span></p>`).join("")}`:''}</div>`;
}
async function approvePlan(){ await api(`/api/sprints/${state.sprintId}/approve`,{method:"POST"}); toast("Plan approved"); showView("board"); }
async function rejectPlan(){ await api(`/api/sprints/${state.sprintId}/reject`,{method:"POST"}); toast("Plan rejected"); }

async function renderBoard(view) {
  if (!state.projectId) { view.innerHTML='<div class="empty">Load a project to see the task board.</div>'; return; }
  const tasks = await api(`/api/projects/${state.projectId}/tasks`);
  const columns = [["TODO","To Do"],["IN_PROGRESS","In Progress"],["BLOCKED","Blocked"],["COMPLETED","Completed"]];
  view.innerHTML=`<div class="board">${columns.map(([status,label])=>`<div class="column"><h3>${label}</h3>${tasks.filter(t=>t.status===status).map(t=>`<div class="task"><h3>${t.title}</h3><p class="muted">${t.description}</p>  <span class="badge ${status==="BLOCKED"?"blocked":""}">${t.priority}</span><p>${t.estimated_hours}h</p>
    <select onchange="handleStatusChange(${t.id},this.value,'${status}')">${["TODO","IN_PROGRESS","BLOCKED","COMPLETED"].map(s=>`<option ${s===status?"selected":""}>${s}</option>`).join("")}</select></div>`).join("")||'<p class="muted">No tasks</p>'}</div>`).join("")}</div>`;
  if (tasks.length) {
    const blocked=tasks.find(t=>t.status==="BLOCKED");
    if(blocked) {
      const revision = await api(`/api/sprints/${state.sprintId}/replan`).catch(()=>null);
      if(revision) state.revision=revision;
    }
    function handleStatusChange(id,status,currentStatus){
      if(status === "BLOCKED" && currentStatus !== "BLOCKED"){
        openBlockReasonModal(id);
      } else {
        updateStatus(id,status);
      }
    }
  }
  if(state.revision) view.insertAdjacentHTML("beforeend",`<div class="card" style="margin-top:16px"><h2>Adaptive replanning proposal</h2>
    <p>${state.revision.change_reason}</p>
    <div class="grid-2"><div><h3>Previous plan</h3><pre class="muted">${JSON.stringify(state.revision.previous_plan,null,2)}</pre></div>
    <div><h3>Proposed plan</h3><pre class="muted">${JSON.stringify(state.revision.proposed_plan,null,2)}</pre></div></div>
    <div class="actions"><button class="primary" onclick="approveRevision()">Approve Revision</button><button class="danger" onclick="rejectRevision()">Reject Revision</button></div></div>`);
}
async function updateStatus(id,status,blockReason=null){
  try {
    const payload={status};
    if(status==="BLOCKED") payload.block_reason=blockReason;
    await api(`/api/tasks/${id}`,{method:"PATCH",body:JSON.stringify(payload)});
    toast(status==="BLOCKED"?"Task blocked; revision proposal created":"Task status updated");
    state.revision=null;
    await synchronizeTaskData();
  } catch(error) {
    toast(error.message || "Task update failed");
  }
}
async function synchronizeTaskData(){
  const requests = [];
  if (state.projectId) {
    requests.push(api(`/api/dashboard/${state.projectId}`).catch(error => null));
  }
  if (state.sprintId) {
    requests.push(api(`/api/reports/sprint/${state.sprintId}`).catch(error => null));
  }
  requests.push(api("/api/agent/events").catch(error => null));
  await Promise.all(requests);
  await showView(state.activeView);
}
async function approveRevision(){ await api(`/api/sprints/${state.sprintId}/revisions/${state.revision.revision_id}/approve`,{method:"POST"}); toast("Revision approved"); state.revision=null; showView("board"); }
async function rejectRevision(){ await api(`/api/sprints/${state.sprintId}/revisions/${state.revision.revision_id}/reject`,{method:"POST"}); toast("Revision rejected"); state.revision=null; showView("board"); }

async function renderCalendar(view){ if(!state.sprintId){view.innerHTML='<div class="empty">No active sprint.</div>';return;} const s=await api(`/api/sprints/${state.sprintId}`); view.innerHTML=`<div class="card"><h2>${s.name}</h2><p class="muted">${s.start_date} to ${s.end_date} · ${s.capacity_hours}h capacity</p><div class="schedule">${(s.plan.schedule||[]).map(x=>`<div class="schedule-item"><strong>${x.title}</strong><p class="muted">${x.date||"Completed"} · ${x.hours||0}h</p></div>`).join("")}</div></div>`; }
async function renderDependencies(view){
  if(!state.projectId){view.innerHTML='<div class="empty">No project loaded.</div>';return;}
  const [tasks,data]=await Promise.all([
    api(`/api/projects/${state.projectId}/tasks`),
    api(`/api/projects/${state.projectId}/dependencies`)
  ]);
  const names=new Map(tasks.map(t=>[t.id,t.title]));
  view.innerHTML=`<div class="card"><h2>Task relationships</h2>
    ${data.dependencies.map(d=>`<div class="row" style="border-bottom:1px solid var(--line);padding:10px 0"><strong>${names.get(d.task_id)||d.task_id}</strong><span class="muted">depends on ${names.get(d.depends_on_task_id)||d.depends_on_task_id}</span></div>`).join("")||'<p class="muted">No dependencies identified.</p>'}
    ${data.blocked_task_ids.length?`<p class="badge blocked">Blocked tasks affect ${data.affected_task_ids.length} downstream task(s)</p>`:""}
  </div>`;
}
async function renderActivity(view){
  const events=await api("/api/agent/events");
  view.innerHTML=`<div class="card"><h2>Agent Activity</h2><div class="timeline">${events.map(e=>`<div class="event"><span>${e.agent_name}</span><span class="badge">${e.status}</span><span>${e.action}<br><small class="muted">${e.output_summary}</small></span></div>`).join("")||'<p class="muted">No agent activity yet.</p>'}</div></div>`;
}
async function renderReports(view){
  if(!state.projectId){view.innerHTML='<div class="empty">No project report yet.</div>';return;}
  const [daily,sprint]=await Promise.all([
    api("/api/reports/daily"),
    state.sprintId ? api(`/api/reports/sprint/${state.sprintId}`) : Promise.resolve(null)
  ]);
  const card=(title,report)=>`<div class="card"><h2>${title}</h2>
    <p>Completed: ${report.summary.completed}</p><p>Pending: ${report.summary.pending}</p>
    <p>In progress: ${report.summary.in_progress}</p><p>Blocked: ${report.summary.blocked}</p>
    <p>Overdue: ${report.summary.overdue}</p><p><strong>Completion: ${report.summary.completion_percentage}%</strong></p>
    <h3>Recommended next actions</h3>${report.recommended_next_actions.map(a=>`<p class="muted">${a}</p>`).join("")}</div>`;
  view.innerHTML=`<div class="grid-2">${card("Daily report",daily)}${sprint?card("Sprint report",sprint):'<div class="card"><h2>Sprint report</h2><p class="muted">No active sprint.</p></div>'}</div>
    ${state.sprintId?`<div class="actions" style="margin-top:16px"><a class="secondary" href="/api/reports/export/${state.sprintId}?format=json" target="_blank">Export JSON</a><a class="secondary" href="/api/reports/export/${state.sprintId}?format=csv">Export CSV</a></div>`:""}`;
}
async function renderSettings(view){ const s=await api("/api/settings"); view.innerHTML=`<div class="card" style="max-width:600px"><h2>Sprint settings</h2><div class="form"><label>Default sprint duration<input id="sd" type="number" value="${s.sprint_duration}"></label><label>Daily working hours<input id="dh" type="number" value="${s.daily_hours}"></label><label>Default estimation<input id="de" type="number" value="${s.default_estimation}"></label><button class="primary" onclick="saveSettings()">Save Settings</button></div></div>`; }
async function saveSettings(){ await api("/api/settings",{method:"PUT",body:JSON.stringify({sprint_duration:Number($("#sd").value),daily_hours:Number($("#dh").value),default_estimation:Number($("#de").value)})});toast("Settings saved"); }

document.querySelectorAll(".nav").forEach(b=>b.onclick=()=>showView(b.dataset.view));
$("#sampleBtn").onclick=async()=>{ try {const r=await api("/api/sample/load",{method:"POST"}); state.projectId=r.project_id; await refreshProjectSelector(); await refreshProjectSprint(); toast(r.loaded?"Sample project loaded":"Sample project already exists"); showView("overview"); }catch(e){toast(e.message);} };
$("#createProjectBtn").onclick=openCreateProjectModal;

function openCreateProjectModal(){
  const today=new Date();
  const start=today.toISOString().slice(0,10);
  const end=new Date(today); end.setDate(end.getDate()+13);
  const modal=document.createElement("div");
  modal.className="modal-backdrop";
  modal.innerHTML=`<div class="modal"><h2>Create Project</h2>
    <form id="createProjectForm" class="form">
      <label>Project name<input id="projectName" required maxlength="200" autocomplete="off"></label>
      <label>Description<textarea id="projectDescription" maxlength="5000"></textarea></label>
      <div class="row"><label>Start date<input id="projectStart" type="date" required value="${start}"></label>
      <label>End date<input id="projectEnd" type="date" required value="${end.toISOString().slice(0,10)}"></label></div>
      <label>Sprint duration (days)<input id="projectDuration" type="number" min="1" max="30" value="14" required></label>
      <div class="actions"><button type="submit" class="primary">Create Project</button><button type="button" class="secondary" id="cancelCreateProject">Cancel</button></div>
    </form></div>`;
  document.body.appendChild(modal);
  $("#cancelCreateProject").onclick=()=>modal.remove();
  $("#createProjectForm").onsubmit=async event=>{
    event.preventDefault();
    const name=$("#projectName").value.trim();
    const startDate=$("#projectStart").value;
    const endDate=$("#projectEnd").value;
    if(!name){toast("Project name is required");return;}
    if(!startDate||!endDate){toast("Start date and end date are required");return;}
    if(endDate<startDate){toast("End date must be on or after start date");return;}
    const duration=Number($("#projectDuration").value);
    if(duration<1||duration>30){toast("Sprint duration must be between 1 and 30 days");return;}
    try{
      const project=await api("/api/projects",{method:"POST",body:JSON.stringify({
        name,description:$("#projectDescription").value,start_date:startDate,end_date:endDate,sprint_duration:duration
      })});
      state.projectId=project.id;
      state.sprintId=null;
      await refreshProjectSelector();
      await refreshProjectSprint();
      modal.remove();
      toast("Project created");
      await showView("overview");
    }catch(error){toast(error.message||"Project creation failed");}
  };
}

function openBlockReasonModal(taskId){
  const modal=document.createElement("div");
  modal.className="modal-backdrop";
  modal.innerHTML=`<div class="modal"><h2>Block task</h2><form id="blockReasonForm" class="form">
    <label>Blocking reason<textarea id="blockingReason" required maxlength="2000" placeholder="Describe the blocker"></textarea></label>
    <div class="actions"><button type="submit" class="danger">Block Task</button><button type="button" class="secondary" id="cancelBlockReason">Cancel</button></div>
  </form></div>`;
  document.body.appendChild(modal);
  $("#cancelBlockReason").onclick=()=>{modal.remove();showView("board");};
  $("#blockReasonForm").onsubmit=async event=>{
    event.preventDefault();
    const reason=$("#blockingReason").value.trim();
    if(!reason){toast("Blocking reason is required");return;}
    modal.remove();
    await updateStatus(taskId,"BLOCKED",reason);
  };
}
init().catch(()=>showView("overview"));
setInterval(() => {
  if (!document.hidden) showView(state.activeView).catch(error => toast(error.message));
}, 30000);
