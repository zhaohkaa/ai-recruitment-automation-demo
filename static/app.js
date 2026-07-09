const samples = [
  "HR小周：候选人张明，投递 Java 后端开发，手机号 13800138000，来自 Boss直聘。约了 7月12日 10:00 一面，薪资期望 25k，简历不错，沟通清晰，基础扎实。",
  "招聘群：李婷 产品经理，微信 liting_pm，猎聘推荐，今天一面通过，业务评价用户 sense 强，期望 32k，准备约二面。",
  "HR小周：候选人赵磊 后端开发，手机号 13711112222，来自猎聘，候选人拒绝 offer，原因是通勤时间太长，薪资期望 30k。",
  "周五那个前端候选人感觉还行，薪资差不多，可以再约一下。",
  "招聘群：高远 后端开发，手机号 13700003333，Offer 已发后今天确认已入职，薪资 28k，来源猎聘。"
];

const agentSamples = [
  samples[0],
  "算法工程师一面应该重点考察什么？",
  "候选人熟悉 Python 和 PyTorch，有模型部署经验，但沟通表达一般，算法基础中等。",
  "看板统计：现在招聘进度、渠道转化率和待复核情况怎么样？"
];

const fields = [
  ["name", "姓名"],
  ["role", "岗位"],
  ["phone", "手机号"],
  ["wechat", "微信号"],
  ["source", "来源渠道"],
  ["stage", "面试阶段"],
  ["interviewTime", "面试时间"],
  ["salary", "薪资意向"],
  ["evaluation", "面试评价"],
  ["abandonReason", "放弃原因"],
  ["owner", "负责人"]
];

const stageOptions = ["简历筛选", "待沟通", "待一面", "一面通过", "待二面", "二面通过", "Offer中", "已入职", "已放弃", "不合适"];

let activeView = "hr";
let lastExtraction = null;

const $ = (id) => document.getElementById(id);

async function api(path, options = {}) {
  const response = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "API request failed");
  return data;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((button) => {
    button.classList.toggle("active", button.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
}

async function loadInitial() {
  try {
    const health = await api("/api/health");
    const modeText = health.llm ? "LLM API 模式" : "本地规则兜底模式";
    const archText = health.architecture === "controlled-agent-workflow" ? "受控式 Agent Workflow" : "后端 Demo";
    $("serverStatus").textContent = `后端已连接 · ${archText} · ${modeText}`;
    $("messageInput").value = samples[0];
    await Promise.all([loadCandidates(), loadDashboard()]);
  } catch (error) {
    $("serverStatus").textContent = `后端未连接：${error.message}`;
  }
}

async function loadCandidates() {
  const data = await api(`/api/candidates?view=${activeView}`);
  renderTable(data.candidates);
}

async function loadDashboard() {
  const data = await api("/api/dashboard");
  renderDashboard(data);
}

async function parseCandidate() {
  const message = $("messageInput").value.trim();
  if (!message) return;
  $("parseBtn").disabled = true;
  $("parseBtn").textContent = "AI 解析中";
  try {
    const data = await api("/api/parse", {
      method: "POST",
      body: JSON.stringify({ message })
    });
    lastExtraction = data.extraction;
    renderExtraction(data.extraction, data.modelSource, data.action);
    $("syncBtn").disabled = false;
    await loadDashboard();
  } finally {
    $("parseBtn").disabled = false;
    $("parseBtn").textContent = "AI 解析";
  }
}

async function syncReviewedCandidate(event) {
  event?.preventDefault();
  if (!lastExtraction?.id) return;
  const formData = new FormData($("reviewForm"));
  const reviewedFields = Object.fromEntries(formData.entries());
  $("syncBtn").disabled = true;
  $("syncBtn").textContent = "同步中";
  try {
    const data = await api("/api/review", {
      method: "POST",
      body: JSON.stringify({ id: lastExtraction.id, fields: reviewedFields })
    });
    lastExtraction = data.candidate;
    renderExtraction(data.candidate, "human-review", "synced");
    await Promise.all([loadCandidates(), loadDashboard()]);
    switchTab("table");
  } finally {
    $("syncBtn").disabled = false;
    $("syncBtn").textContent = "确认同步到招聘表";
  }
}

async function resetData() {
  if (!window.confirm("确认重置示例数据？当前演示新增或修改的候选人记录会被恢复。")) return;
  await api("/api/reset", { method: "POST", body: "{}" });
  lastExtraction = null;
  renderExtraction(null);
  await Promise.all([loadCandidates(), loadDashboard()]);
}

function renderExtraction(candidate, modelSource = "--", action = "") {
  const form = $("reviewForm");
  form.innerHTML = "";

  if (!candidate) {
    $("confidenceText").textContent = "--";
    $("confidenceBar").style.width = "0";
    $("reviewBadge").textContent = "待解析";
    $("reviewBadge").className = "badge";
    $("modelSource").textContent = "模型来源：--";
    $("reviewList").innerHTML = "<li>等待企微消息解析</li>";
    $("syncBtn").disabled = true;
    fields.forEach(([key, label]) => form.appendChild(createField(key, label, "")));
    return;
  }

  fields.forEach(([key, label]) => form.appendChild(createField(key, label, candidate[key] || "")));
  const percent = Math.round((candidate.confidence || 0) * 100);
  $("confidenceText").textContent = `${percent}%`;
  $("confidenceBar").style.width = `${percent}%`;
  $("confidenceBar").style.background = candidate.review ? "var(--amber)" : "var(--teal)";
  $("modelSource").textContent = `模型来源：${modelSource}${action ? ` · ${action}` : ""}`;

  const badge = $("reviewBadge");
  badge.textContent = candidate.review ? "待复核" : action === "synced" ? "已同步" : "已生成复核结果";
  badge.className = `badge ${candidate.review ? "review" : "pass"}`;

  const reviewItems = candidate.reviewItems?.length ? candidate.reviewItems : ["关键字段完整；HR 可继续编辑后确认同步"];
  $("reviewBox").classList.toggle("empty", !candidate.review);
  $("reviewList").innerHTML = reviewItems.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  $("syncBtn").disabled = false;
}

function createField(key, label, value) {
  const wrapper = document.createElement("label");
  wrapper.className = "edit-field";
  let control = "";
  if (key === "stage") {
    control = `
      <select name="${key}">
        ${stageOptions.map((stage) => `<option value="${stage}" ${stage === value ? "selected" : ""}>${stage}</option>`).join("")}
      </select>
    `;
  } else if (key === "evaluation" || key === "abandonReason") {
    control = `<textarea name="${key}" spellcheck="false">${escapeHtml(value)}</textarea>`;
  } else {
    control = `<input name="${key}" value="${escapeHtml(value)}" />`;
  }
  wrapper.innerHTML = `<span>${label}</span>${control}`;
  return wrapper;
}

function renderTable(candidates) {
  $("candidateTable").innerHTML = candidates
    .map((candidate) => {
      const riskText = candidate.review ? "待复核" : candidate.stage === "已放弃" ? "已放弃" : candidate.stage === "不合适" ? "不合适" : "正常";
      const riskClass = candidate.review || ["已放弃", "不合适"].includes(candidate.stage) ? "risk" : "ok";
      return `
        <tr>
          <td><strong>${escapeHtml(candidate.name || "未知候选人")}</strong><small>${escapeHtml(candidate.contact || "联系方式待补")}</small></td>
          <td>${escapeHtml(candidate.role || "待确认")}</td>
          <td><span class="pill stage">${escapeHtml(candidate.stage || "待沟通")}</span></td>
          <td>${escapeHtml(candidate.source || "待确认")}</td>
          <td>${escapeHtml(candidate.salary || "待确认")}</td>
          <td><span class="pill ${riskClass}">${riskText}</span></td>
        </tr>
      `;
    })
    .join("");
}

function renderDashboard(data) {
  $("kpiGrid").innerHTML = data.kpis
    .map(
      (kpi) => `
        <div class="kpi-card">
          <span>${escapeHtml(kpi.label)}</span>
          <strong>${escapeHtml(kpi.value)}</strong>
          <em>${escapeHtml(kpi.hint)}</em>
        </div>
      `
    )
    .join("");

  const maxFunnel = Math.max(...data.funnel.map((item) => item.value), 1);
  $("funnelChart").innerHTML = data.funnel
    .map((item, index) => {
      const colors = ["var(--teal)", "var(--blue)", "var(--amber)", "var(--rose)", "var(--teal)"];
      return `
        <div class="bar-row">
          <span>${escapeHtml(item.label)}</span>
          <div class="track"><div class="fill" style="width:${Math.max(8, (item.value / maxFunnel) * 100)}%; background:${colors[index]}"></div></div>
          <strong>${item.value}</strong>
        </div>
      `;
    })
    .join("");

  $("channelChart").innerHTML = data.channels
    .map(
      (item) => `
        <div class="bar-row">
          <span>${escapeHtml(item.label)}</span>
          <div class="track"><div class="fill" style="width:${Math.max(8, item.rate)}%; background:var(--blue)"></div></div>
          <strong>${item.rate}%</strong>
        </div>
      `
    )
    .join("");

  $("alertList").innerHTML = data.alerts.map((item) => `<li>${escapeHtml(item)}</li>`).join("");
  $("logList").innerHTML = data.logs.map((item) => `<li>${escapeHtml(formatLog(item))}</li>`).join("");
}

function formatLog(log) {
  if (typeof log === "string") return log;
  const changes = (log.changedFields || [])
    .slice(0, 2)
    .map((item) => `${item.field}: ${item.oldValue || "空"} → ${item.newValue || "空"}`)
    .join("；");
  return `${log.operatedAt} ${log.operator} ${log.type} ${log.candidateName}${changes ? `（${changes}）` : ""}`;
}

async function askKnowledgeBase() {
  const question = $("askInput").value.trim();
  if (!question) return;
  const data = await api("/api/ask", {
    method: "POST",
    body: JSON.stringify({ question })
  });
  $("askResult").innerHTML = `${escapeHtml(data.answer)}<br><br><strong>引用来源：</strong>${data.sources.map(escapeHtml).join("、") || "无"}`;
}

async function scoreInterview() {
  const evaluation = $("scoreInput").value.trim();
  if (!evaluation) return;
  const data = await api("/api/score", {
    method: "POST",
    body: JSON.stringify({ evaluation })
  });
  $("scoreResult").innerHTML = `
    专业能力：${data.professional_score}　
    沟通适配：${data.communication_score}　
    岗位匹配：${data.position_match_score}　
    综合：${data.overall_score}<br>
    风险标签：${data.risk_tags.map(escapeHtml).join("、")}<br>
    建议：${escapeHtml(data.suggestion)}<br>
    <strong>${escapeHtml(data.notice)}</strong>
  `;
}

async function runAgentWorkflow() {
  const text = $("agentInput").value.trim();
  if (!text) return;
  $("agentRunBtn").disabled = true;
  $("agentRunBtn").textContent = "Agent 调度中";
  try {
    const data = await api("/api/agent", {
      method: "POST",
      body: JSON.stringify({ text })
    });
    renderAgentResult(data);
    if (data.task_type === "extract_candidate" && data.result) {
      lastExtraction = data.result;
      renderExtraction(data.result, data.modelSource, data.action);
      await Promise.all([loadCandidates(), loadDashboard()]);
    }
    if (data.task_type === "dashboard_query" && data.result?.kpis) {
      renderDashboard(data.result);
    }
  } finally {
    $("agentRunBtn").disabled = false;
    $("agentRunBtn").textContent = "运行 Agent Workflow";
  }
}

function renderAgentResult(data) {
  const calledAgents = data.called_agents?.length ? data.called_agents.join(" → ") : "未调用子 Agent";
  const reviewText = data.human_review_required ? "需要 HR 人工复核" : "无需强制复核";
  $("agentResult").innerHTML = `
    <div class="agent-meta">
      <span>任务类型：${escapeHtml(data.task_type)}</span>
      <span>调用 Agent：${escapeHtml(calledAgents)}</span>
      <span>控制点：${escapeHtml(reviewText)}</span>
    </div>
    <pre>${escapeHtml(JSON.stringify(formatAgentResult(data), null, 2))}</pre>
  `;
}

function formatAgentResult(data) {
  if (data.task_type === "extract_candidate") {
    const candidate = data.result || {};
    return {
      name: candidate.name,
      role: candidate.role,
      phone: candidate.phone,
      source: candidate.source,
      stage: candidate.stage,
      salary: candidate.salary,
      confidence: candidate.confidence,
      review: candidate.review,
      reviewItems: candidate.reviewItems || [],
      action: data.action
    };
  }
  if (data.task_type === "dashboard_query") {
    return {
      kpis: data.result?.kpis || [],
      alerts: data.result?.alerts || []
    };
  }
  return data.result;
}

function download(path) {
  const link = document.createElement("a");
  link.href = path;
  link.download = "";
  document.body.appendChild(link);
  link.click();
  link.remove();
}

document.querySelectorAll(".tab-btn").forEach((button) => {
  button.addEventListener("click", () => switchTab(button.dataset.tab));
});

document.querySelectorAll(".sample-btn").forEach((button) => {
  button.addEventListener("click", () => {
    $("messageInput").value = samples[Number(button.dataset.sample)];
  });
});

document.querySelectorAll(".agent-sample-btn").forEach((button) => {
  button.addEventListener("click", () => {
    $("agentInput").value = agentSamples[Number(button.dataset.agentSample)];
  });
});

document.querySelectorAll(".segment").forEach((button) => {
  button.addEventListener("click", async () => {
    activeView = button.dataset.view;
    document.querySelectorAll(".segment").forEach((segment) => segment.classList.remove("active"));
    button.classList.add("active");
    $("viewHint").textContent =
      activeView === "hr" ? "HR 视图：查看本人负责岗位和候选人数据。" : "管理层视图：查看全公司招聘大盘、渠道转化和异常预警。";
    await loadCandidates();
  });
});

$("parseBtn").addEventListener("click", parseCandidate);
$("reviewForm").addEventListener("submit", syncReviewedCandidate);
$("syncBtn").addEventListener("click", () => $("reviewForm").requestSubmit());
$("resetBtn").addEventListener("click", resetData);
$("refreshBtn").addEventListener("click", async () => {
  await Promise.all([loadCandidates(), loadDashboard()]);
});
$("exportCandidatesBtn").addEventListener("click", () => download("/api/export/candidates"));
$("exportLogsBtn").addEventListener("click", () => download("/api/export/logs"));
$("askBtn").addEventListener("click", askKnowledgeBase);
$("scoreBtn").addEventListener("click", scoreInterview);
$("agentRunBtn").addEventListener("click", runAgentWorkflow);

renderExtraction(null);
loadInitial();
