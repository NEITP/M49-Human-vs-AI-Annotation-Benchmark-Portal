// Theo dõi Pilot/Final với liên kết task CVAT, đồng bộ thời gian ClickHouse, form audit và form khóa cấu hình.
const names = { manual: "Manual", ai_assisted: "AI-assisted" };
const states = {
  not_started: "Chưa bắt đầu",
  waiting_for_pilot_lock: "Chờ duyệt pilot và khóa cấu hình",
  cvat_tasks_ready: "Đã chuẩn bị task",
  waiting_for_human_submissions: "Đang chờ bài gán nhãn",
  waiting_for_reference_audit: "Chờ audit tham chiếu",
  waiting_for_measured_timings: "Chờ đồng bộ thời gian CVAT (timings.csv)",
  evaluated: "Đã đánh giá",
  inference_ready: "Đã chạy AI",
};
let previous = "";
let pendingData = null;
function formFocused(root) {
  const active = document.activeElement;
  return Boolean(
    active &&
    typeof active.closest === "function" &&
    active.closest("form") &&
    typeof root.contains === "function" &&
    root.contains(active),
  );
}
function uiError(value) {
  return typeof window !== "undefined" && window.m49ErrorMessage
    ? window.m49ErrorMessage(value)
    : "Không thể thực hiện yêu cầu. Kiểm tra kết nối, đăng nhập và thử lại.";
}
const drafts = new Map();
// Tạo node bằng textContent để các giá trị được hiển thị an toàn như văn bản.
function element(tag, text) {
  const node = document.createElement(tag);
  if (text) node.textContent = text;
  return node;
}
// Form audit gắn hash reference; form khóa Final xác nhận quyết định pilot, giữ bản nháp theo endpoint và hash.
function confirmation(section, endpoint, audit, referenceHash) {
  const draftKey = endpoint + ":" + (referenceHash || "");
  const draft = drafts.get(draftKey) || {};
  const form = element("form");
  form.append(
    element(
      "h3",
      audit
        ? "Xác nhận audit tham chiếu"
        : "Duyệt pilot và khóa cấu hình final",
    ),
  );
  form.append(
    element(
      "p",
      audit
        ? "Người phụ trách chỉ xác nhận sau khi đã thực sự kiểm tra nhãn nguồn trên ảnh. Ghi phạm vi audit, số ảnh đã xem và các quyết định sửa nhãn."
        : "Xem kết quả pilot, kiểm tra cấu hình dưới đây rồi xác nhận sử dụng cho final. Thay đổi cấu hình trong configs/automation.json trước khi khóa nếu cần.",
    ),
  );
  const reviewer = element("input");
  reviewer.required = true;
  reviewer.placeholder = "Tên người phụ trách";
  reviewer.maxLength = 100;
  reviewer.id =
    "reviewer-" +
    endpoint.split("/").pop() +
    (audit ? "audit-" + referenceHash : "final");
  const reviewerLabel = element("label", "Tên người phụ trách");
  reviewerLabel.htmlFor = reviewer.id;
  form.append(reviewerLabel, reviewer);
  const notes = element("textarea");
  notes.required = audit;
  notes.placeholder = audit
    ? "Phạm vi và ghi chú audit"
    : "Ghi chú duyệt pilot, quyết định model/ngưỡng/guideline (tùy chọn)";
  notes.rows = 4;
  notes.style.width = "100%";
  notes.style.marginTop = "16px";
  notes.id =
    "notes-" +
    endpoint.split("/").pop() +
    (audit ? "audit-" + referenceHash : "final");
  const notesLabel = element("label", "Ghi chú");
  notesLabel.htmlFor = notes.id;
  form.append(notesLabel, notes);
  const checkbox = element("input");
  checkbox.type = "checkbox";
  checkbox.required = true;
  const label = element("label");
  label.append(
    checkbox,
    document.createTextNode(
      audit
        ? "Tôi đã thực hiện audit được mô tả ở trên."
        : "Tôi đã xem pilot và đồng ý khóa cấu hình final.",
    ),
  );
  form.append(label);
  const submit = element("button", audit ? "Ghi nhận audit" : "Khóa final");
  submit.type = "submit";
  form.append(submit);
  const status = element("p");
  status.role = "status";
  form.append(status);
  reviewer.value = draft.reviewer || "";
  notes.value = draft.notes || "";
  checkbox.checked = draft.confirmed || false;
  form.oninput = () =>
    drafts.set(draftKey, {
      reviewer: reviewer.value,
      notes: notes.value,
      confirmed: checkbox.checked,
    });
  form.onsubmit = async (event) => {
    event.preventDefault();
    submit.disabled = true;
    try {
      const response = await fetch(endpoint, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          reviewer: reviewer.value,
          notes: notes.value,
          confirmed: checkbox.checked,
          reference_sha256: referenceHash,
        }),
      });
      const result = await response.json();
      if (!response.ok) throw Error(result.detail || response.status);
      status.textContent =
        "Đã ghi nhận. Pipeline sẽ tự tiếp tục ở lượt kiểm tra kế tiếp.";
    } catch (e) {
      status.textContent = uiError(e.message);
      submit.disabled = false;
    }
  };
  section.append(form);
}
// Chỉ dựng lại khi trạng thái đổi; hiển thị sức khỏe watcher, block thiếu timing và cổng xác nhận.
async function load() {
  if (typeof document !== "undefined" && document.visibilityState === "hidden")
    return;
  try {
    const response = await fetch("/automation/status");
    if (!response.ok) throw Error(response.status);
    const data = await response.json();
    render(data);
  } catch (e) {
    const root = document.getElementById("content");
    if (!formFocused(root))
      root.textContent = "Không tải được trạng thái: " + uiError(e.message);
  }
}
function render(data) {
  const root = document.getElementById("content");
  if (formFocused(root)) {
    pendingData = data;
    return;
  }
  pendingData = null;
  const serialized = JSON.stringify(data);
  if (serialized === previous) return;
  previous = serialized;
  root.replaceChildren();
  for (const [split, group] of Object.entries(data)) {
    const section = element("section");
    section.append(
      element(
        "h2",
        (split === "pilot" ? "Pilot" : "Final") +
          (Number.isInteger(group.image_count)
            ? " · " + group.image_count + " ảnh"
            : ""),
      ),
      element("p", states[group.status.status] || group.status.status),
    );
    if (
      group.watcher &&
      group.watcher.health !== "ok" &&
      group.status.status !== "evaluated"
    ) {
      const warning = element(
        "p",
        `Cảnh báo watcher: ${{ not_running: "chưa chạy", stale: "mất tín hiệu", error: "lỗi", stopped: "đã dừng" }[group.watcher.health] || "cần kiểm tra"} (${group.watcher.health})${group.watcher.last_check ? " · Lần kiểm tra cuối: " + group.watcher.last_check : ""}`,
      );
      warning.role = "alert";
      section.append(warning);
    }
    if (group.tasks.some((task) => task.step))
      section.append(
        element(
          "p",
          "Làm đúng thứ tự Bước 1 trước, hoàn thành rồi mới mở Bước 2.",
        ),
      );
    if (
      group.status.status === "waiting_for_measured_timings" &&
      group.status.missing_blocks?.length
    )
      section.append(
        element(
          "p",
          "Các block còn thiếu timing: " +
            group.status.missing_blocks.join(", "),
        ),
      );
    if (!group.tasks.length)
      section.append(
        element(
          "p",
          split === "final"
            ? "Final được mở sau khi đánh giá pilot và khóa cấu hình."
            : "Task đang được chuẩn bị.",
        ),
      );
    if (group.tasks.length > 0) {
      const done = group.tasks.filter(task => task.timing_recorded === true).length;
      const total = group.tasks.length;
      const pct = Math.round(done / total * 100);
      const progress = element("div");
      progress.className = "progress-wrap";
      const track = element("div");
      track.className = "bar";
      const fill = element("span");
      fill.style.width = pct + "%";
      track.append(fill);
      progress.append(element("p", `Tiến độ timing: ${done} / ${total} block (${pct}%)`), track);
      section.append(progress);
    }
    for (const task of group.tasks) {
      const row = element("article");
      row.style.marginBottom = "12px";
      row.append(
        element(
          "p",
          `${task.step ? "Bước " + task.step + " · " : ""}${task.annotator} · ${names[task.workflow]} · Block: ${task.block}`,
        ),
      );
      row.append(element("p", "① Mở CVAT → ② Gán nhãn & lưu → ③ Hoàn tất job (thời gian lấy tự động từ CVAT)"));
      const badge = element(
        "span",
        task.timing_recorded === true ? "✓ Đã ghi timing" : "Chưa ghi timing",
      );
      badge.className =
        "badge " + (task.timing_recorded === true ? "running" : "pending");
      row.append(badge);
      const link = element("a", "Mở CVAT");
      link.className = "btn";
      link.href = task.url;
      link.target = "_blank";
      link.rel = "noopener";
      link.style.marginLeft = "12px";
      row.append(link);
      section.append(row);
    }
    if (group.reference_sha256) {
      const viewer = element("a", "Xem reference (A5)");
      viewer.href = "/reference.html?split=" + split;
      viewer.target = "_blank";
      viewer.rel = "noopener";
      section.append(viewer);
    }
    if (group.reference_sha256 || group.telemetry) {
      const panel = element("div"); panel.id = "telemetry-panel-" + split; panel.className = "telemetry-panel";
      panel.append(element("h3", "Thời gian thao tác từ ClickHouse CVAT (A5)"));
      const sync = element("button", "Đồng bộ log ClickHouse (A5)");
      const message = element("p"); message.setAttribute("role", "status");
      sync.onclick = async () => { sync.disabled = true; message.textContent = "Đang đồng bộ log…"; try { const response = await fetch("/automation/telemetry/" + encodeURIComponent(split) + "/sync", {method:"POST"}); if(!response.ok) throw Error(response.status); message.textContent = "Đồng bộ hoàn tất."; await load(); } catch(e) { message.textContent = uiError(e.message); sync.disabled = false; } };
      panel.append(sync, message);
      const blocks = group.telemetry?.blocks;
      if (Array.isArray(blocks) && blocks.length) { const table=element("table"),head=element("tr"); for(const title of ["Block","Active CVAT (s)","Wall (s)","Khoảng nghỉ bỏ qua","Trạng thái Job"]) head.append(element("th",title)); table.append(head); for(const b of blocks){const row=element("tr");for(const value of [b.block,b.clickhouse_seconds,b.wall_seconds,b.idle_gaps_skipped,b.job_status])row.append(element("td",value==null?"N/A":String(value)));table.append(row);} panel.append(table); }
      section.append(panel);
    }
    if (group.reference_sha256 && !group.audit_current)
      confirmation(
        section,
        "/automation/audit/" + split,
        true,
        group.reference_sha256,
      );
    if (
      split === "pilot" &&
      group.status.status === "evaluated" &&
      group.audit_current
    ) {
      const table = element("table");
      for (const [key, value] of Object.entries(group.inference_config || {})) {
        const row = element("tr");
        row.append(
          element("th", key),
          element(
            "td",
            typeof value === "object" ? JSON.stringify(value) : String(value),
          ),
        );
        table.append(row);
      }
      section.append(table);
      if (
        data.final.status.status === "waiting_for_pilot_lock" ||
        data.final.status.status === "not_started"
      )
        confirmation(section, "/automation/final-lock", false);
    }
    root.append(section);
  }
}
// Tải ngay rồi polling mỗi 30 giây để theo dõi tiến trình.
if (typeof document.getElementById === "function") {
  load();
  if (typeof setInterval === "function") setInterval(load, 30000);
}

if (typeof document.addEventListener === "function") {
  document.addEventListener("focusout", () =>
    setTimeout(() => {
      if (pendingData) render(pendingData);
    }, 0),
  );
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState !== "hidden") load();
  });
}
