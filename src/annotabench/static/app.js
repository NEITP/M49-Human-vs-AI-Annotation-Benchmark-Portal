// Dashboard tổng hợp KPI của ba workflow, biểu đồ, lớp phủ nhãn và timer theo block.
const $ = (id) => document.getElementById(id);
const labels = {
  manual: "Manual",
  ai_prelabel: "AI-prelabel",
  ai_assisted: "AI-assisted",
};
const names = ["car", "truck", "bus", "pedestrian"];
let current = null;
let imageRequest = 0;
let runRequest = 0;
let runImages = [], orderedImages = [];
const valid = (value) => typeof value === "number" && Number.isFinite(value);
const currency = (r) => r?.currency || current?.resources?.currency || current?.provenance?.config?.currency;
const number = (value, digits = 3) =>
  value === null || value === undefined || !Number.isFinite(Number(value))
    ? "N/A"
    : Number(value).toFixed(digits);
const minutes = (value) => (value == null ? null : value / 60);
const workflowLabel = (key) => labels[key] ?? key ?? "N/A";
// Xuất CSV có BOM UTF-8 và CRLF; escape dấu nháy để bảng tính đọc đúng tiếng Việt và giá trị nhiều dòng.
function buildSummaryCsv(runData, classFilter) {
  const header =
    "run_id,data_kind,class_filter,workflow,precision,recall,f1,matched_iou,map_50_95,human_minutes,inference_seconds,human_seconds_per_image,human_seconds_per_box,cost";
  const escape = (value) =>
    '"' + String(value ?? "N/A").replaceAll('"', '""') + '"';
  const rows = Object.keys(labels).map((workflow) => {
    const m = runData?.metrics?.[workflow] ?? {};
    const q =
      (classFilter === "overall" ? m.overall : m.per_class?.[classFilter]) ??
      {};
    const r = m.resources ?? {};
    return [
      runData?.run_id,
      runData?.data_kind,
      classFilter,
      workflow,
      q.precision,
      q.recall,
      q.f1,
      q.matched_iou,
      m.coco_ap?.map_50_95,
      minutes(r.human_active_seconds),
      r.inference_seconds,
      r.human_seconds_per_image,
      r.human_seconds_per_box,
      r.cost,
    ]
      .map(escape)
      .join(",");
  });
  return "\ufeff" + [header, ...rows].join("\r\n") + "\r\n";
}
// Lớp phủ TP/FP/FN ghép tham lam cùng lớp theo IoU giảm dần; chỉ phục vụ viewer, không thay evaluator.
function classifyBoxes(gtBoxes, predBoxes, threshold = 0.5) {
  const iou = (a, b) => {
    const [ax, ay, aw, ah] = a.bbox;
    const [bx, by, bw, bh] = b.bbox;
    const intersection =
      Math.max(0, Math.min(ax + aw, bx + bw) - Math.max(ax, bx)) *
      Math.max(0, Math.min(ay + ah, by + bh) - Math.max(ay, by));
    const union =
      Math.max(0, aw) * Math.max(0, ah) +
      Math.max(0, bw) * Math.max(0, bh) -
      intersection;
    return union > 0 ? intersection / union : 0;
  };
  const pairs = [];
  gtBoxes.forEach((gt, g) =>
    predBoxes.forEach((pred, p) => {
      if (gt.category_id !== pred.category_id) return;
      const overlap = iou(gt, pred);
      if (overlap >= threshold) pairs.push({ g, p, overlap });
    }),
  );
  pairs.sort((a, b) => b.overlap - a.overlap || a.g - b.g || a.p - b.p);
  const matchedGt = new Set(),
    matchedPred = new Set();
  for (const { g, p } of pairs) {
    if (matchedGt.has(g) || matchedPred.has(p)) continue;
    matchedGt.add(g);
    matchedPred.add(p);
  }
  return {
    tp: predBoxes.filter((_, p) => matchedPred.has(p)),
    fp: predBoxes.filter((_, p) => !matchedPred.has(p)),
    fn: gtBoxes.filter((_, g) => !matchedGt.has(g)),
  };
}
// Dựng thanh biểu đồ bằng node DOM, giới hạn chiều rộng hiển thị theo tỷ lệ hợp lệ.
function addBar(body, labelText, fraction, valueText) {
  const row = document.createElement("div");
  row.className = "bar-row";
  const label = document.createElement("span");
  label.textContent = labelText;
  const track = document.createElement("div");
  track.className = "bar";
  const fill = document.createElement("span");
  fill.style.width = `${Number.isFinite(fraction) ? Math.max(0, Math.min(1, fraction)) * 100 : 0}%`;
  track.append(fill);
  const value = document.createElement("span");
  value.textContent = valueText;
  row.append(label, track, value);
  body.append(row);
}
// Tách chỉ số seed CVAT khỏi AP ngưỡng thấp; hiển thị thời gian và các loại chỉnh sửa với mẫu số riêng.
const workflowColors = { manual: "#2563eb", ai_prelabel: "#d97706", ai_assisted: "#0d9488" };
const svgEl = (tag, attrs, text) => {
  const node = typeof document.createElementNS === "function"
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute?.(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
};

function renderClassChart() {
  const chart = $("class-chart");
  const svg = svgEl("svg", {viewBox: "0 0 420 198", role: "img", "aria-label": "F1@.50 theo lớp và workflow"});
  for (const tick of [0, 0.25, 0.5, 0.75, 1]) {
    const y = 135 - tick * 120;
    svg.append(svgEl("line", {x1: 35, x2: 414, y1: y, y2: y, stroke: "#e2e8f0"}),
      svgEl("text", {x: 30, y: y + 4, "text-anchor": "end"}, tick.toFixed(tick === 0.25 || tick === 0.75 ? 2 : 1)));
  }
  let hasData = false;
  names.forEach((name, group) => {
    const center = 82 + group * 93;
    svg.append(svgEl("text", {x: center, y: 154, "text-anchor": "middle"}, name));
    Object.keys(labels).forEach((workflow, column) => {
      const f1 = current.metrics?.[workflow]?.per_class?.[name]?.f1;
      if (!valid(f1)) return;
      hasData = true;
      const height = f1 * 120;
      const bar = svgEl("rect", {x: center - 29 + column * 21, y: 135 - height,
        width: 17, height: Math.max(1, height), rx: 2, fill: workflowColors[workflow]});
      bar.append(svgEl("title", {}, `${name} · ${labels[workflow]} · F1 ${number(f1)}`));
      svg.append(bar);
    });
  });
  if (!hasData) {
    chart.textContent = "Chưa có dữ liệu theo lớp để vẽ biểu đồ.";
    return;
  }
  Object.keys(labels).forEach((workflow, i) => {
    const x = 40 + i * 126;
    svg.append(svgEl("circle", {cx: x, cy: 181, r: 4, fill: workflowColors[workflow]}),
      svgEl("text", {x: x + 10, y: 185}, labels[workflow]));
  });
  chart.replaceChildren(svg);
}

function measuredDelta() {
  const manual = current.metrics?.manual?.overall?.f1;
  const assisted = current.metrics?.ai_assisted?.overall?.f1;
  return valid(manual) && valid(assisted) ? assisted - manual : null;
}

function renderCiChart() {
  const chart = $("ci-chart");
  const ci = current.paired_bootstrap?.percentile_95;
  if (!Array.isArray(ci) || ci.length !== 2 || !ci.every(valid) || ci[0] > ci[1]) {
    chart.textContent = "Chưa có khoảng tin cậy bootstrap.";
    return;
  }
  const [low, high] = ci;
  const delta = measuredDelta();
  const bound = Math.max(Math.abs(low), Math.abs(high), Math.abs(delta)) || 1;
  const x = value => 210 + 174 * value / bound;
  const svg = svgEl("svg", {viewBox: "0 0 420 112", role: "img", "aria-label": "Khoảng tin cậy của chênh lệch F1"});
  svg.append(svgEl("line", {x1: 36, x2: 384, y1: 52, y2: 52, stroke: "#cbd5e1"}),
    svgEl("line", {x1: x(0), x2: x(0), y1: 24, y2: 76, stroke: "#64748b", "stroke-dasharray": "3 3"}),
    svgEl("text", {x: x(0), y: 94, "text-anchor": "middle"}, "0"),
    svgEl("line", {x1: x(low), x2: x(high), y1: 52, y2: 52, stroke: "#0d9488", "stroke-width": 5}));
  [low, high].forEach((end, i) => svg.append(
    svgEl("line", {x1: x(end), x2: x(end), y1: 42, y2: 62, stroke: "#0d9488"}),
    svgEl("text", {x: x(end), y: i ? 77 : 33, "text-anchor": "middle"}, number(end))));
  if (valid(delta)) svg.append(svgEl("circle", {cx: x(delta), cy: 52, r: 6, fill: "#0f4c81"}));
  const caption = document.createElement("p");
  caption.className = "muted";
  const position = low > 0 ? "nằm hoàn toàn trên 0" : high < 0 ? "nằm hoàn toàn dưới 0" : "chứa 0";
  caption.textContent = `ΔF1 đo được: ${number(delta)} · Khoảng tin cậy ${position}.`;
  chart.replaceChildren(svg, caption);
}

function renderSummaryCharts() {
  renderClassChart();
  renderCiChart();
  const operating = current.ai_prelabel_operating?.overall;
  $("operating-summary").textContent = operating
    ? `Snapshot AI seed vào CVAT · cvat_seed_conf ${number(current.provenance?.config?.cvat_seed_conf)} · Precision ${number(operating.precision)} · Recall ${number(operating.recall)} · F1@.50 ${number(operating.f1)} · Matched IoU ${number(operating.matched_iou)}. Chỉ số AI-prelabel trong bảng chính vẫn giữ AP đầy đủ ở ngưỡng thấp.`
    : "Chế độ 1 ngưỡng (AI-prelabel dùng chung một snapshot cho AP và CVAT seed).";
  const times = ["manual", "ai_assisted"].map(
    (w) => current.metrics?.[w]?.resources?.human_active_seconds,
  );
  const timeBars = $("time-bars");
  timeBars.replaceChildren();
  if (times.every((value) => Number.isFinite(value) && value > 0)) {
    ["manual", "ai_assisted"].forEach((w, i) =>
      addBar(
        timeBars,
        labels[w],
        times[i] / Math.max(...times),
        `${number(minutes(times[i]))} phút`,
      ),
    );
  } else timeBars.textContent = "Chưa có dữ liệu thời gian đo để vẽ biểu đồ.";
  const correctionBars = $("correction-bars");
  correctionBars.replaceChildren();
  const c = current.correction ?? {};
  if (c.initial_boxes > 0) {
    for (const [label, count, denominator] of [
      ["Xóa", c.deleted, c.initial_boxes],
      ["Đổi lớp", c.class_changed, c.initial_boxes],
      ["Sửa hộp", c.geometry_changed, c.initial_boxes],
      ["Thêm", c.added, c.final_boxes],
    ]) {
      const ratio =
        count == null || !(denominator > 0) ? null : count / denominator;
      addBar(
        correctionBars,
        label,
        ratio,
        ratio == null ? "N/A" : `${number(ratio * 100, 1)}%`,
      );
    }
  } else
    correctionBars.textContent =
      "Không có hộp AI ban đầu để vẽ phân bố chỉnh sửa.";
}
// Tính F1 và matched IoU theo ảnh từ TP/FP/FN và tổng IoU đã ghi trong run.
function renderImageMetrics(id, workflow, target = "image-metrics") {
  const q = current?.metrics?.[workflow]?.per_image?.find(
    (item) => String(item.image_id) === String(id),
  );
  const denominator =
    q && q.tp != null && q.fp != null && q.fn != null
      ? 2 * q.tp + q.fp + q.fn
      : null;
  const f1 = denominator > 0 ? (2 * q.tp) / denominator : null;
  const matchedIou = q?.tp > 0 && q.iou_sum != null ? q.iou_sum / q.tp : null;
  $(target).textContent =
    `TP ${number(q?.tp, 0)} · FP ${number(q?.fp, 0)} · FN ${number(q?.fn, 0)} · F1 ${number(f1)} · Matched IoU ${number(matchedIou)}`;
}
// Gán textContent cho từng ô để dữ liệu được hiển thị an toàn như văn bản.
function tableRow(body, values) {
  const row = document.createElement("tr");
  for (const value of values) {
    const cell = document.createElement("td");
    cell.textContent = value ?? "N/A";
    row.append(cell);
  }
  body.append(row);
  return row;
}
function renderKpis() {
  const manual = current.metrics?.manual ?? {}, assisted = current.metrics?.ai_assisted ?? {};
  const m = manual.resources ?? {}, a = assisted.resources ?? {};
  const signed = value => valid(value) ? (value >= 0 ? "+" : "") + number(value) : "N/A";
  const delta = measuredDelta();
  const ci = current.paired_bootstrap?.percentile_95;
  const speed = m.human_active_seconds > 0 && a.human_active_seconds > 0
    ? number(m.human_active_seconds / a.human_active_seconds, 2) + "×" : "N/A";
  const perImage = r => valid(r.human_seconds_per_image) ? r.human_seconds_per_image
    : valid(r.human_active_seconds) && r.image_count > 0 ? r.human_active_seconds / r.image_count : null;
  const saving = valid(perImage(m)) && valid(perImage(a)) ? (perImage(m) - perImage(a)) / 60 : null;
  const cost = r => valid(r.cost) && r.image_count > 0
    ? `${number(r.cost / r.image_count)} ${currency(r) || ""}`.trim() : "N/A";
  const c = current.correction ?? {};
  const cards = [
    ["ΔF1 (AI-assisted − Manual)", signed(delta), `CI 95% ${Array.isArray(ci) && ci.length === 2 ? ci.map(signed).join(" … ") : "N/A"}`, delta],
    ["Speedup", speed, `Tiết kiệm ${number(saving)} phút/ảnh`, saving],
    ["Chi phí / ảnh", `Manual ${cost(m)}`, `AI-assisted ${cost(a)}`],
    ["Correction & Addition Rate", `${number(c.correction_rate)} / ${number(c.addition_rate)}`, "Chỉnh sửa / hộp AI ban đầu · Thêm / hộp cuối"],
  ];
  $("kpi-cards").replaceChildren();
  for (const [title, value, detail, change] of cards) {
    const card = document.createElement("article");
    for (const [tag, text] of [["h3", title], ["strong", value], ["p", detail]]) {
      const node = document.createElement(tag); node.textContent = text;
      if (tag === "p") node.className = change > 0 ? "kpi-pos" : change < 0 ? "kpi-neg" : "kpi-neutral";
      card.append(node);
    }
    $("kpi-cards").append(card);
  }
}
// Tạo hàng thông báo chiếm đủ cột khi bảng không có dữ liệu.
function emptyTable(body, columns, message) {
  const row = document.createElement("tr");
  const cell = document.createElement("td");
  cell.colSpan = columns;
  cell.textContent = message;
  row.append(cell);
  body.append(row);
}
// Speedup là active time Manual chia AI-assisted; giữ riêng active và wall time trong bảng chi tiết.
function renderTiming() {
  const manual = current.metrics?.manual?.resources ?? {};
  const assisted = current.metrics?.ai_assisted?.resources ?? {};
  if (manual.human_active_seconds > 0 && assisted.human_active_seconds > 0) {
    const delta =
      manual.human_seconds_per_image == null ||
      assisted.human_seconds_per_image == null
        ? null
        : (manual.human_seconds_per_image - assisted.human_seconds_per_image) /
          60;
    $("speed-summary").textContent =
      `Speedup Manual / AI-assisted: ${number(manual.human_active_seconds / assisted.human_active_seconds, 2)}× · Chênh lệch Manual − AI-assisted: ${number(delta)} phút/ảnh (công người).`;
  } else {
    $("speed-summary").textContent =
      "Chưa đủ dữ liệu timing để tính speedup (N/A)";
  }
  const message = "Chưa có dữ liệu phân rã thời gian theo annotator/block.";
  const annotators = $("annotator-timing-body");
  const blocks = $("block-timing-body");
  annotators.replaceChildren();
  blocks.replaceChildren();
  for (const [annotator, workflows] of Object.entries(
    current.timing_breakdown?.by_annotator ?? {},
  ).sort(([a], [b]) => a.localeCompare(b))) {
    for (const [workflow, item] of Object.entries(workflows ?? {}).sort(
      ([a], [b]) => a.localeCompare(b),
    )) {
      tableRow(annotators, [
        annotator,
        workflowLabel(workflow),
        number(minutes(item?.active_seconds)),
        number(minutes(item?.wall_seconds)),
        number(item?.sessions, 0),
        item?.blocks?.join(", ") ?? "N/A",
      ]);
    }
  }
  for (const [block, item] of Object.entries(
    current.timing_breakdown?.by_block ?? {},
  ).sort(([a], [b]) => a.localeCompare(b))) {
    tableRow(blocks, [
      block,
      item?.annotator,
      workflowLabel(item?.workflow),
      number(minutes(item?.active_seconds)),
      number(minutes(item?.wall_seconds)),
      number(item?.sessions, 0),
    ]);
  }
  if (!annotators.children.length) emptyTable(annotators, 6, message);
  if (!blocks.children.length) emptyTable(blocks, 6, message);
}
// Hiển thị các nhóm điều kiện ánh sáng có trong run theo từng workflow.
function renderTimeofday() {
  const body = $("timeofday-body");
  body.replaceChildren();
  const buckets = [
    ...new Set(
      Object.values(current.metrics ?? {}).flatMap((m) =>
        Object.keys(m.by_timeofday ?? {}),
      ),
    ),
  ].sort();
  for (const bucket of buckets) {
    for (const workflow of Object.keys(labels)) {
      const q = current.metrics?.[workflow]?.by_timeofday?.[bucket] ?? {};
      tableRow(body, [
        bucket,
        labels[workflow],
        number(q.images, 0),
        number(q.precision),
        number(q.recall),
        number(q.f1),
        number(q.matched_iou),
      ]);
    }
  }
  if (!buckets.length) emptyTable(body, 7, "Không có phân nhóm timeofday.");
}
// Đọc JSON từ API; chuyển HTTP lỗi thành ngoại lệ để giao diện báo trạng thái.
async function json(url) {
  const r = await fetch(url);
  if (!r.ok) throw new Error(`HTTP ${r.status}`);
  return r.json();
}
// Tải tệp từ Blob và thu hồi URL tạm sau khi bắt đầu tải.
function save(filename, text, type = "application/json") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
// Cập nhật bảng KPI, F1, correction và biểu đồ theo run cùng bộ lọc lớp; dữ liệu thiếu giữ N/A.
function render() {
  if (!current) return;
  renderKpis();
  const metricRows = [];
  $("metrics").replaceChildren();
  $("bars").replaceChildren();
  for (const [key, m] of Object.entries(current.metrics ?? {})) {
    const q =
      ($("class").value === "overall"
        ? m.overall
        : m.per_class?.[$("class").value]) ?? {};
    const r = m.resources ?? {};
    const values = [
      q.precision,
      q.recall,
      q.f1,
      q.matched_iou,
      m.coco_ap?.map_50_95,
      minutes(r.human_active_seconds),
      r.inference_seconds,
      r.cost,
      r.human_seconds_per_image,
      r.human_seconds_per_box,
    ];
    const display = values.map((v) => number(v));
    if (key === "ai_prelabel" && !r.human_active_seconds) display[5] = "—";
    if (valid(r.cost) && currency(r)) display[7] += ` ${currency(r)}`;
    const metricRow = tableRow($("metrics"), [
      workflowLabel(key),
      ...display,
    ]);
    metricRow.setAttribute?.("data-workflow", key);
    metricRows.push({key, values, row: metricRow});
    const row = document.createElement("div");
    row.className = "bar-row";
    const label = document.createElement("span");
    label.textContent = labels[key];
    const track = document.createElement("div");
    track.className = "bar";
    const fill = document.createElement("span");
    fill.style.width = `${(q.f1 ?? 0) * 100}%`;
    track.append(fill);
    const value = document.createElement("span");
    value.textContent = number(q.f1);
    row.append(label, track, value);
    $("bars").append(row);
  }
  for (const column of [0, 1, 2, 3, 4, 5, 8, 9]) {
    const quality = column < 5;
    const eligible = metricRows.filter(item => valid(item.values[column]) &&
      (quality || (["manual", "ai_assisted"].includes(item.key) && item.values[column] > 0)));
    if (eligible.length < 2) continue;
    const best = (quality ? Math.max : Math.min)(...eligible.map(item => item.values[column]));
    for (const item of eligible) if (item.values[column] === best) item.row.children[column + 1].className = "best-value";
  }
  const c = current.correction ?? {};
  $("correction").textContent =
    `Correction rate ${number(c.correction_rate)} trên ${number(c.initial_boxes, 0)} hộp AI ban đầu · Addition rate ${number(c.addition_rate)} trên ${number(c.final_boxes, 0)} hộp cuối · thêm ${number(c.added, 0)} · xóa ${number(c.deleted, 0)} · đổi lớp ${number(c.class_changed, 0)} · sửa hộp ${number(c.geometry_changed, 0)}. Các nhóm đổi lớp và sửa hộp có thể giao nhau.`;
  $("notes").textContent =
    `CI 95% của chênh lệch F1 assisted − manual ${current.paired_bootstrap?.percentile_95 == null ? "N/A" : JSON.stringify(current.paired_bootstrap.percentile_95)}. Chi phí dùng đơn giá trong cấu hình. Human AP dùng score hằng và có độ nhạy thứ tự đồng điểm.`;
  renderTiming();
  renderTimeofday();
  renderSummaryCharts();
}
$("run").onchange = async () => {
  const request = ++runRequest;
  ++imageRequest;
  frame = null;
  try {
    if (!$("run").value) return;
    const id = $("run").value;
    const [metrics, images] = await Promise.all([json(`/runs/${id}/metrics`), json(`/runs/${id}/images`)]);
    if (request !== runRequest || id !== $("run").value) return;
    current = metrics;
    runImages = images;
    render();
    $("status").textContent =
      current.data_kind === "synthetic_fixture"
        ? "DỮ LIỆU KIỂM THỬ TỔNG HỢP · Chỉ dùng kiểm tra phần mềm"
        : "Dữ liệu thực · Kiểm tra provenance và audit trước khi kết luận";
    updateImageOptions();
    await draw();
  } catch (e) {
    if (request !== runRequest) return;
    $("status").textContent =
      typeof window !== "undefined" && window.m49ErrorMessage
        ? window.m49ErrorMessage(e.message)
        : "Không tải được dữ liệu. Kiểm tra kết nối và thử lại.";
  }
};
$("class").onchange = render;
$("download").onclick = () => {
  if (current)
    save(`benchmark-${current.run_id}.json`, JSON.stringify(current, null, 2));
};
$("download-csv").onclick = () => {
  if (current)
    save(
      "benchmark-" + current.run_id + ".csv",
      buildSummaryCsv(current, $("class").value),
      "text/csv;charset=utf-8",
    );
};
// Vẽ ảnh gốc cùng hộp, bỏ phản hồi cũ khi người dùng đổi ảnh nhanh.
function paintWorkflow(canvas, workflow, data, img) {
  canvas.width = data.image.width;
  canvas.height = data.image.height;
  const ctx = canvas.getContext("2d");
  ctx.drawImage(img, 0, 0);
  ctx.lineWidth = Math.max(2, canvas.width / 450);
  const fontSize = Math.max(14, canvas.width / 70);
  ctx.font = `bold ${fontSize}px Arial`;
  const categoryNames = new Map((data.categories ?? []).map(c => [c.id, c.name]));
  function paint(boxes, color, prefix = "", dash = []) {
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.setLineDash(dash);
    for (const a of boxes) {
      ctx.strokeRect(...a.bbox);
      const text = prefix + (categoryNames.get(a.category_id) ?? names[a.category_id - 1] ?? "N/A");
      const x = a.bbox[0], y = Math.max(fontSize + 4, a.bbox[1] - 5);
      if (typeof ctx.measureText === "function" && typeof ctx.fillRect === "function") {
        ctx.fillStyle = color;
        ctx.fillRect(x, y - fontSize - 3, ctx.measureText(text).width + 8, fontSize + 7);
      }
      ctx.fillStyle = "#ffffff";
      ctx.fillText(text, x + 4, y);
    }
    ctx.setLineDash([]);
  }
  const gtBoxes = data.annotations?.reference ?? [],
    predBoxes = data.annotations?.[workflow] ?? [];
  if ($("error-mode").checked) {
    const boxes = classifyBoxes(gtBoxes, predBoxes);
    if ($("filter-tp").checked) paint(boxes.tp, "#16a34a", "TP ");
    if ($("filter-fp").checked) paint(boxes.fp, "#dc2626", "FP ", [10, 4, 2, 4]);
    if ($("filter-fn").checked) paint(boxes.fn, "#d97706", "FN ", [6, 4]);
  } else {
    if ($("gt").checked) paint(gtBoxes, "#29dc83");
    paint(predBoxes, "#44aaff");
  }
}

let frame = null;
let comparisonChosen = false;

async function draw() {
  const request = ++imageRequest;
  $("gt").disabled = $("error-mode").checked;
  for (const kind of ["tp", "fp", "fn"]) $("filter-" + kind).disabled = !$("error-mode").checked;
  const comparing = $("compare-mode").checked;
  $("compare-pane").hidden = !comparing;
  $("canvas-grid").className = comparing ? "canvas-grid comparing" : "canvas-grid";
  $("compare-workflow").disabled = !comparing;
  if (!comparisonChosen) $("compare-workflow").value = $("workflow").value === "ai_assisted" ? "manual" : "ai_assisted";
  const comparison = $("compare-workflow").value;
  $("primary-canvas-title").textContent = workflowLabel($("workflow").value);
  $("compare-canvas-title").textContent = workflowLabel(comparison);
  updateImageNavigation();
  const run = $("run").value,
    id = $("image").value,
    workflow = $("workflow").value;
  renderImageMetrics(id, workflow);
  if (comparing) renderImageMetrics(id, comparison, "image-metrics-compare");
  if (!current || !id) return;
  try {
    const fresh = !frame || frame.id !== id || frame.run !== run;
    if (fresh) {
      const img = new Image();
      img.src = `/runs/${run}/images/${id}/file`;
      frame = {run, id, img, loaded: Promise.all([json(`/runs/${run}/images/${id}`), img.decode()])};
    }
    const {img, loaded} = frame;
    const [data] = await loaded;
    if (request !== imageRequest) return;
    paintWorkflow($("canvas"), workflow, data, img);
    if (comparing) paintWorkflow($("canvas-compare"), comparison, data, img);
    $("image-status").textContent =
      `${data.image.width} × ${data.image.height} px`;
    const next = orderedImages[orderedImages.findIndex(im => String(im.id) === String(id)) + 1];
    if (fresh && next && typeof Image === "function") new Image().src = `/runs/${run}/images/${next.id}/file`;
  } catch (e) {
    if (request !== imageRequest) return;
    frame = null;
    for (const canvas of comparing ? [$("canvas"), $("canvas-compare")] : [$("canvas")]) {
      canvas.width = 640;
      canvas.height = 120;
      canvas.getContext("2d").clearRect(0, 0, 640, 120);
    }
    $("image-status").textContent =
      "Ảnh chưa có trên máy chủ. Cấu hình ANNOTABENCH_IMAGES để xem lớp phủ.";
  }
}
function imageQuality(id) {
  const q = current?.metrics?.[$("workflow").value]?.per_image?.find(item => String(item.image_id) === String(id));
  const denominator = q && [q.tp, q.fp, q.fn].every(valid) ? 2 * q.tp + q.fp + q.fn : 0;
  return {q, f1: denominator > 0 ? 2 * q.tp / denominator : null};
}
function updateImageOptions() {
  const selected = $("image").value;
  const scores = new Map(runImages.map(im => [im.id, imageQuality(im.id)]));
  const mode = $("image-sort").value;
  orderedImages = [...runImages];
  if (mode !== "default") orderedImages.sort((a, b) => {
    const score = im => mode === "f1_asc" ? scores.get(im.id).f1 : scores.get(im.id).q?.[mode === "fn_desc" ? "fn" : "fp"];
    const x = score(a), y = score(b);
    if (!valid(x)) return valid(y) ? 1 : 0;
    if (!valid(y)) return -1;
    return mode === "f1_asc" ? x - y : y - x;
  });
  $("image").replaceChildren();
  $("image-list").replaceChildren();
  for (const im of orderedImages) {
    const option = document.createElement("option"), {q, f1} = scores.get(im.id);
    option.value = String(im.id);
    option.textContent = im.file_name + (q ? ` · F1 ${number(f1)} · FN ${number(q.fn, 0)} · FP ${number(q.fp, 0)}` : "");
    $("image").append(option);
    const item = document.createElement("button");
    item.type = "button";
    item.value = option.value;
    const filename = document.createElement("strong");
    filename.textContent = im.file_name;
    item.append(filename);
    for (const [label, value] of [["F1", number(f1)], ["FN", number(q?.fn, 0)], ["FP", number(q?.fp, 0)]]) {
      const pill = document.createElement("span");
      pill.className = "metric-pill";
      pill.textContent = label + " " + value;
      item.append(pill);
    }
    item.onclick = () => {
      $("image").value = item.value;
      return draw();
    };
    $("image-list").append(item);
  }
  $("image").value = orderedImages.some(im => String(im.id) === selected) ? selected : String(orderedImages[0]?.id ?? "");
  updateImageNavigation();
}
function updateImageNavigation() {
  const index = orderedImages.findIndex(im => String(im.id) === $("image").value);
  for (const item of $("image-list").children) {
    const active = item.value === $("image").value;
    item.className = active ? "image-item active" : "image-item";
    item.setAttribute?.("aria-current", String(active));
  }
  $("image-counter").textContent = `${index + 1} / ${orderedImages.length}`;
  $("prev-image").disabled = index <= 0;
  $("next-image").disabled = index < 0 || index >= orderedImages.length - 1;
}
function moveImage(delta) {
  const index = orderedImages.findIndex(im => String(im.id) === $("image").value), next = orderedImages[index + delta];
  if (index >= 0 && next) { $("image").value = String(next.id); return draw(); }
}
$("prev-image").onclick = () => moveImage(-1);
$("next-image").onclick = () => moveImage(1);
document.onkeydown = event => {
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName?.toUpperCase())) return;
  if (["ArrowLeft", "ArrowRight"].includes(event.key)) { event.preventDefault(); moveImage(event.key === "ArrowLeft" ? -1 : 1); }
};
for (const id of ["workflow", "image-sort"]) $(id).onchange = () => { updateImageOptions(); return draw(); };
$("image").onchange = () => {
  frame = null;
  return draw();
};
$("compare-workflow").onchange = () => {
  comparisonChosen = true;
  return draw();
};
for (const id of ["gt", "error-mode", "filter-tp", "filter-fp", "filter-fn", "compare-mode"])
  $(id).onchange = draw;
json("/runs")
  .then((runs) => {
    for (const r of runs) {
      const option = document.createElement("option");
      option.value = r.run_id;
      option.textContent = `${r.data_kind} · ${r.run_id.slice(0, 12)}`;
      $("run").append(option);
    }
    $("status").textContent = runs.length
      ? "Chọn run để xem kết quả."
      : "Chưa có benchmark. Chạy lệnh evaluate hoặc fixture kiểm thử theo README.";
  })
  .catch(
    (e) =>
      ($("status").textContent =
        typeof window !== "undefined" && window.m49ErrorMessage
          ? window.m49ErrorMessage(e.message)
          : "Không tải được dữ liệu. Kiểm tra kết nối và thử lại."),
  );
