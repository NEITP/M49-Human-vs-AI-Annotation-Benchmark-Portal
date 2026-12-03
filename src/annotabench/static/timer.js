// Đo active time và wall time theo block, lưu phục hồi và gửi bản ghi khi hoàn tất.
const $ = (id) => document.getElementById(id);
// Tải bản sao CSV cục bộ; tải thành công không chứng minh máy chủ đã lưu phiên.
function save(filename, text, type = "application/json") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
let timer = null;
let timerRole = null;
const TAB_KEY = "annotabench-timer-tab";
const TIMER_KEY = "annotabench-timer";
const tabId = crypto.randomUUID();
// Khóa single-tab có hạn 10 giây và được gia hạn bằng heartbeat; phát hiện khoảng gián đoạn quá 5 phút.
const LOCK_TTL_MS = 10000;
const SLEEP_GAP_MS = 300000;
let lastTick = Date.now();
let ownsTimer = false;
let identityAllowed = true;
let timerLoaded = false;
// Đọc khóa tab; JSON hỏng được coi là không có khóa.
function lockRecord() {
  try {
    return JSON.parse(localStorage.getItem(TAB_KEY));
  } catch {
    return null;
  }
}
// Chỉ mở nút khi tab sở hữu khóa, danh tính hợp lệ và trạng thái phiên cho phép.
function timerControls() {
  $("start").disabled = !ownsTimer || !identityAllowed || Boolean(timer);
  $("pause").disabled =
    !ownsTimer || !identityAllowed || !timer || Boolean(timer.finishedRecord);
  $("finish").disabled = !ownsTimer || !identityAllowed || !timer;
}
// Giành hoặc gia hạn khóa; khi nhận khóa hết hạn, đọc snapshot mới nhất rồi phục hồi ở trạng thái dừng.
function claimTimer() {
  const lock = lockRecord();
  if (
    lock &&
    lock.tabId !== tabId &&
    Date.now() - lock.heartbeat < LOCK_TTL_MS
  ) {
    ownsTimer = false;
    timerControls();
    $("timer-status").textContent =
      "Một tab timer khác đang giữ khóa. Đóng tab đó trước khi bắt đầu hoặc tiếp tục ở đây.";
    return false;
  }
  if (timerLoaded && !ownsTimer) {
    // Re-read the owner's latest snapshot before taking over an expired lock.
    const latest = localStorage.getItem(TIMER_KEY);
    timer = latest ? JSON.parse(latest) : null;
    if (timer) {
      if (timer.running && !timer.finishedRecord)
        timer.active += Math.max(0, timer.lastSaved - timer.last) || 0;
      timer.running = false;
      timer.last = Date.now();
      lastTick = Date.now();
      if (timerRole && timerRole !== "A5" && timer.annotator !== timerRole) {
        identityAllowed = false;
        timerControls();
        return false;
      }
    }
  }
  localStorage.setItem(
    TAB_KEY,
    JSON.stringify({ tabId, heartbeat: Date.now() }),
  );
  ownsTimer = lockRecord()?.tabId === tabId;
  timerControls();
  return ownsTimer;
}
// Khoảng nhảy quá 5 phút tự pause tại lần kiểm tra trước, loại thời gian gián đoạn khỏi active time.
function sleepCheck(now) {
  if (
    timer?.running &&
    !timer.finishedRecord &&
    now - lastTick > SLEEP_GAP_MS
  ) {
    timer.active += Math.max(0, lastTick - timer.last);
    timer.running = false;
    timer.incident =
      "Timer tự tạm dừng lúc " +
      new Date(lastTick).toLocaleString() +
      " vì phát hiện máy ngủ hoặc đồng hồ nhảy quá 5 phút. Khoảng gián đoạn không được tính; kiểm tra trước khi tiếp tục.";
    $("timer-status").textContent = timer.incident;
  }
  lastTick = now;
}
// Bổ sung block cũ trước khi gán giá trị vào select.
function ensureBlock(value) {
  const select = $("block");
  if (
    typeof document.createElement === "function" &&
    typeof select.append === "function" &&
    !Array.from(select.options || []).some((o) => o.value === value)
  ) {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = value;
    select.append(option);
  }
  select.value = value;
}
function formattedTime(ms) {
  const seconds = Math.floor(Math.max(0, ms) / 1000);
  const parts = [Math.floor(seconds / 60) % 60, seconds % 60];
  if (seconds >= 3600) parts.unshift(Math.floor(seconds / 3600));
  return parts.map((v) => String(v).padStart(2, "0")).join(":");
}
function timerDisplay() {
  const active = timer
    ? timer.active +
      (timer.running && !timer.finishedRecord ? Date.now() - timer.last : 0)
    : 0;
  const formatted = formattedTime(active);
  $("clock").textContent = formatted;
  const badge = $("timer-badge");
  if (badge) {
    badge.textContent = !timer
      ? "CHƯA CHẠY"
      : timer.finishedRecord
        ? "CHỜ LƯU LẠI"
        : timer.running
          ? "ĐANG CHẠY"
          : "TẠM DỪNG";
    badge.className =
      "badge " +
      (!timer
        ? "idle"
        : timer.finishedRecord
          ? "pending"
          : timer.running
            ? "running"
            : "paused");
  }
  if (typeof document !== "undefined")
    document.title = timer
      ? `${timer.running ? "⏱" : "⏸"} ${formatted} · ${timer.block}`
      : "M49 Timer";
}
// Hiển thị active time, khóa định danh và lưu snapshot để phục hồi.
function timerView() {
  if (!timer || !ownsTimer) return;
  ensureBlock(timer.block);
  for (const [id, key] of [
    ["annotator", "annotator"],
    ["timing-workflow", "workflow"],
    ["block", "block"],
  ]) {
    $(id).value = timer[key];
    $(id).disabled = true;
  }
  timerDisplay();
  $("pause").textContent = timer.running ? "Tạm dừng" : "Tiếp tục";
  timer.lastSaved = Date.now();
  localStorage.setItem(TIMER_KEY, JSON.stringify(timer));
  timerControls();
}
// Chỉ tạo phiên UUID mới khi có quyền và khóa tab, không thay phiên đang tồn tại.
$("start").onclick = () => {
  if (!identityAllowed || !claimTimer() || timer) return;
  const now = Date.now();
  lastTick = now;
  timer = {
    session_id: crypto.randomUUID(),
    annotator: $("annotator").value,
    workflow: $("timing-workflow").value,
    block: $("block").value,
    start: now,
    last: now,
    active: 0,
    running: true,
  };
  timerView();
};
// Cộng active time khi dừng hoặc đặt mốc mới khi tiếp tục; không chạy lại phiên đã kết thúc.
$("pause").onclick = () => {
  if (
    !timer ||
    timer.finishedRecord ||
    !identityAllowed ||
    !claimTimer() ||
    !timer ||
    timer.finishedRecord
  )
    return;
  const now = Date.now();
  const wasRunning = timer.running;
  sleepCheck(now);
  if (wasRunning && !timer.running) {
    timerView();
    return;
  }
  if (timer.running) {
    timer.active += now - timer.last;
    timer.running = false;
  } else {
    timer.last = now;
    timer.running = true;
  }
  timerView();
};
// Chốt finishedRecord một lần; thử gửi lại giữ nguyên UUID và số đo, chỉ xóa phiên khi máy chủ lưu thành công.
$("finish").onclick = async () => {
  if (!timer || !identityAllowed || !claimTimer() || !timer) return;
  const now = Date.now();
  sleepCheck(now);
  if (!timer.finishedRecord) {
    timer.active += timer.running ? now - timer.last : 0;
    timer.running = false;
    timer.finishedRecord = {
      session_id: timer.session_id,
      annotator: timer.annotator,
      workflow: timer.workflow,
      block: timer.block,
      active_seconds: timer.active / 1000,
      wall_seconds: (now - timer.start) / 1000,
    };
  }
  timerView();
  $("finish").disabled = true;
  const record = timer.finishedRecord;
  const clean = (v) => '"' + String(v).replaceAll('"', '""') + '"';
  const fields = [
    "session_id",
    "annotator",
    "workflow",
    "block",
    "active_seconds",
    "wall_seconds",
  ];

  try {
    const response = await fetch("/automation/timings", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(record),
    });
    if (!response.ok) {
      const problem = await response.json();
      throw Error(problem.detail || response.status);
    }
    if (!ownsTimer || !claimTimer()) return;
    timer = null;
    localStorage.removeItem(TIMER_KEY);
    for (const id of ["annotator", "timing-workflow", "block"])
      $(id).disabled = false;
    if (timerRole && timerRole !== "A5") {
      $("annotator").value = timerRole;
      $("annotator").disabled = true;
      $("timing-workflow").disabled = true;
    }
    timerControls();
    timerDisplay();
    $("timer-status").textContent =
      "Máy chủ đã lưu thời gian thành công. Có thể đóng tab này.";
  } catch (e) {
    save(
      `timing-${timer.session_id}.csv`,
      fields.join(",") +
        "\n" +
        fields.map((k) => clean(record[k])).join(",") +
        "\n",
      "text/csv",
    );
    timerControls();
    $("timer-status").textContent =
      "Đã tải CSV nhưng chưa lưu máy chủ: " +
      (typeof window !== "undefined" && window.m49ErrorMessage
        ? window.m49ErrorMessage(e.message)
        : "Không kết nối được máy chủ. Kiểm tra mạng và đăng nhập lại.") +
      ". Phiên đã kết thúc được giữ lại; bấm Hoàn tất để thử lại.";
  }
};
claimTimer();
// Khôi phục ở trạng thái pause, giữ phiên đã chốt và cảnh báo nếu block trên URL khác phiên đã lưu.
const stored = localStorage.getItem(TIMER_KEY);
if (stored) {
  try {
    timer = JSON.parse(stored);
    if (!timer.finishedRecord && timer.running)
      timer.active += Math.max(0, timer.lastSaved - timer.last) || 0;
    timer.running = false;
    timer.last = Date.now();
    if (ownsTimer) {
      $("timer-status").textContent = timer.finishedRecord
        ? "Phiên đã kết thúc nhưng chưa lưu máy chủ. Bấm Hoàn tất để thử gửi lại."
        : timer.incident ||
          "Đã khôi phục session ở trạng thái tạm dừng. Kiểm tra khoảng thời gian từ lần lưu cuối.";
      const params = new URLSearchParams(location.search);
      if (
        (params.has("block") && params.get("block") !== timer.block) ||
        (params.has("workflow") && params.get("workflow") !== timer.workflow)
      )
        $("timer-status").textContent +=
          " Cảnh báo: đang khôi phục block " +
          timer.block +
          " (" +
          timer.workflow +
          "), khác block trên URL " +
          (params.get("block") || timer.block) +
          " (" +
          (params.get("workflow") || timer.workflow) +
          "). Hãy kết thúc phiên cũ trước khi đổi block.";
      timerView();
    }
  } catch {
    if (ownsTimer) localStorage.removeItem(TIMER_KEY);
  }
}
if (!timer) {
  const params = new URLSearchParams(location.search);
  for (const [key, id] of [
    ["annotator", "annotator"],
    ["block", "block"],
  ]) {
    if (params.has(key)) {
      if (key === "block") ensureBlock(params.get(key));
      else $(id).value = params.get(key);
    }
  }
  if (["manual", "ai_assisted"].includes(params.get("workflow")))
    $("timing-workflow").value = params.get("workflow");
}
timerControls();
timerLoaded = true;
timerDisplay();
// Kiểm tra và gia hạn mỗi giây; mất khóa qua storage hoặc đóng trang thì ngừng ghi ở tab này.
setInterval(() => {
  if (!identityAllowed || !ownsTimer || !claimTimer()) return;
  if (timer) {
    sleepCheck(Date.now());
    timerView();
  }
}, 1000);
if (typeof window !== "undefined" && window.addEventListener) {
  window.addEventListener("storage", (event) => {
    if (event.key === TAB_KEY && lockRecord()?.tabId !== tabId) {
      ownsTimer = false;
      timerControls();
      $("timer-status").textContent =
        "Khóa timer đã chuyển sang tab khác. Tab này đã dừng ghi; dùng tab đang giữ khóa.";
    }
  });
  const release = () => {
    if (lockRecord()?.tabId === tabId) localStorage.removeItem(TAB_KEY);
    ownsTimer = false;
    timerControls();
  };
  window.addEventListener("pagehide", release);
  window.addEventListener("beforeunload", release);
}
