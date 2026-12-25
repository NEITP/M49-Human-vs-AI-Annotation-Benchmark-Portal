// Dashboard tổng hợp KPI của ba workflow, biểu đồ, phân rã timing và lớp phủ nhãn.
const $ = (id) => document.getElementById(id);
const labels = {
  manual: "Manual",
  ai_prelabel: "AI-prelabel",
  ai_assisted: "AI-assisted",
};
const names = ["car", "heavy_vehicle", "pedestrian", "two_wheeler", "traffic_light"];
let current = null;
let imageRequest = 0;
let runRequest = 0;
let compareRequest = 0;
let runImages = [], orderedImages = [];
let runsList = [];
let currentDiagnostics = null;
let currentVerify = null;
let canvasZoom = 100;
function setActiveTab(tab) {
  const sections = {dashboard: "comparison", inspector: "viewer", cost: "roi-section"};
  if (!sections[tab]) tab = "dashboard";
  for (const [key, id] of Object.entries(sections)) {
    const section = $(id);
    if (section) {
      section.hidden = key !== tab;
      section.classList?.toggle?.("tab-stage", key === tab);
    }
    $("tab-btn-" + key)?.setAttribute?.("aria-selected", String(key === tab));
  }
}
const valid = (value) => typeof value === "number" && Number.isFinite(value);
const currency = (r) => r?.currency || current?.resources?.currency || current?.provenance?.config?.currency;
const number = (value, digits = 3) =>
  value === null || value === undefined || !Number.isFinite(Number(value))
    ? "N/A"
    : Number(value).toFixed(digits);
const barVal = (fraction) => {
  const p = fraction * 100;
  return p >= 99.95 ? "100" : p <= 0.05 ? "0" : number(p, 1);
};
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
// Chỉ số cặp do chính evaluator ghép trên hai mảng annotation của ảnh.
function classifyBoxes(gtBoxes, predBoxes, pairs) {
  if (!Array.isArray(pairs)) throw Error("Missing evaluator matches");
  const matchedGt = new Set(pairs.map(([g]) => g));
  const matchedPred = new Set(pairs.map(([, p]) => p));
  return {
    tp: predBoxes.filter((_, p) => matchedPred.has(p)),
    fp: predBoxes.filter((_, p) => !matchedPred.has(p)),
    fn: gtBoxes.filter((_, g) => !matchedGt.has(g)),
  };
}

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
const workflowColors = { manual: "var(--color-series-1)", ai_prelabel: "var(--color-series-2)", ai_assisted: "var(--color-series-3)" };
const svgEl = (tag, attrs, text) => {
  const node = typeof document.createElementNS === "function"
    ? document.createElementNS("http://www.w3.org/2000/svg", tag)
    : document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) node.setAttribute?.(key, value);
  if (text !== undefined) node.textContent = text;
  return node;
};

// Keep SVG marks directly under the SVG so accessible descriptions remain inspectable.
function chartLegend() {
  const legend = document.createElement("div"); legend.className = "legend-row";
  for (const workflow of Object.keys(labels)) {
    const item=document.createElement("span"), dot=document.createElement("i");
    dot.style.background=workflowColors[workflow]; const text=document.createElement("span"); text.textContent=labels[workflow];
    item.append(dot,text); legend.append(item);
  }
  return legend;
}
function qualityAxes(svg, bottom, height, right) {
  for (const tick of [0,.25,.5,.75,1]) {
    const y=bottom-tick*height;
    svg.append(svgEl("line",{x1:44,x2:right,y1:y,y2:y,stroke:"var(--color-rule)",class:"gridline"}),svgEl("text",{x:37,y:y+4,"text-anchor":"end"},`${tick*100}%`));
  }
  svg.append(svgEl("line",{x1:44,x2:44,y1:bottom-height,y2:bottom,stroke:"var(--color-rule-2)",class:"axis"}),svgEl("line",{x1:44,x2:right,y1:bottom,y2:bottom,stroke:"var(--color-rule-2)",class:"axis"}));
}
function renderClassChart() {
  const chart=$("class-chart"),svg=svgEl("svg",{viewBox:"0 0 660 260",role:"img","aria-label":"F1@.50 theo lớp và workflow"});
  qualityAxes(svg,210,180,648); let hasData=false;
  names.forEach((name,group)=>{
    const center=108+group*118;
    svg.append(svgEl("text",{x:center,y:235,"text-anchor":"middle"},name));
    Object.keys(labels).forEach((workflow,column)=>{
      const f1=current.metrics?.[workflow]?.per_class?.[name]?.f1;if(!valid(f1))return;hasData=true;
      const x=center-38+column*28,y=210-f1*180;
      const bar=svgEl("rect",{x,y,width:20,height:Math.max(1,f1*180),rx:2,fill:workflowColors[workflow],class:"svg-bar"});
      bar.append(svgEl("title",{},`${name} · ${labels[workflow]} · F1 ${number(f1)}`));
      svg.append(bar,svgEl("text",{x:x+10,y:y-6,"text-anchor":"middle",class:"svg-val"},barVal(f1)));
    });
  });
  if(!hasData){chart.textContent="Chưa có dữ liệu theo lớp để vẽ biểu đồ.";return;}
  chart.replaceChildren(svg,chartLegend());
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
  svg.append(svgEl("line", {x1: 36, x2: 384, y1: 52, y2: 52, stroke: "var(--color-rule-2)"}),
    svgEl("line", {x1: x(0), x2: x(0), y1: 24, y2: 76, stroke: "var(--color-muted)", "stroke-dasharray": "3 3"}),
    svgEl("text", {x: x(0), y: 94, "text-anchor": "middle"}, "0"),
    svgEl("line", {x1: x(low), x2: x(high), y1: 52, y2: 52, stroke: "var(--color-accent)", "stroke-width": 5}));
  [low, high].forEach((end, i) => svg.append(
    svgEl("line", {x1: x(end), x2: x(end), y1: 42, y2: 62, stroke: "var(--color-accent)"}),
    svgEl("text", {x: x(end), y: i ? 77 : 33, "text-anchor": "middle"}, number(end))));
  if (valid(delta)) svg.append(svgEl("circle", {cx: x(delta), cy: 52, r: 6, fill: "var(--color-ink)"}));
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
  for (const [index, value] of values.entries()) {
    const cell = document.createElement("td");
    cell.textContent = value ?? "N/A";
    if(index>0) cell.className="num-col";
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
    const card = document.createElement("article"); card.className="stat-cell";
    for (const [tag, text] of [["h3", title], ["strong", value], ["p", detail]]) {
      const node = document.createElement(tag); node.textContent = text;
      node.className = tag === "h3" ? "stat-label" : tag === "strong" ? "stat-figure" + (change > 0 ? " stat-figure--accent" : "") : "stat-sub";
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
  // Older imports copied active time into the wall column. Preserve the raw run.
  const legacyImport = current.provenance?.config?.timing_source?.includes("imported from main m49_portal.db");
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
        legacyImport ? "N/A" : number(minutes(item?.wall_seconds)),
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
      legacyImport ? "N/A" : number(minutes(item?.wall_seconds)),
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

const strata = ["day_clear", "night_clear", "adverse_weather", "dense_occluded"];
const actionDefs = [["accepted","Gi\u1eef nguy\u00ean","#16a34a"],["resized","K\u00e9o kh\u00edt","#2563eb"],["relabeled","\u0110\u1ed5i nh\u00e3n","#d97706"],["added","V\u1ebd th\u00eam","#7c3aed"],["deleted","X\u00f3a th\u1eeba","#dc2626"]];
function renderResearch() {
  const root=$("research-strip"); if(!root) return; root.replaceChildren();
  const anch=current.anchoring_bias?.index;
  const iaa=current.inter_annotator_agreement;
  const overlap=iaa?.overlap_images ?? iaa?.images ?? 0;
  const cards=[
    ["Anchoring Bias Index",valid(anch)?`${anch>=0?"+":""}${Number(anch).toFixed(3)}`:"N/A","T\u1ec9 l\u1ec7 box l\u1ecfng Manual so v\u1edbi AI-assisted."],
    ["IAA (Th\u1ecfa thu\u1eadn ng\u01b0\u1eddi g\u00e1n nh\u00e3n)",iaa?.status==="measured"&&Number.isFinite(iaa.mean_iou)?`${number(iaa.mean_iou)} \u00b7 ${overlap} \u1ea3nh ch\u1ed3ng l\u1eadp`:"Ch\u01b0a \u0111o (0 \u1ea3nh chung)","Ch\u1ec9 hi\u1ec3n th\u1ecb khi ph\u00e9p \u0111o \u0111\u01b0\u1ee3c ghi nh\u1eadn."],
    ["N\u0103ng su\u1ea5t x\u1eed l\u00fd",["manual","ai_assisted"].map(w=>{const m=current.metrics?.[w]||{};const r=m.resources||{};const n=r.throughput_boxes_per_hour ?? (r.human_active_seconds>0 ? r.submitted_boxes/r.human_active_seconds*3600 : null);return `${labels[w]} ${valid(n)?number(n,1):"N/A"} h\u1ed9p/gi\u1edd`;}).join(" \u00b7 "),"T\u00ednh t\u1eeb timing v\u00e0 s\u1ed1 h\u1ed9p \u0111\u00e3 g\u1eedi."],
  ];
  for(const [title,value,note] of cards){const a=document.createElement("article"),h=document.createElement("h3"),strong=document.createElement("strong"),p=document.createElement("p");a.className="stat-cell";h.className="stat-label";strong.className="stat-figure";p.className="stat-sub";h.textContent=title;strong.textContent=value;p.textContent=note;a.append(h,strong,p);root.append(a);}
}
function renderStrata(){
 const chart=$("stratum-chart"),body=$("stratum-body"),bars=$("action-stacked-bars"); if(!chart||!body||!bars)return;
 body.replaceChildren(); const found=new Set(); for(const wf of Object.keys(labels)) for(const [key,q] of Object.entries(current.metrics?.[wf]?.by_stratum||{})) found.add(key);
 if(!found.size){chart.textContent="Ch\u01b0a c\u00f3 d\u1eef li\u1ec7u ph\u00e2n t\u1ea7ng stratum.";} else {
  const svg=svgEl("svg",{viewBox:"0 0 660 260",role:"img","aria-label":"F1 theo tầng"});
  qualityAxes(svg,210,180,648);
  const titles=["Daytime Clear","Nighttime Glare","Adverse Weather","Dense Occluded"];
  strata.forEach((st,i)=>{
    const center=120+i*150;svg.append(svgEl("text",{x:center,y:237,"text-anchor":"middle"},titles[i]));
    Object.keys(labels).forEach((wf,w)=>{
      const q=current.metrics?.[wf]?.by_stratum?.[st];if(!q)return;const f=q.f1??q.overall?.f1;if(!valid(f))return;
      const x=center-41+w*30,y=210-f*180;
      const bar=svgEl("rect",{x,y,width:22,height:Math.max(1,f*180),fill:workflowColors[wf],class:"svg-bar"});bar.append(svgEl("title",{},`${titles[i]} · ${labels[wf]} · F1 ${number(f)}`));
      svg.append(bar,svgEl("text",{x:x+11,y:y-6,"text-anchor":"middle",class:"svg-val"},barVal(f)));
      const row=tableRow(body,[st,labels[wf],number(q.images,0),number(q.precision??q.overall?.precision),number(q.recall??q.overall?.recall),number(f),number(q.matched_iou??q.overall?.matched_iou)]);
      if(wf==="ai_assisted")row.className="row-accent";
    });
  });chart.replaceChildren(svg,chartLegend());
 }
 const totals=current.correction?.actions, by=current.correction?.by_stratum;
 bars.replaceChildren(); if(!totals){bars.textContent="Ch\u01b0a c\u00f3 d\u1eef li\u1ec7u 5 h\u00e0nh \u0111\u1ed9ng ch\u1ec9nh s\u1eeda.";return;}
 const entries=[["T\u1ed5ng h\u1ee3p",totals],...Object.entries(by||{})];
 for(const [name,counts] of entries){const row=document.createElement("div"),label=document.createElement("strong"),track=document.createElement("div");label.textContent=name;row.className="stacked-row";track.className="stacked-track";const sum=actionDefs.reduce((n,[k])=>n+(Number(counts?.[k])||0),0);for(const [key,title,color] of actionDefs){const seg=document.createElement("span"),count=Number(counts?.[key])||0;seg.className="stacked-seg";seg.style.width=`${sum?count/sum*100:0}%`;seg.style.background=color;seg.setAttribute("aria-label",`${title}: ${count}`);seg.setAttribute("title",`${title}: ${count} (${sum?number(count/sum*100,1):0}%)`);track.append(seg);}row.append(label,track);bars.append(row);}
 const legend=document.createElement("div");legend.className="action-legend legend-row";for(const [key,title,color] of actionDefs){const item=document.createElement("span"),dot=document.createElement("i"),caption=document.createElement("span");dot.style.background=color;caption.textContent=`${title} (${key})`;item.append(dot,caption);legend.append(item);}bars.append(legend);
}
function renderRoiSimulator(){
 const status=$("roi-status"),summary=$("roi-summary"),chart=$("roi-chart");if(!status||!summary||!chart)return;if(!current){status.textContent="Ch\u1ecdn run \u0111\u1ec3 gi\u1ea3 l\u1eadp chi ph\u00ed theo quy m\u00f4.";chart.replaceChildren();summary.replaceChildren();return;}
 for(const [id,val] of [["sim-human-rate","sim-human-rate-val"],["sim-machine-rate","sim-machine-rate-val"],["sim-scale","sim-scale-val"]])if($(id)&&$(val)){const el=$(id);$(val).textContent=Number(el.value).toLocaleString("vi-VN");const pct=(Number(el.value)-Number(el.min))/(Number(el.max)-Number(el.min))*100;const progress=`${Number.isFinite(pct)?Math.max(0,Math.min(100,pct)):0}%`;el.style?.setProperty?.("--range-pct",progress);if(el.style)el.style["--range-pct"]=progress;}
 const mm=current.metrics?.manual||{},aa=current.metrics?.ai_assisted||{},pp=current.metrics?.ai_prelabel||{};
 const manSec=mm.resources?.human_seconds_per_image,aihSec=aa.resources?.human_seconds_per_image,images=pp.resources?.image_count||aa.resources?.image_count||mm.resources?.image_count;
 const inference=images>0&&pp.resources?.inference_seconds>0?pp.resources.inference_seconds/images:null;
 if(!(manSec>0&&aihSec>0)){status.textContent="Ch\u01b0a \u0111\u1ee7 d\u1eef li\u1ec7u th\u1eddi gian \u0111o th\u1ef1c t\u1ebf \u0111\u1ec3 ph\u00f3ng chi\u1ebfu chi ph\u00ed.";chart.replaceChildren();summary.replaceChildren();return;}
 status.textContent="Ph\u00f3ng chi\u1ebfu t\u1eeb th\u1eddi gian \u0111o th\u1ef1c t\u1ebf trong run.";
 const hr=Number($("sim-human-rate").value),mr=Number($("sim-machine-rate").value),scale=Number($("sim-scale").value);
 const secs = {manual: manSec, ai_prelabel: inference, ai_assisted: inference == null ? null : aihSec};
 if (inference == null) status.textContent = "Thiếu thời gian suy luận. Chỉ có thể tính chi phí Manual.";
 const cost = (w, n) => {
   if (secs[w] == null) return null;
   const labor = w === "manual" ? manSec : w === "ai_assisted" ? aihSec : 0;
   return n * (labor * hr + (w === "manual" ? 0 : inference * mr)) / 3600;
 };
 const svg=svgEl("svg",{viewBox:"0 0 720 330",role:"img","aria-label":"Chi phí dự kiến theo quy mô"});
 const scales=[1000,5000,15000,30000,50000,75000,100000];
 const maxCost=Math.max(...Object.keys(labels).map(w=>cost(w,100000)||0))||1;
 const x=n=>72+n/100000*620,y=v=>270-v/maxCost*235;
 const compact=v=>v>=1e6?`${number(v/1e6,1)}tr`:v>=1000?`${number(v/1000,0)}k`:`${number(v,0)}`;
 for(const t of [0,.25,.5,.75,1]){const py=y(maxCost*t);svg.append(svgEl("line",{x1:72,x2:692,y1:py,y2:py,stroke:"var(--color-rule)"}),svgEl("text",{x:62,y:py+4,"text-anchor":"end"},compact(maxCost*t)));}
 svg.append(svgEl("line",{x1:72,x2:72,y1:35,y2:270,stroke:"var(--color-rule-2)",class:"axis"}),svgEl("line",{x1:72,x2:692,y1:270,y2:270,stroke:"var(--color-rule-2)",class:"axis"}),svgEl("text",{x:18,y:20},"VND"));
 for(const n of scales)svg.append(svgEl("text",{x:x(n),y:292,"text-anchor":"middle"},`${n/1000}k`));
 svg.append(svgEl("text",{x:692,y:318,"text-anchor":"end"},"Quy mô · ảnh"));
 for(const [wf,color] of Object.entries(workflowColors)){
   if(secs[wf]==null)continue;
   // Costs are linear in measured seconds; cubic segments preserve that relationship.
   const points=scales.map(n=>[x(n),y(cost(wf,n))]);let d=`M ${points[0].join(" ")}`;
   for(let i=1;i<points.length;i++){const [a,b]=points[i-1],[c,e]=points[i];d+=` C ${a+(c-a)/3} ${b+(e-b)/3} ${a+2*(c-a)/3} ${b+2*(e-b)/3} ${c} ${e}`;}
   const attrs={d,fill:"none",stroke:color,"stroke-width":wf==="ai_assisted"?3:2};if(wf==="ai_prelabel")attrs["stroke-dasharray"]="5 4";
   svg.append(svgEl("path",attrs));
   if(wf==="ai_assisted")for(const n of scales){const dot=svgEl("circle",{cx:x(n),cy:y(cost(wf,n)),r:4,fill:color});dot.append(svgEl("title",{},`${labels[wf]} · ${n.toLocaleString("vi-VN")} ảnh · ${Math.round(cost(wf,n)).toLocaleString("vi-VN")} VND`));svg.append(dot);}
 }
 chart.replaceChildren(svg,chartLegend());summary.replaceChildren();
 for(const wf of Object.keys(labels)){
  const card=document.createElement("article"),h=document.createElement("h3"),v=document.createElement("strong");
  h.textContent=labels[wf];
  const total=cost(wf,scale);
  v.textContent=total==null?"N/A":`${Math.round(total).toLocaleString("vi-VN")} VND`;
  if(wf==="ai_assisted" && total != null){
   const savings=Math.max(0,cost("manual",scale)-cost("ai_assisted",scale));
   const hours=Math.max(0,(manSec-aihSec)*scale/3600);
   v.textContent+=` · Tiết kiệm ${Math.round(savings).toLocaleString("vi-VN")} VND · ${hours.toLocaleString("vi-VN",{maximumFractionDigits:2})} giờ công`;
  }
  card.append(h,v);summary.append(card);
 }
}
function initTheme(){const saved=globalThis.localStorage?.getItem?.("m49-theme");document.documentElement?.setAttribute?.("data-theme",saved==="dusk"?"dusk":"cobalt");const b=$("theme-toggle");if(b){b.textContent=saved==="dusk"?"Cobalt":"Dusk";b.onclick=()=>{const dusk=document.documentElement?.getAttribute?.("data-theme")!=="dusk";document.documentElement?.setAttribute?.("data-theme",dusk?"dusk":"cobalt");globalThis.localStorage?.setItem?.("m49-theme",dusk?"dusk":"cobalt");b.textContent=dusk?"Cobalt":"Dusk";};}}
initTheme();
if(typeof document!=="undefined"&&typeof document.querySelectorAll==="function"){
 document.querySelectorAll("#tab-btn-dashboard,#tab-btn-inspector,#tab-btn-cost").forEach(button=>button.addEventListener?.("click",()=>setActiveTab(button.id.replace("tab-btn-",""))));
 document.querySelectorAll("nav.subnav a").forEach(link=>link.addEventListener?.("click",event=>{const id=link.getAttribute?.("href")?.slice(1);setActiveTab(id==="viewer"?"inspector":id==="roi-section"?"cost":"dashboard");if(typeof $(id)?.scrollIntoView==="function"){event.preventDefault?.();$(id).scrollIntoView({behavior:typeof matchMedia==="function"&&matchMedia("(prefers-reduced-motion: reduce)").matches?"auto":"smooth",block:"start"});}}));
}
setActiveTab(typeof location!=="undefined"&&location.hash==="#viewer"?"inspector":typeof location!=="undefined"&&location.hash==="#roi-section"?"cost":"dashboard");
for(const id of ["sim-human-rate","sim-machine-rate","sim-scale"])if($(id))$(id).oninput=renderRoiSimulator;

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
    if(key==="ai_assisted") metricRow.className="row-accent";
    const swatch=document.createElement("i");swatch.className="swatch";swatch.style.background=workflowColors[key];
    const caption=document.createElement("span");caption.textContent=workflowLabel(key);
    metricRow.children[0].replaceChildren(swatch,caption);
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
    for (const item of eligible) if (item.values[column] === best) item.row.children[column + 1].className = "num-col best-value";
  }
  const c = current.correction ?? {};
  $("correction").textContent =
    `Correction rate ${number(c.correction_rate)} trên ${number(c.initial_boxes, 0)} hộp AI ban đầu · Addition rate ${number(c.addition_rate)} trên ${number(c.final_boxes, 0)} hộp cuối · thêm ${number(c.added, 0)} · xóa ${number(c.deleted, 0)} · đổi lớp ${number(c.class_changed, 0)} · sửa hộp ${number(c.geometry_changed, 0)}. Các nhóm đổi lớp và sửa hộp có thể giao nhau.`;
  $("notes").textContent =
    `CI 95% của chênh lệch F1 assisted − manual ${current.paired_bootstrap?.percentile_95 == null ? "N/A" : JSON.stringify(current.paired_bootstrap.percentile_95)}. Chi phí dùng đơn giá trong cấu hình. Human AP dùng score hằng và có độ nhạy thứ tự đồng điểm.`;
  renderTiming();
  renderTimeofday();
  renderSummaryCharts();
  renderResearch(); renderStrata(); renderRoiSimulator();
}
function signedNum(value, digits = 3) {
  return valid(value) ? `${value >= 0 ? "+" : ""}${number(value, digits)}` : "N/A";
}
function renderIntegrity(data) {
  const badge = $("integrity-badge");
  if (!badge) return;
  if (data?.verdict === "VERIFIED") {
    badge.textContent = "✓ Provenance SHA-256 hợp lệ";
    badge.className = "integrity-badge integrity-ok";
    const layers = data.layers || {};
    badge.title = `files_present=${Boolean(layers.files_present)} · artifact_hashes_match=${Boolean(layers.artifact_hashes_match)} · run_id_matches=${Boolean(layers.run_id_matches)}`;
  } else if (data?.verdict) {
    const count = Array.isArray(data.mismatches) ? data.mismatches.length : 0;
    badge.textContent = `⚠ Phát hiện sai lệch artifact (${count})`;
    badge.className = "integrity-badge integrity-bad";
    badge.title = (data.mismatches || []).join(", ");
  } else {
    badge.textContent = "Chưa kiểm tra provenance";
    badge.className = "integrity-badge";
    badge.title = "";
  }
}
function renderRunComparison(data) {
  const warning = $("run-compare-warning");
  const summary = $("run-compare-summary");
  const body = $("run-compare-body");
  if (!warning || !summary || !body) return;
  summary.replaceChildren();
  body.replaceChildren();
  if (!data || typeof data !== "object" || Array.isArray(data) || !data.workflows) {
    warning.hidden = true;
    warning.textContent = "";
    emptyTable(body, 7, "Chọn một run thứ hai để xem chênh lệch.");
    return;
  }
  const warns = Array.isArray(data.provenance_diff?.warnings) ? data.provenance_diff.warnings : [];
  warning.hidden = warns.length === 0;
  warning.textContent = warns.join(" ");
  const aiDeltaF1 = data.workflows?.ai_assisted?.delta?.f1;
  const speedDelta = data.speedup?.delta;
  const corrDelta = data.correction?.correction_rate_delta;
  const anchDelta = data.anchoring_bias?.delta;
  const cards = [
    ["ΔF1 AI-assisted", signedNum(aiDeltaF1), `Run so sánh − run gốc (${(data.candidate_run_id || "").slice(0, 8)})`],
    ["ΔSpeedup", valid(speedDelta) ? `${signedNum(speedDelta, 2)}×` : "N/A", `Gốc ${number(data.speedup?.baseline, 2)}× → So sánh ${number(data.speedup?.candidate, 2)}×`],
    ["ΔCorrection / ΔAnchoring", `${signedNum(corrDelta)} / ${signedNum(anchDelta)}`, `Thay đổi cấu hình: ${Object.keys(data.provenance_diff?.changed_config || {}).length}`],
  ];
  for (const [label, value, sub] of cards) {
    const card = document.createElement("article");
    card.className = "stat-cell";
    const h = document.createElement("h3"); h.className = "stat-label"; h.textContent = label;
    const s = document.createElement("strong"); s.className = "stat-figure"; s.textContent = value;
    const p = document.createElement("p"); p.className = "stat-sub"; p.textContent = sub;
    card.append(h, s, p);
    summary.append(card);
  }
  for (const wf of Object.keys(labels)) {
    const d = data.workflows?.[wf]?.delta || {};
    tableRow(body, [
      workflowLabel(wf),
      signedNum(d.precision),
      signedNum(d.recall),
      signedNum(d.f1),
      signedNum(d.map_50_95),
      signedNum(d.human_seconds_per_image, 2),
      signedNum(d.cost, 0),
    ]);
  }
}
function updateCompareRunOptions() {
  const panel = $("run-compare-panel");
  const select = $("compare-run");
  if (!panel || !select) return;
  const activeRun = $("run")?.value || "";
  const others = runsList.filter((r) => r.run_id && r.run_id !== activeRun);
  panel.hidden = runsList.length < 2;
  const previous = select.value;
  select.replaceChildren();
  const blank = document.createElement("option");
  blank.value = "";
  blank.textContent = "Chọn run để đối chiếu";
  select.append(blank);
  for (const r of others) {
    const opt = document.createElement("option");
    opt.value = r.run_id;
    const meta = [r.dataset, r.split, Number.isInteger(r.image_count) ? `${r.image_count} ảnh` : null].filter(Boolean).join(" · ");
    opt.textContent = `${r.data_kind}${meta ? " · " + meta : ""} · ${r.run_id.slice(0, 12)}`;
    select.append(opt);
  }
  select.value = others.some((r) => r.run_id === previous) ? previous : "";
  if (!select.value) renderRunComparison(null);
}
async function loadRunComparison() {
  const base = $("run")?.value;
  const cand = $("compare-run")?.value;
  if (!base || !cand) { renderRunComparison(null); return; }
  const req = ++compareRequest;
  try {
    const data = await json(`/runs/compare?baseline=${encodeURIComponent(base)}&candidate=${encodeURIComponent(cand)}`);
    if (req !== compareRequest) return;
    renderRunComparison(data);
  } catch {
    if (req !== compareRequest) return;
    renderRunComparison(null);
  }
}
function renderScaleChart() {
  const chart = $("scale-chart");
  if (!chart) return;
  const scaleData = currentDiagnostics?.by_scale;
  if (!scaleData || typeof scaleData !== "object") {
    chart.textContent = "Chưa có dữ liệu phân tích kích thước.";
    return;
  }
  const bands = [["small", "Small (<32²)"], ["medium", "Medium (32²–96²)"], ["large", "Large (≥96²)"]];
  const svg = svgEl("svg", {viewBox: "0 0 660 260", role: "img", "aria-label": "F1@.50 theo kích thước vật thể COCO"});
  qualityAxes(svg, 210, 180, 648);
  let hasData = false;
  bands.forEach(([band, label], group) => {
    const center = 148 + group * 195;
    svg.append(svgEl("text", {x: center, y: 235, "text-anchor": "middle"}, label));
    Object.keys(labels).forEach((wf, col) => {
      const f1 = scaleData[wf]?.[band]?.f1;
      if (!valid(f1)) return;
      hasData = true;
      const x = center - 42 + col * 30;
      const y = 210 - f1 * 180;
      const bar = svgEl("rect", {x, y, width: 22, height: Math.max(1, f1 * 180), rx: 2, fill: workflowColors[wf], class: "svg-bar"});
      bar.append(svgEl("title", {}, `${label} · ${labels[wf]} · F1 ${number(f1)}`));
      svg.append(bar, svgEl("text", {x: x + 11, y: y - 6, "text-anchor": "middle", class: "svg-val"}, barVal(f1)));
    });
  });
  if (!hasData) { chart.textContent = "Chưa có dữ liệu phân tích kích thước."; return; }
  chart.replaceChildren(svg, chartLegend());
}
function renderDiagnostics() {
  const cmBox = $("confusion-matrix");
  const topBox = $("top-confusions");
  const hardestBox = $("hardest-frames");
  if (!cmBox || !topBox || !hardestBox) return;
  const wf = $("diag-workflow")?.value || "ai_assisted";
  renderScaleChart();
  const cm = currentDiagnostics?.confusion_matrix?.[wf];
  if (!cm || !Array.isArray(cm.matrix) || !Array.isArray(cm.classes)) {
    cmBox.textContent = "Chưa có dữ liệu ma trận nhầm lẫn.";
    topBox.textContent = "";
  } else {
    const table = document.createElement("table");
    table.className = "ledger-table confusion-table";
    const thead = document.createElement("thead");
    const hrow = document.createElement("tr");
    for (const h of ["GT \\ Pred", ...cm.classes, "Bỏ sót (FN)", "Dư (FP)"]) {
      const th = document.createElement("th");
      th.textContent = h;
      hrow.append(th);
    }
    thead.append(hrow);
    const tbody = document.createElement("tbody");
    cm.classes.forEach((cls, r) => {
      const row = document.createElement("tr");
      const labelCell = document.createElement("td");
      labelCell.textContent = cls;
      row.append(labelCell);
      const counts = cm.matrix[r] || [];
      const rowMax = Math.max(1, ...counts.map((v) => Number(v) || 0));
      cm.classes.forEach((_, c) => {
        const val = Number(counts[c]) || 0;
        const td = document.createElement("td");
        td.textContent = String(val);
        td.className = "num-col" + (r === c ? " cm-diag" : val > 0 ? " cm-off" : "");
        if (val > 0) {
          const alpha = (0.14 + 0.36 * (val / rowMax)).toFixed(2);
          td.style.background = r === c ? `rgba(22, 163, 74, ${alpha})` : `rgba(220, 38, 38, ${alpha})`;
        }
        row.append(td);
      });
      const fnTd = document.createElement("td");
      fnTd.className = "num-col";
      fnTd.textContent = String(cm.missed?.[r] ?? 0);
      const fpTd = document.createElement("td");
      fpTd.className = "num-col";
      fpTd.textContent = String(cm.extra?.[r] ?? 0);
      row.append(fnTd, fpTd);
      tbody.append(row);
    });
    table.append(thead, tbody);
    cmBox.replaceChildren(table);
    const top = (currentDiagnostics?.top_confusions?.[wf] || []).slice(0, 3);
    topBox.textContent = top.length
      ? "Nhầm lẫn phổ biến nhất: " + top.map((c) => `${c.true_class} → ${c.predicted_class} (${c.count})`).join(" · ")
      : "Không có nhầm lẫn giữa các lớp ở ngưỡng IoU 0.50.";
  }
  hardestBox.replaceChildren();
  const rows = currentDiagnostics?.hardest_images?.[wf] || [];
  if (!rows.length) {
    hardestBox.textContent = "Chưa có danh sách khung hình khó nhất.";
    return;
  }
  for (const item of rows.slice(0, 8)) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "hardest-item";
    const title = document.createElement("strong");
    title.textContent = item.file_name || `Ảnh #${item.image_id}`;
    const meta = document.createElement("span");
    meta.className = "muted";
    meta.textContent = `${item.stratum || "N/A"} · F1 ${number(item.f1)} · FN ${number(item.fn, 0)} · FP ${number(item.fp, 0)}`;
    btn.append(title, meta);
    btn.onclick = () => {
      setActiveTab("inspector");
      if ($("workflow")) $("workflow").value = wf;
      const inCurrent = orderedImages.some((im) => String(im.id) === String(item.image_id));
      if (!inCurrent) {
        if ($("stratum-filter")) $("stratum-filter").value = "all";
        if ($("annotator-filter")) $("annotator-filter").value = "all";
      }
      updateImageOptions();
      if ($("image")) $("image").value = String(item.image_id);
      return draw();
    };
    hardestBox.append(btn);
  }
}
function loadRunExtras(id, request) {
  currentDiagnostics = null;
  currentVerify = null;
  renderIntegrity(null);
  renderDiagnostics();
  Promise.allSettled([json(`/runs/${id}/verify`), json(`/runs/${id}/diagnostics`)]).then(([verRes, diagRes]) => {
    if (request !== runRequest || id !== $("run")?.value) return;
    if (verRes.status === "fulfilled" && verRes.value && typeof verRes.value === "object" && !Array.isArray(verRes.value)) {
      currentVerify = verRes.value;
      renderIntegrity(currentVerify);
    }
    if (diagRes.status === "fulfilled" && diagRes.value && typeof diagRes.value === "object" && !Array.isArray(diagRes.value)) {
      currentDiagnostics = diagRes.value;
      renderDiagnostics();
    }
  }).catch(() => {});
}
function applyZoom(nextZoom) {
  canvasZoom = Math.max(50, Math.min(300, Math.round(nextZoom)));
  if ($("zoom-level")) $("zoom-level").textContent = `${canvasZoom}%`;
  for (const id of ["canvas", "canvas-compare"]) {
    const el = $(id);
    if (!el || !el.style) continue;
    el.style.width = `${canvasZoom}%`;
    el.style.maxWidth = canvasZoom > 100 ? "none" : "100%";
  }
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
    for(const [id,key] of [["sim-human-rate","human_hourly_rate"],["sim-machine-rate","machine_hourly_rate"]]) { const v=current.provenance?.config?.[key]; if($(id)&&valid(v)&&v>0) $(id).value=String(v); }
    runImages = images;
    render();
    updateCompareRunOptions();
    loadRunExtras(id, request);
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
if ($("diag-workflow")) $("diag-workflow").onchange = renderDiagnostics;
if ($("compare-run")) $("compare-run").onchange = loadRunComparison;
if ($("zoom-out")) $("zoom-out").onclick = () => applyZoom(canvasZoom - 25);
if ($("zoom-in")) $("zoom-in").onclick = () => applyZoom(canvasZoom + 25);
if ($("zoom-reset")) $("zoom-reset").onclick = () => applyZoom(100);
if ($("download-png")) $("download-png").onclick = () => {
  const canvas = $("canvas");
  if (!canvas || typeof canvas.toDataURL !== "function" || !$("image")?.value) return;
  const link = document.createElement("a");
  link.href = canvas.toDataURL("image/png");
  link.download = `frame-${$("image").value}-${$("workflow")?.value || "manual"}.png`;
  link.click?.();
};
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
if ($("download-md")) $("download-md").onclick = async () => {
  if (!current?.run_id) return;
  try {
    const res = await fetch(`/runs/${current.run_id}/report.md`);
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const markdown = await res.text();
    save(`benchmark-${String(current.run_id).slice(0, 12)}.md`, markdown, "text/markdown;charset=utf-8");
  } catch {
    if ($("status")) $("status").textContent = "Không tải được báo cáo Markdown.";
  }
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
  function paint(boxes, color, prefix = "", dash = [], actionMode = false) {
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.setLineDash(dash);
    for (const a of boxes) {
      const action = actionMode ? data.correction_actions?.[String(a.id)] : null;
      const actionColor = {accepted:"#16a34a",resized:"#2563eb",relabeled:"#d97706",added:"#7c3aed"}[action];
      const boxColor = actionColor || color;
      ctx.strokeStyle = boxColor;
      ctx.strokeRect(...a.bbox);
      const text = (action ? `[${action}] ` : "") + prefix + (categoryNames.get(a.category_id) ?? names[a.category_id - 1] ?? "N/A");
      const x = a.bbox[0], y = Math.max(fontSize + 4, a.bbox[1] - 5);
      if (typeof ctx.measureText === "function" && typeof ctx.fillRect === "function") {
        ctx.fillStyle = boxColor;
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
    const boxes = classifyBoxes(gtBoxes, predBoxes, data.matches?.[workflow]);
    if ($("filter-tp").checked) paint(boxes.tp, "#16a34a", "TP ");
    if ($("filter-fp").checked) paint(boxes.fp, "#dc2626", "FP ", [10, 4, 2, 4]);
    if ($("filter-fn").checked) paint(boxes.fn, "#d97706", "FN ", [6, 4]);
  } else {
    if ($("gt").checked) paint(gtBoxes, "#29dc83");
    paint(predBoxes, "#44aaff", "", [], workflow === "ai_assisted" && $("action-mode").checked && !$("error-mode").checked);
  }
}

let frame = null;
let comparisonChosen = false;

async function draw() {
  const request = ++imageRequest;
  $("gt").disabled = $("error-mode").checked;
  if ($("action-mode")) $("action-mode").disabled = $("error-mode").checked || $("workflow").value !== "ai_assisted";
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
  else if ($("image-metrics-compare")) $("image-metrics-compare").textContent = "";
  if (!current || !id) {
    if (current && runImages.length) {
      for (const canvas of comparing ? [$("canvas"), $("canvas-compare")] : [$("canvas")]) {
        canvas.width = 640;
        canvas.height = 120;
        canvas.getContext?.("2d")?.clearRect?.(0, 0, 640, 120);
      }
      $("image-status").textContent = "Không có ảnh khớp bộ lọc.";
    }
    return;
  }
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
    const ann = data.image?.attributes?.annotators;
    const annSuffix = ann
      ? [ann.manual && `Manual: ${ann.manual}`, ann.ai_assisted && `AI-assisted: ${ann.ai_assisted}`].filter(Boolean).join(" · ")
      : "";
    $("image-status").textContent =
      `${data.image.width} × ${data.image.height} px` + (annSuffix ? ` · ${annSuffix}` : "");
    const next = orderedImages[orderedImages.findIndex(im => String(im.id) === String(id)) + 1];
    if (fresh && next && typeof Image === "function") new Image().src = `/runs/${run}/images/${next.id}/file`;
  } catch (e) {
    if (request !== imageRequest) return;
    frame = null;
    for (const canvas of comparing ? [$("canvas"), $("canvas-compare")] : [$("canvas")]) {
      canvas.width = 640;
      canvas.height = 120;
      canvas.getContext("2d").clearRect?.(0, 0, 640, 120);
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
function imageAnnotator(im, workflow) {
  if (workflow !== "manual" && workflow !== "ai_assisted") return null;
  return im?.attributes?.annotators?.[workflow] ?? null;
}
function matchesAnnotator(im, selected, workflow) {
  if (!selected || selected === "all") return true;
  const map = im?.attributes?.annotators;
  if (!map) return false;
  if (workflow === "manual" || workflow === "ai_assisted") return map[workflow] === selected;
  return Object.values(map).includes(selected);
}
function updateAnnotatorOptions() {
  const select = $("annotator-filter");
  if (!select) return;
  const workflow = $("workflow")?.value || "manual";
  const previous = select.value || "all";
  const annotators = Array.from(
    new Set(
      runImages.flatMap((im) =>
        Object.values(im?.attributes?.annotators || {}).filter(Boolean),
      ),
    ),
  ).sort((a, b) => a.localeCompare(b, undefined, { numeric: true }));
  select.replaceChildren();
  const allOption = document.createElement("option");
  allOption.value = "all";
  allOption.textContent = "Tất cả thành viên";
  select.append(allOption);
  for (const name of annotators) {
    const count = runImages.filter((im) => matchesAnnotator(im, name, workflow)).length;
    const option = document.createElement("option");
    option.value = name;
    option.textContent = `${name} · ${count} ảnh`;
    select.append(option);
  }
  select.value = annotators.includes(previous) ? previous : "all";
  select.disabled = annotators.length === 0;
}
function updateImageOptions() {
  updateAnnotatorOptions();
  const selected = $("image").value;
  const workflow = $("workflow")?.value || "manual";
  const annotatorValue = $("annotator-filter")?.value || "all";
  const filteredImages = runImages.filter(
    (im) =>
      ($("stratum-filter")?.value === "all" ||
        !$("stratum-filter") ||
        !$("stratum-filter").value ||
        im.attributes?.stratum === $("stratum-filter").value) &&
      matchesAnnotator(im, annotatorValue, workflow),
  );
  const scores = new Map(runImages.map(im => [im.id, imageQuality(im.id)]));
  const mode = $("image-sort").value;
  orderedImages = [...filteredImages];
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
    const who = imageAnnotator(im, workflow);
    option.value = String(im.id);
    option.textContent =
      im.file_name +
      (who ? ` · ${who}` : "") +
      (q ? ` · F1 ${number(f1)} · FN ${number(q.fn, 0)} · FP ${number(q.fp, 0)}` : "");
    $("image").append(option);
    const item = document.createElement("button");
    item.type = "button";
    item.value = option.value;
    const filename = document.createElement("strong");
    filename.textContent = im.file_name;
    item.append(filename);
    if (who) {
      const badge = document.createElement("span");
      badge.className = "metric-pill";
      badge.textContent = who;
      item.append(badge);
    }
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
  .then(async (runs) => {
    runsList = Array.isArray(runs) ? runs : [];
    for (const r of runsList) {
      const option = document.createElement("option");
      option.value = r.run_id;
      const meta = [r.dataset, r.split, Number.isInteger(r.image_count) ? `${r.image_count} ảnh` : null].filter(Boolean).join(" · ");
      option.textContent = `${r.data_kind}${meta ? " · " + meta : ""} · ${r.run_id.slice(0, 12)}`;
      $("run").append(option);
    }
    updateCompareRunOptions();
    $("status").textContent = runsList.length
      ? "Chọn run để xem kết quả."
      : "Chưa có benchmark. Chạy lệnh evaluate hoặc fixture kiểm thử theo README.";
    if (runsList.length && $("run") && !$("run").value) { $("run").value = runsList[0].run_id; await $("run").onchange(); }
  })
  .catch(
    (e) =>
      ($("status").textContent =
        typeof window !== "undefined" && window.m49ErrorMessage
          ? window.m49ErrorMessage(e.message)
          : "Không tải được dữ liệu. Kiểm tra kết nối và thử lại."),
  );

if($("stratum-filter")) $("stratum-filter").onchange=()=>{updateImageOptions();return draw();};
if($("annotator-filter")) $("annotator-filter").onchange=()=>{updateImageOptions();return draw();};
if($("action-mode")) $("action-mode").onchange=draw;
