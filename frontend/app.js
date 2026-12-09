let authToken = localStorage.getItem("cns_token") || "";
let currentUser = null;
let currentYear = 2026;
let currentPlanData = null;
let businessGroups = [];
let usersList = [];
let monthlyChartInstance = null;
let groupChartInstance = null;
let savingChartInstance = null;
let pendingWorkflowAction = null;

const fmtVND = (val) => new Intl.NumberFormat("vi-VN").format(Math.round(Number(val || 0)));

function showToast(msg, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.style.background = isError ? "#B3261E" : "#303030";
  el.classList.remove("hidden");
  setTimeout(() => el.classList.add("hidden"), 3500);
}

async function apiFetch(url, options = {}) {
  const headers = options.headers || {};
  if (authToken) headers["Authorization"] = `Bearer ${authToken}`;
  if (!(options.body instanceof FormData) && !headers["Content-Type"]) {
    headers["Content-Type"] = "application/json";
  }
  const res = await fetch(url, { ...options, headers });
  const json = await res.json();
  if (!res.ok || !json.success) {
    throw new Error(json.message || "Có lỗi xảy ra");
  }
  return json.data;
}

// --- Auth ---
function quickLogin(username) {
  document.getElementById("login-username").value = username;
  document.getElementById("login-password").value = "123456";
  document.getElementById("login-form").dispatchEvent(new Event("submit"));
}

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const errEl = document.getElementById("login-error");
  errEl.classList.add("hidden");
  try {
    const data = await apiFetch("/api/auth/login", {
      method: "POST",
      body: JSON.stringify({
        username: document.getElementById("login-username").value,
        password: document.getElementById("login-password").value,
      }),
    });
    authToken = data.token;
    localStorage.setItem("cns_token", authToken);
    currentUser = data.user;
    await enterWorkspace();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.classList.remove("hidden");
  }
});

document.getElementById("logout-btn").addEventListener("click", () => {
  localStorage.removeItem("cns_token");
  authToken = "";
  currentUser = null;
  document.getElementById("app-shell").classList.add("hidden");
  document.getElementById("login-screen").classList.remove("hidden");
});

async function enterWorkspace() {
  document.getElementById("login-screen").classList.add("hidden");
  document.getElementById("app-shell").classList.remove("hidden");
  document.getElementById("user-badge").textContent = `${currentUser.full_name} (${currentUser.role})`;
  document.getElementById("nav-admin-btn").classList.toggle("hidden", currentUser.role !== "ADMIN");
  businessGroups = await apiFetch("/api/business-groups");
  usersList = await apiFetch("/api/users");
  buildMonthInputs();
  await refreshCurrentView();
}

// --- Navigation & Sidebar ---
document.getElementById("toggle-sidebar-btn").addEventListener("click", () => {
  document.getElementById("sidebar").classList.toggle("collapsed");
});

document.getElementById("global-year").addEventListener("change", (e) => {
  currentYear = Number(e.target.value);
  refreshCurrentView();
});

document.querySelectorAll(".nav-item").forEach((btn) => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".nav-item").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    const view = btn.dataset.view;
    document.querySelectorAll(".view-section").forEach((s) => s.classList.add("hidden"));
    document.getElementById(`view-${view}`).classList.remove("hidden");
    refreshCurrentView();
  });
});

document.getElementById("fab-action-btn").addEventListener("click", () => {
  const activeView = document.querySelector(".nav-item.active").dataset.view;
  if (activeView === "expenses") {
    openExpenseModal();
  } else {
    openItemModal();
  }
});

async function refreshCurrentView() {
  const activeView = document.querySelector(".nav-item.active").dataset.view;
  try {
    if (activeView === "dashboard") await loadDashboard();
    if (activeView === "budget") await loadBudgetPlan();
    if (activeView === "expenses") await loadExpenses();
    if (activeView === "reconciliation") await loadReconciliation();
    if (activeView === "forecast") await loadForecast();
    if (activeView === "matrix") await loadMatrix();
    if (activeView === "admin") await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
}

// --- View 1: Dashboard ---
async function loadDashboard() {
  const data = await apiFetch(`/api/dashboard/summary?year=${currentYear}`);
  document.getElementById("dashboard-scope-badge").textContent =
    data.scope === "FULL_UNIT" ? "Phạm vi: Toàn đơn vị" : "Phạm vi: Nhóm phụ trách";

  const k = data.kpi;
  document.getElementById("kpi-grid").innerHTML = `
    <div class="kpi-card"><div class="kpi-label">Tổng Dự trù</div><div class="kpi-value">${fmtVND(k.total_budget)} ₫</div></div>
    <div class="kpi-card"><div class="kpi-label">Tổng Thực chi</div><div class="kpi-value">${fmtVND(k.total_actual)} ₫</div></div>
    <div class="kpi-card"><div class="kpi-label">Dư (+) / Hụt (-)</div><div class="kpi-value" style="color:${k.balance >= 0 ? '#146C2E' : '#B3261E'}">${fmtVND(k.balance)} ₫</div></div>
    <div class="kpi-card"><div class="kpi-label">Tổng Phát sinh</div><div class="kpi-value" style="color:#B06000">${fmtVND(k.total_variance)} ₫</div></div>
    <div class="kpi-card"><div class="kpi-label">% Tiết kiệm TB</div><div class="kpi-value" style="color:#0B57D0">${k.avg_saving_percent}%</div></div>
  `;

  if (monthlyChartInstance) monthlyChartInstance.destroy();
  monthlyChartInstance = new Chart(document.getElementById("monthly-chart"), {
    type: "bar",
    data: {
      labels: data.monthly_chart.map((m) => m.label),
      datasets: [
        { label: "Kế hoạch", data: data.monthly_chart.map((m) => m.planned), backgroundColor: "#A8C7FA", borderRadius: 6 },
        { label: "Thực chi", data: data.monthly_chart.map((m) => m.actual), backgroundColor: "#0B57D0", borderRadius: 6 },
      ],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });

  if (groupChartInstance) groupChartInstance.destroy();
  groupChartInstance = new Chart(document.getElementById("group-chart"), {
    type: "doughnut",
    data: {
      labels: data.group_chart.map((g) => g.group_name),
      datasets: [{
        data: data.group_chart.map((g) => g.planned),
        backgroundColor: ["#0B57D0", "#146C2E", "#E37400", "#8430CE"],
      }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });

  if (savingChartInstance) savingChartInstance.destroy();
  savingChartInstance = new Chart(document.getElementById("saving-chart"), {
    type: "bar",
    data: {
      labels: data.group_chart.map((g) => g.group_name),
      datasets: [{
        label: "% Tiết kiệm",
        data: data.group_chart.map((g) => g.saving_percent),
        backgroundColor: "#146C2E",
        borderRadius: 6,
      }],
    },
    options: { responsive: true, maintainAspectRatio: false },
  });

  document.getElementById("progress-list").innerHTML = data.items_progress.map((it) => `
    <div class="progress-row">
      <div>
        <strong>${it.item_code}</strong> - ${it.content}
        ${it.variance_amount > 0 ? `<span class="badge badge-warning">Phát sinh: ${fmtVND(it.variance_amount)} ₫</span>` : ""}
        <span class="badge ${it.completion_status === 'COMPLETED' ? 'badge-success' : 'badge-info'}">${it.completion_status}</span>
      </div>
      <div class="progress-track"><div class="progress-fill" style="width:${Math.min(it.progress_percent, 100)}%"></div></div>
      <div style="text-align:right">${it.progress_percent}% (${fmtVND(it.total_actual)} / ${fmtVND(it.total_budget)})</div>
    </div>
  `).join("");
}

// --- View 2: Budget Plan & 3-Tier Workflow ---
async function loadBudgetPlan() {
  const data = await apiFetch(`/api/budgets?year=${currentYear}`);
  currentPlanData = data;
  const plan = data.plan;
  document.getElementById("budget-plan-title").textContent = `${plan.title} (${plan.status})`;

  const lockBanner = document.getElementById("budget-lock-banner");
  const addBtn = document.getElementById("btn-add-item");
  const pdfLabel = document.getElementById("pdf-upload-label");

  if (plan.is_locked) {
    lockBanner.classList.remove("hidden");
    addBtn.classList.add("hidden");
    if (["DEPT_HEAD", "EXECUTIVE", "ADMIN"].includes(currentUser.role)) {
      pdfLabel.classList.remove("hidden");
    }
  } else {
    lockBanner.classList.add("hidden");
    pdfLabel.classList.add("hidden");
    addBtn.classList.toggle("hidden", !["STAFF", "DEPT_HEAD"].includes(currentUser.role));
  }

  renderStepper(plan.status);
  renderWorkflowActions(plan);

  const tbody = document.getElementById("budget-table-body");
  tbody.innerHTML = data.items.map((it) => {
    const q1 = it.m01 + it.m02 + it.m03;
    const q2 = it.m04 + it.m05 + it.m06;
    const q3 = it.m07 + it.m08 + it.m09;
    const q4 = it.m10 + it.m11 + it.m12;
    return `
      <tr>
        <td><input type="checkbox" class="budget-select-cb" value="${it.item_code}" checked /></td>
        <td><strong>${it.item_code}</strong></td>
        <td><span class="badge badge-info">${it.group_id}</span></td>
        <td>${it.content}</td>
        <td>${it.item_type === "RECURRING" ? "Thường xuyên" : "Mua sắm mới"}</td>
        <td class="num">${fmtVND(it.prev_year_cost)}</td>
        <td class="num">${fmtVND(it.est_curr_year_cost)}</td>
        <td class="num"><strong>${fmtVND(it.total_budget)}</strong></td>
        <td class="num">${fmtVND(q1)}</td>
        <td class="num">${fmtVND(q2)}</td>
        <td class="num">${fmtVND(q3)}</td>
        <td class="num">${fmtVND(q4)}</td>
        <td>${it.owner_name}</td>
        <td>
          ${it.can_edit ? `
            <button class="icon-btn" onclick="openItemModalById('${it.id}')" title="Sửa"><span class="material-symbols-outlined">edit</span></button>
            <button class="icon-btn" onclick="deleteItem('${it.id}')" title="Xóa"><span class="material-symbols-outlined">delete</span></button>
          ` : `<span class="material-symbols-outlined" style="font-size:16px;color:#999">lock</span>`}
        </td>
      </tr>
    `;
  }).join("");

  // Attachments
  document.getElementById("attachments-list").innerHTML = data.attachments.length
    ? data.attachments.map((a) => `
        <li>
          <a href="/api/attachments/${a.id}/download" target="_blank">📄 ${a.file_name}</a>
          <span> — ${a.uploaded_by_name} (${a.uploaded_at})</span>
        </li>
      `).join("")
    : "<li>Chưa có văn bản PDF đính kèm.</li>";

  // Logs
  const logs = await apiFetch(`/api/budgets/${plan.id}/logs`);
  document.getElementById("approval-logs-list").innerHTML = logs.length
    ? logs.map((l) => `<li><strong>${l.action}</strong> (${l.from_status} → ${l.to_status}) bởi <em>${l.actor_name}</em>: ${l.comment || "—"} <small>[${l.created_at}]</small></li>`).join("")
    : "<li>Chưa có lịch sử phê duyệt.</li>";
}

function renderStepper(status) {
  const steps = [
    { key: "DRAFT", label: "1. Bản Dự thảo (DRAFT)" },
    { key: "PENDING_DEPT_HEAD", label: "2. Chờ Trưởng Phòng duyệt" },
    { key: "PENDING_EXEC_APPROVAL", label: "3. Chờ Lãnh đạo TCT duyệt" },
    { key: "PUBLISHED", label: "4. Ban hành & Khóa cứng" },
  ];
  const order = ["DRAFT", "PENDING_DEPT_HEAD", "PENDING_EXEC_APPROVAL", "PUBLISHED"];
  const idx = order.indexOf(status);

  document.getElementById("approval-stepper").innerHTML = steps.map((s, i) => {
    let cls = "step";
    if (status === "REJECTED" && i === 0) cls += " rejected";
    else if (i < idx || status === "PUBLISHED") cls += " done";
    else if (i === idx) cls += " active";
    return `<div class="${cls}">${s.label}</div>`;
  }).join("") + (status === "REJECTED" ? `<div class="step rejected">Bị trả lại (REJECTED)</div>` : "");
}

function renderWorkflowActions(plan) {
  const el = document.getElementById("workflow-actions");
  el.innerHTML = "";
  if ((plan.status === "DRAFT" || plan.status === "REJECTED") && ["STAFF", "DEPT_HEAD"].includes(currentUser.role)) {
    el.innerHTML += `<button class="btn btn-primary" onclick="openWorkflowModal('SUBMIT', 'APPROVE', 'Gửi Trưởng Phòng/Ban kiểm tra')">Gửi Trưởng Phòng/Ban kiểm tra</button>`;
  }
  if (plan.status === "PENDING_DEPT_HEAD" && currentUser.role === "DEPT_HEAD") {
    el.innerHTML += `<button class="btn btn-primary" onclick="openWorkflowModal('DEPT', 'APPROVE', 'Xác nhận & Trình Lãnh đạo TCT')">Xác nhận & Trình Lãnh đạo TCT</button>`;
    el.innerHTML += `<button class="btn btn-danger" onclick="openWorkflowModal('DEPT', 'REJECT', 'Trả lại chỉnh sửa')">Trả lại chỉnh sửa</button>`;
  }
  if (plan.status === "PENDING_EXEC_APPROVAL" && currentUser.role === "EXECUTIVE") {
    el.innerHTML += `<button class="btn btn-primary" onclick="openWorkflowModal('EXEC', 'APPROVE', 'Duyệt Ban hành Chính thức')">Duyệt Ban hành Chính thức</button>`;
    el.innerHTML += `<button class="btn btn-danger" onclick="openWorkflowModal('EXEC', 'REJECT', 'Trả lại chỉnh sửa')">Trả lại chỉnh sửa</button>`;
  }
}

function openWorkflowModal(tier, decision, title) {
  pendingWorkflowAction = { tier, decision };
  document.getElementById("modal-wf-title").textContent = title;
  document.getElementById("wf-comment").value = "";
  document.getElementById("wf-comment").required = decision === "REJECT";
  document.getElementById("modal-workflow").classList.remove("hidden");
}

document.getElementById("form-workflow").addEventListener("submit", async (e) => {
  e.preventDefault();
  const comment = document.getElementById("wf-comment").value;
  const planId = currentPlanData.plan.id;
  try {
    if (pendingWorkflowAction.tier === "SUBMIT") {
      const selectedIds = Array.from(document.querySelectorAll(".budget-select-cb:checked")).map((cb) => cb.value);
      await apiFetch(`/api/budgets/${planId}/submit`, {
        method: "POST",
        body: JSON.stringify({ comment, selected_item_ids: selectedIds }),
      });
    } else if (pendingWorkflowAction.tier === "DEPT") {
      await apiFetch(`/api/budgets/${planId}/dept-review`, {
        method: "POST",
        body: JSON.stringify({ decision: pendingWorkflowAction.decision, comment }),
      });
    } else if (pendingWorkflowAction.tier === "EXEC") {
      await apiFetch(`/api/budgets/${planId}/exec-approve`, {
        method: "POST",
        body: JSON.stringify({ decision: pendingWorkflowAction.decision, comment }),
      });
    }
    closeModal("modal-workflow");
    showToast("Đã cập nhật trạng thái phê duyệt!");
    await loadBudgetPlan();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("pdf-upload-input").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const formData = new FormData();
  formData.append("file", file);
  try {
    await apiFetch(`/api/budgets/${currentPlanData.plan.id}/upload-pdf`, { method: "POST", body: formData });
    showToast("Đã đính kèm file PDF văn bản ký duyệt!");
    await loadBudgetPlan();
  } catch (err) {
    showToast(err.message, true);
  }
});

// --- Modal Item ---
function buildMonthInputs() {
  const wrap = document.getElementById("months-inputs");
  wrap.innerHTML = Array.from({ length: 12 }, (_, i) => {
    const k = `m${String(i + 1).padStart(2, "0")}`;
    return `<div><label>Tháng ${i + 1}</label><input type="number" class="month-input" data-key="${k}" value="0" min="0" oninput="recalcItemTotal()" /></div>`;
  }).join("");
}

function recalcItemTotal() {
  let sum = 0;
  document.querySelectorAll(".month-input").forEach((inp) => { sum += Number(inp.value || 0); });
  document.getElementById("item-total-preview").textContent = fmtVND(sum);
}

document.getElementById("btn-add-item").addEventListener("click", () => openItemModal());

function openItemModalById(itemId) {
  const item = (currentPlanData?.items || []).find((x) => x.id === itemId) || null;
  openItemModal(item);
}

function openItemModal(item = null) {
  const allowedGroups = currentUser.role === "STAFF"
    ? businessGroups.filter((g) => currentUser.assigned_groups.includes(g.id))
    : businessGroups;

  document.getElementById("item-group").innerHTML = allowedGroups.map((g) => `<option value="${g.id}">${g.id} - ${g.name}</option>`).join("");
  document.getElementById("item-owner").innerHTML = usersList.map((u) => `<option value="${u.id}">${u.full_name}</option>`).join("");

  document.getElementById("item-edit-id").value = item ? item.id : "";
  document.getElementById("modal-item-title").textContent = item ? "Cập nhật Hạng mục Dự trù" : "Thêm Hạng mục Dự trù";
  document.getElementById("item-code").value = item ? item.item_code : "";
  document.getElementById("item-content").value = item ? item.content : "";
  document.getElementById("item-type").value = item ? item.item_type : "RECURRING";
  document.getElementById("item-prev-cost").value = item ? item.prev_year_cost : 0;
  document.getElementById("item-est-cost").value = item ? item.est_curr_year_cost : 0;
  if (item) {
    document.getElementById("item-group").value = item.group_id;
    document.getElementById("item-owner").value = item.owner_id;
  } else {
    document.getElementById("item-owner").value = currentUser.id;
  }
  document.querySelectorAll(".month-input").forEach((inp) => {
    inp.value = item ? item[inp.dataset.key] : 0;
  });
  recalcItemTotal();
  document.getElementById("modal-item").classList.remove("hidden");
}

document.getElementById("form-item").addEventListener("submit", async (e) => {
  e.preventDefault();
  const editId = document.getElementById("item-edit-id").value;
  const monthly = {};
  document.querySelectorAll(".month-input").forEach((inp) => { monthly[inp.dataset.key] = Number(inp.value || 0); });
  const payload = {
    item_code: document.getElementById("item-code").value,
    group_id: document.getElementById("item-group").value,
    content: document.getElementById("item-content").value,
    item_type: document.getElementById("item-type").value,
    prev_year_cost: Number(document.getElementById("item-prev-cost").value || 0),
    est_curr_year_cost: Number(document.getElementById("item-est-cost").value || 0),
    owner_id: document.getElementById("item-owner").value,
    monthly_allocation: monthly,
  };
  try {
    const planId = currentPlanData.plan.id;
    if (editId) {
      await apiFetch(`/api/budgets/${planId}/items/${editId}`, { method: "PUT", body: JSON.stringify(payload) });
    } else {
      await apiFetch(`/api/budgets/${planId}/items`, { method: "POST", body: JSON.stringify(payload) });
    }
    closeModal("modal-item");
    showToast("Đã lưu hạng mục dự trù!");
    await loadBudgetPlan();
  } catch (err) {
    showToast(err.message, true);
  }
});

async function deleteItem(itemId) {
  if (!confirm("Xác nhận xóa hạng mục này?")) return;
  try {
    await apiFetch(`/api/budgets/${currentPlanData.plan.id}/items/${itemId}`, { method: "DELETE" });
    showToast("Đã xóa hạng mục!");
    await loadBudgetPlan();
  } catch (err) {
    showToast(err.message, true);
  }
}

// --- View 3: Expenses ---
async function loadExpenses() {
  const rows = await apiFetch(`/api/expenses?plan_year=${currentYear}`);
  document.getElementById("expense-table-body").innerHTML = rows.length
    ? rows.map((r) => `
        <tr>
          <td>${r.expense_date}</td>
          <td><strong>${r.item_code}</strong></td>
          <td><span class="badge badge-info">${r.group_id}</span></td>
          <td>${r.title}</td>
          <td>${r.expense_type === "PERIODIC" ? "Định kỳ" : "Đột xuất"}</td>
          <td class="num"><strong>${fmtVND(r.amount)}</strong></td>
          <td>${r.is_variance ? `<span class="badge badge-warning">Phát sinh</span> ${r.variance_reason}` : "Trong dự trù"}</td>
          <td>${r.created_by_name}</td>
        </tr>
      `).join("")
    : `<tr><td colspan="8" style="text-align:center">Chưa có phiếu mua sắm thực tế.</td></tr>`;
}

document.getElementById("btn-add-expense").addEventListener("click", openExpenseModal);
document.getElementById("exp-is-variance").addEventListener("change", (e) => {
  document.getElementById("variance-reason-wrap").classList.toggle("hidden", !e.target.checked);
});

async function openExpenseModal() {
  try {
    const budget = await apiFetch(`/api/budgets?year=${currentYear}`);
    const items = currentUser.role === "STAFF"
      ? budget.items.filter((i) => currentUser.assigned_groups.includes(i.group_id))
      : budget.items;
    document.getElementById("exp-item-id").innerHTML = items.map((i) => `<option value="${i.id}">${i.item_code} - ${i.content}</option>`).join("");
    document.getElementById("exp-date").value = new Date().toISOString().slice(0, 10);
    document.getElementById("modal-expense").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("form-expense").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await apiFetch("/api/expenses", {
      method: "POST",
      body: JSON.stringify({
        budget_item_id: document.getElementById("exp-item-id").value,
        expense_type: document.getElementById("exp-type").value,
        title: document.getElementById("exp-title").value,
        amount: Number(document.getElementById("exp-amount").value || 0),
        expense_date: document.getElementById("exp-date").value,
        due_date: document.getElementById("exp-due-date").value || null,
        is_variance: document.getElementById("exp-is-variance").checked,
        variance_reason: document.getElementById("exp-variance-reason").value,
        mark_item_completed: document.getElementById("exp-mark-completed").checked,
      }),
    });
    closeModal("modal-expense");
    showToast("Đã ghi nhận chi phí thực tế!");
    await loadExpenses();
  } catch (err) {
    showToast(err.message, true);
  }
});

// --- View 4: Reconciliation & Alerts ---
async function loadReconciliation() {
  const data = await apiFetch(`/api/reports/reconciliation?year=${currentYear}`);
  document.getElementById("reconciliation-table-body").innerHTML = data.items.map((it) => `
    <tr>
      <td><strong>${it.item_code}</strong></td>
      <td>${it.content}</td>
      <td class="num">${fmtVND(it.total_budget)}</td>
      <td class="num">${fmtVND(it.total_actual)}</td>
      <td class="num" style="color:${it.balance >= 0 ? '#146C2E' : '#B3261E'}"><strong>${fmtVND(it.balance)}</strong></td>
      <td class="num">${fmtVND(it.variance_amount)}</td>
      <td class="num">${it.saving_amount !== null ? fmtVND(it.saving_amount) : "—"}</td>
      <td class="num">${it.saving_percent !== null ? `${it.saving_percent}%` : "—"}</td>
      <td><span class="badge ${it.completion_status === 'COMPLETED' ? 'badge-success' : 'badge-info'}">${it.completion_status}</span></td>
      <td>
        ${it.completion_status !== "COMPLETED" && ["STAFF", "DEPT_HEAD"].includes(currentUser.role)
          ? `<button class="btn btn-tonal btn-sm" onclick="completeItem('${it.id}')">Chốt hoàn thành</button>`
          : "—"}
      </td>
    </tr>
  `).join("");

  if (["DEPT_HEAD", "EXECUTIVE", "ADMIN"].includes(currentUser.role)) {
    const logs = await apiFetch("/api/alerts/logs");
    document.getElementById("alerts-log-list").innerHTML = logs.length
      ? logs.map((l) => `<li><strong>[${l.alert_type}]</strong> tới <em>${l.recipient_email}</em>: ${l.subject} (${l.status})</li>`).join("")
      : "<li>Chưa có email cảnh báo nào được gửi.</li>";
  } else {
    document.getElementById("alerts-log-list").innerHTML = "<li>Chỉ Trưởng Phòng/Ban, Lãnh đạo & Admin xem nhật ký hệ thống.</li>";
  }
}

async function completeItem(itemId) {
  try {
    await apiFetch(`/api/budgets/items/${itemId}/complete`, { method: "PATCH" });
    showToast("Đã chốt hoàn thành hạng mục & tính % tiết kiệm!");
    await loadReconciliation();
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-trigger-alerts").addEventListener("click", async () => {
  try {
    const res = await apiFetch("/api/alerts/check-due", { method: "POST" });
    showToast(`Đã quét & gửi ${res.length} email cảnh báo!`);
    await loadReconciliation();
  } catch (err) {
    showToast(err.message, true);
  }
});

// --- View 5: Forecast ---
async function loadForecast() {
  const data = await apiFetch(`/api/budgets/forecast?from_year=${currentYear}`);
  document.getElementById("forecast-table-body").innerHTML = data.candidates.length
    ? data.candidates.map((c) => `
        <tr>
          <td><input type="checkbox" class="forecast-cb" value="${c.id}" checked /></td>
          <td><strong>${c.item_code}</strong></td>
          <td>${c.group_id}</td>
          <td>${c.content}</td>
          <td>${c.item_type === "RECURRING" ? "Thường xuyên" : "Mua sắm mới"}</td>
          <td class="num">${fmtVND(c.total_budget)}</td>
          <td class="num">${fmtVND(c.total_actual)}</td>
          <td>${c.forecast_reasons.join(", ")}</td>
        </tr>
      `).join("")
    : `<tr><td colspan="8" style="text-align:center">Không có hạng mục nào cần chuyển tiếp.</td></tr>`;
}

document.getElementById("forecast-select-all").addEventListener("change", (e) => {
  document.querySelectorAll(".forecast-cb").forEach((cb) => { cb.checked = e.target.checked; });
});

document.getElementById("btn-apply-forecast").addEventListener("click", async () => {
  const ids = Array.from(document.querySelectorAll(".forecast-cb:checked")).map((cb) => cb.value);
  try {
    const res = await apiFetch("/api/budgets/forecast/apply", {
      method: "POST",
      body: JSON.stringify({ from_year: currentYear, selected_item_ids: ids }),
    });
    showToast(`Đã chuyển tiếp ${res.created_items_count} hạng mục sang bản Dự thảo năm ${res.to_year}!`);
  } catch (err) {
    showToast(err.message, true);
  }
});

function closeModal(id) {
  document.getElementById(id).classList.add("hidden");
}

// Auto-restore session if token exists
if (authToken) {
  apiFetch("/api/auth/me").then((u) => {
    currentUser = u;
    enterWorkspace();
  }).catch(() => {
    localStorage.removeItem("cns_token");
    authToken = "";
  });
}


// --- Multi-select Budget Items ---
document.getElementById("budget-select-all").addEventListener("change", (e) => {
  document.querySelectorAll(".budget-select-cb").forEach((cb) => { cb.checked = e.target.checked; });
});

// --- View 6: Excel-like 12-Month Matrix ---
async function loadMatrix() {
  const data = await apiFetch(`/api/budgets?year=${currentYear}`);
  const monthSums = Array(12).fill(0);
  let grandTotal = 0;

  document.getElementById("matrix-table-body").innerHTML = data.items.map((it) => {
    grandTotal += Number(it.total_budget || 0);
    const cells = Array.from({ length: 12 }, (_, i) => {
      const val = Number(it[`m${String(i + 1).padStart(2, "0")}`] || 0);
      monthSums[i] += val;
      return `<td class="num">${fmtVND(val)}</td>`;
    }).join("");
    return `<tr><td><strong>${it.item_code}</strong></td><td>${it.group_id}</td><td>${it.content}</td><td class="num"><strong>${fmtVND(it.total_budget)}</strong></td>${cells}</tr>`;
  }).join("");

  const footCells = monthSums.map((s) => {
    const bg = s === 0 ? "background:#FEF7E0;color:#B06000;" : (grandTotal > 0 && s > grandTotal * 0.3 ? "background:#FCE8E6;color:#B3261E;" : "");
    return `<td class="num" style="font-weight:700;${bg}">${fmtVND(s)}</td>`;
  }).join("");
  document.getElementById("matrix-table-foot").innerHTML =
    `<tr style="background:#F6F8FC"><td colspan="3"><strong>TỔNG CỘNG THEO THÁNG</strong></td><td class="num"><strong>${fmtVND(grandTotal)}</strong></td>${footCells}</tr>`;
}

// --- View 7: Admin RBAC, Business Groups & Roles ---
async function loadAdminUsers() {
  const [users, groups, roles] = await Promise.all([
    apiFetch("/api/users"),
    apiFetch("/api/business-groups"),
    apiFetch("/api/roles"),
  ]);
  businessGroups = groups;

  document.getElementById("admin-users-body").innerHTML = users.map((u) => {
    const groupChecks = businessGroups.map((g) => `
      <label style="display:inline-flex;align-items:center;gap:4px;margin-right:8px;font-weight:400;">
        <input type="checkbox" class="u-grp-${u.id}" value="${g.id}" ${u.assigned_groups.includes(g.id) ? "checked" : ""} style="width:auto;" /> ${g.id}
      </label>
    `).join("");
    const roleOptions = roles.map((r) => `<option value="${r.id}" ${u.role === r.id ? "selected" : ""}>${r.id}</option>`).join("");
    return `
      <tr>
        <td>${u.id}</td>
        <td><input type="text" id="u-email-${u.id}" value="${u.username}" style="min-width:160px;" /></td>
        <td><input type="text" id="u-name-${u.id}" value="${u.full_name}" style="min-width:140px;" /></td>
        <td><input type="password" id="u-pass-${u.id}" placeholder="Để trống nếu giữ nguyên" style="min-width:130px;" /></td>
        <td><select id="u-role-${u.id}" style="width:auto;">${roleOptions}</select></td>
        <td>${groupChecks}</td>
        <td><input type="checkbox" id="u-active-${u.id}" ${u.is_active ? "checked" : ""} style="width:auto;" /> Hoạt động</td>
        <td><button class="btn btn-tonal btn-sm" onclick="saveUserRole('${u.id}')">Lưu</button></td>
      </tr>
    `;
  }).join("");

  document.getElementById("admin-groups-body").innerHTML = businessGroups.map((g) => `
    <tr>
      <td><strong>${g.id}</strong></td>
      <td><input type="text" id="g-name-${g.id}" value="${g.name}" /></td>
      <td><input type="text" id="g-desc-${g.id}" value="${g.description || ""}" /></td>
      <td>
        <button class="btn btn-tonal btn-sm" onclick="saveGroup('${g.id}')">Lưu</button>
        <button class="btn btn-danger btn-sm" onclick="deleteGroup('${g.id}')">Xóa</button>
      </td>
    </tr>
  `).join("");

  document.getElementById("admin-roles-body").innerHTML = roles.map((r) => `
    <tr>
      <td><strong>${r.id}</strong></td>
      <td><input type="text" id="r-name-${r.id}" value="${r.name}" /></td>
      <td><input type="text" id="r-desc-${r.id}" value="${r.description || ""}" /></td>
      <td>
        <button class="btn btn-tonal btn-sm" onclick="saveRole('${r.id}')">Lưu</button>
        ${r.is_system ? `<span class="badge badge-info">Hệ thống</span>` : `<button class="btn btn-danger btn-sm" onclick="deleteRole('${r.id}')">Xóa</button>`}
      </td>
    </tr>
  `).join("");
}

async function saveUserRole(userId) {
  try {
    const username = document.getElementById(`u-email-${userId}`).value;
    const full_name = document.getElementById(`u-name-${userId}`).value;
    const password = document.getElementById(`u-pass-${userId}`).value;
    const role = document.getElementById(`u-role-${userId}`).value;
    const is_active = document.getElementById(`u-active-${userId}`).checked;
    const assigned_groups = Array.from(document.querySelectorAll(`.u-grp-${userId}:checked`)).map((cb) => cb.value);
    const payload = { username, full_name, role, assigned_groups, is_active };
    if (password.trim()) payload.password = password.trim();
    await apiFetch(`/api/users/${userId}`, {
      method: "PUT",
      body: JSON.stringify(payload),
    });
    document.getElementById(`u-pass-${userId}`).value = "";
    showToast("Đã cập nhật thông tin, mật khẩu & phân quyền!");
  } catch (err) {
    showToast(err.message, true);
  }
}

async function saveRole(roleId) {
  try {
    await apiFetch(`/api/roles/${roleId}`, {
      method: "PUT",
      body: JSON.stringify({
        id: roleId,
        name: document.getElementById(`r-name-${roleId}`).value,
        description: document.getElementById(`r-desc-${roleId}`).value,
      }),
    });
    showToast("Đã cập nhật vai trò!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteRole(roleId) {
  if (!confirm(`Xác nhận xóa vai trò '${roleId}'?`)) return;
  try {
    await apiFetch(`/api/roles/${roleId}`, { method: "DELETE" });
    showToast("Đã xóa vai trò!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-add-role").addEventListener("click", async () => {
  const id = prompt("Nhập mã vai trò mới (VD: ACCOUNTANT):");
  if (!id) return;
  const name = prompt("Nhập tên vai trò:");
  if (!name) return;
  const description = prompt("Nhập mô tả quyền hạn:", "") || "";
  try {
    await apiFetch("/api/roles", {
      method: "POST",
      body: JSON.stringify({ id, name, description }),
    });
    showToast("Đã thêm vai trò mới!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
});

async function saveGroup(groupId) {
  try {
    await apiFetch(`/api/business-groups/${groupId}`, {
      method: "PUT",
      body: JSON.stringify({
        id: groupId,
        name: document.getElementById(`g-name-${groupId}`).value,
        description: document.getElementById(`g-desc-${groupId}`).value,
      }),
    });
    showToast("Đã cập nhật nhóm nghiệp vụ!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
}

async function deleteGroup(groupId) {
  if (!confirm(`Xác nhận xóa nhóm '${groupId}'?`)) return;
  try {
    await apiFetch(`/api/business-groups/${groupId}`, { method: "DELETE" });
    showToast("Đã xóa nhóm nghiệp vụ!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
}

document.getElementById("btn-add-group").addEventListener("click", async () => {
  const id = prompt("Nhập mã nhóm nghiệp vụ (VD: DAO_TAO):");
  if (!id) return;
  const name = prompt("Nhập tên nhóm nghiệp vụ:");
  if (!name) return;
  const description = prompt("Nhập mô tả (tùy chọn):", "") || "";
  try {
    await apiFetch("/api/business-groups", {
      method: "POST",
      body: JSON.stringify({ id, name, description }),
    });
    showToast("Đã thêm nhóm nghiệp vụ mới!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
});

document.getElementById("btn-open-new-user").addEventListener("click", async () => {
  const username = prompt("Nhập email/username người dùng mới:");
  if (!username) return;
  const full_name = prompt("Nhập họ và tên:");
  if (!full_name) return;
  const role = prompt("Nhập vai trò (STAFF, DEPT_HEAD, EXECUTIVE, ADMIN):", "STAFF") || "STAFF";
  try {
    await apiFetch("/api/users", {
      method: "POST",
      body: JSON.stringify({ username, full_name, role, assigned_groups: [] }),
    });
    showToast("Đã tạo tài khoản mới (mật khẩu mặc định: 123456)!");
    await loadAdminUsers();
  } catch (err) {
    showToast(err.message, true);
  }
});

// --- Free Internal AI Advisor ---
document.getElementById("btn-ai-consult-plan").addEventListener("click", async () => {
  const box = document.getElementById("ai-plan-result");
  try {
    const res = await apiFetch("/api/ai/consult", {
      method: "POST",
      body: JSON.stringify({ plan_year: currentYear }),
    });
    box.innerHTML = `<strong>🤖 Trợ lý AI Nội bộ (${res.warnings_count} cảnh báo):</strong>` +
      (res.warnings.length ? `<ul>${res.warnings.map((w) => `<li><strong>[${w.severity}]</strong> ${w.message}</li>`).join("")}</ul>` : "") +
      `<div><em>Gợi ý:</em> ${res.suggestions.join(" ")}</div>`;
    box.classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  }
});

async function consultItemWithAI() {
  const box = document.getElementById("ai-item-result");
  const monthly = {};
  let total = 0;
  document.querySelectorAll(".month-input").forEach((inp) => {
    const v = Number(inp.value || 0);
    monthly[inp.dataset.key] = v;
    total += v;
  });
  try {
    const res = await apiFetch("/api/ai/consult", {
      method: "POST",
      body: JSON.stringify({
        plan_year: currentYear,
        content: document.getElementById("item-content").value,
        group_id: document.getElementById("item-group").value,
        total_budget: total,
        prev_year_cost: Number(document.getElementById("item-prev-cost").value || 0),
        est_curr_year_cost: Number(document.getElementById("item-est-cost").value || 0),
        monthly_allocation: monthly,
        exclude_item_id: document.getElementById("item-edit-id").value || null,
      }),
    });
    box.innerHTML = `<strong>🤖 AI Kiểm tra (${res.warnings_count} cảnh báo):</strong>` +
      (res.warnings.length ? `<ul>${res.warnings.map((w) => `<li>${w.message}</li>`).join("")}</ul>` : "") +
      `<div>${res.suggestions.join(" ")}</div>`;
    box.classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  }
}


// --- Global Internal AI Chat (RBAC-Scoped) ---
document.getElementById("btn-open-ai-chat").addEventListener("click", async () => {
  try {
    const suggestions = await apiFetch("/api/ai/suggestions");
    document.getElementById("ai-suggested-chips").innerHTML = suggestions
      .map((s) => `<button type="button" class="chip" onclick="askAIQuestion('${s.replace(/'/g, "\\'")}')">${s}</button>`)
      .join("");
    document.getElementById("modal-ai-chat").classList.remove("hidden");
  } catch (err) {
    showToast(err.message, true);
  }
});

function askAIQuestion(q) {
  document.getElementById("ai-chat-input").value = q;
  document.getElementById("form-ai-chat").dispatchEvent(new Event("submit"));
}

document.getElementById("form-ai-chat").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = document.getElementById("ai-chat-input");
  const question = input.value.trim();
  if (!question) return;
  const history = document.getElementById("ai-chat-history");
  history.innerHTML += `<div style="margin-top:8px;"><strong>Bạn:</strong> ${question}</div>`;
  input.value = "";
  try {
    const res = await apiFetch("/api/ai/chat", {
      method: "POST",
      body: JSON.stringify({ question, plan_year: currentYear }),
    });
    history.innerHTML += `<div style="margin-top:6px;padding:8px;background:#fff;border-radius:8px;white-space:pre-line;"><strong>🤖 AI Nội bộ:</strong>\n${res.answer}</div>`;
    history.scrollTop = history.scrollHeight;
  } catch (err) {
    showToast(err.message, true);
  }
});
