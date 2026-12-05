const form = document.querySelector("#task-form");
const taskList = document.querySelector("#task-list");
const search = document.querySelector("#search");
const statusFilter = document.querySelector("#filter-status");
const priorityFilter = document.querySelector("#filter-priority");
const notice = document.querySelector("#notice");
const saveButton = document.querySelector("#save-task");
const heading = document.querySelector("#editor-heading");
let selectedTaskId = null;

function element(tag, className = "", text = "") {
  const node = document.createElement(tag);
  node.className = className;
  node.textContent = text;
  return node;
}

async function request(url, method = "GET", data = null) {
  const response = await fetch(url, {
    method,
    headers: data ? { "Content-Type": "application/json" } : {},
    body: data ? JSON.stringify(data) : undefined,
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "Request failed.");
  return result;
}

function showError(error) {
  notice.textContent = error.message;
  notice.className = "notice visible error";
}

function renderTasks(tasks) {
  taskList.replaceChildren();
  document.querySelector("#task-count").textContent = tasks.length;

  if (!tasks.length) {
    const filtered = search.value || statusFilter.value || priorityFilter.value;
    const empty = element("div", "empty-state");
    empty.append(
      element("h3", "", filtered ? "No matching tasks" : "Nothing on your list yet"),
      element("p", "", filtered ? "Try changing your search or filters." : "Add a task above to get started."),
    );
    taskList.append(empty);
    return;
  }

  for (const task of tasks) {
    const card = element("article", "task-card");
    const topLine = element("div", "task-topline");
    const edit = element("button", "edit-button", "Edit");
    edit.type = "button";
    edit.addEventListener("click", () => editTask(task));
    topLine.append(element("h3", "task-title", task.title), edit);

    const badges = element("div", "badges");
    badges.append(
      element("span", `badge priority-${task.priority.toLowerCase()}`, task.priority),
      element(
        "span",
        `badge ${task.status === "Completed" ? "status-completed" : ""}`,
        task.status,
      ),
    );

    const details = element("div", "task-meta");
    details.append(
      badges,
      element("p", "due-date", task.due_date ? `Due ${task.due_date}` : "No due date"),
    );
    card.append(
      topLine,
      element("p", "task-description", task.description || "No description"),
      details,
      element("p", "task-id", `ID ${task.id}`),
    );
    taskList.append(card);
  }
}

async function loadTasks() {
  const filters = new URLSearchParams({
    search: search.value.trim(),
    status: statusFilter.value,
    priority: priorityFilter.value,
  });
  try {
    const result = await request(`/api/tasks?${filters}`);
    renderTasks(result.tasks);
  } catch (error) {
    showError(error);
  }
}

function editTask(task) {
  selectedTaskId = task.id;
  form.elements.title.value = task.title;
  form.elements.description.value = task.description;
  form.elements.priority.value = task.priority;
  form.elements.status.value = task.status;
  form.elements.due_date.value = task.due_date || "";
  heading.textContent = "Edit task";
  saveButton.textContent = "Save changes";
}

function clearForm() {
  form.reset();
  selectedTaskId = null;
  heading.textContent = "Create a task";
  saveButton.textContent = "Add task";
  notice.textContent = "";
  notice.className = "notice";
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const data = Object.fromEntries(new FormData(form));
  data.due_date = data.due_date || null;
  const editing = selectedTaskId !== null;
  const url = editing ? `/api/tasks/${encodeURIComponent(selectedTaskId)}` : "/api/tasks";
  saveButton.disabled = true;

  try {
    await request(url, editing ? "PATCH" : "POST", data);
    clearForm();
    await loadTasks();
  } catch (error) {
    showError(error);
  } finally {
    saveButton.disabled = false;
  }
});

document.querySelector("#new-task").addEventListener("click", clearForm);
search.addEventListener("input", loadTasks);
statusFilter.addEventListener("change", loadTasks);
priorityFilter.addEventListener("change", loadTasks);
loadTasks();
