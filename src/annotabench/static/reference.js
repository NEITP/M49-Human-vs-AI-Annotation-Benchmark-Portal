// Nhập phiên bản ground truth và soi nhãn; audit được xác nhận riêng tại Workflow.
const $ = id => document.getElementById(id);
const split = new URLSearchParams(location.search).get("split") === "final" ? "final" : "pilot";
let reference, requestId = 0, referenceHash = null;

function navigation() {
  const images = reference?.images ?? [];
  const index = images.findIndex(im => String(im.id) === $("image").value);
  $("image-counter").textContent = `${index + 1} / ${images.length}`;
  $("prev-image").disabled = index <= 0;
  $("next-image").disabled = index < 0 || index >= images.length - 1;
}
async function draw() {
  const serial = ++requestId;
  navigation();
  try {
    const id = Number($("image").value);
    const im = reference.images.find(item => item.id === id);
    if (!im) return;
    const image = new Image();
    image.src = `/automation/reference/${split}/${id}/file`;
    await image.decode();
    if (serial !== requestId) return;
    const canvas = $("canvas");
    canvas.width = im.width;
    canvas.height = im.height;
    const ctx = canvas.getContext("2d");
    ctx.drawImage(image, 0, 0);
    ctx.strokeStyle = "#16a34a";
    ctx.lineWidth = 2;
    ctx.font = "bold 18px sans-serif";
    const categories = new Map(reference.categories.map(c => [c.id, c.name]));
    const boxes = reference.annotations.filter(a => a.image_id === id);
    for (const box of boxes) {
      ctx.strokeRect(...box.bbox);
      const text = categories.get(box.category_id) ?? "N/A";
      const x = box.bbox[0], y = Math.max(22, box.bbox[1] - 4);
      if (typeof ctx.measureText === "function" && typeof ctx.fillRect === "function") {
        ctx.fillStyle = "#16a34a";
        ctx.fillRect(x, y - 21, ctx.measureText(text).width + 8, 25);
      }
      ctx.fillStyle = "#ffffff";
      ctx.fillText(text, x + 4, y);
    }
    $("status").textContent = `${im.file_name} · ${boxes.length} bbox`;
  } catch (e) {
    if (serial === requestId) $("status").textContent = "Không tải được ảnh tham chiếu: " + e.message;
  }
}
function moveImage(delta) {
  const index = reference?.images.findIndex(im => String(im.id) === $("image").value) ?? -1;
  const next = reference?.images[index + delta];
  if (index >= 0 && next) { $("image").value = String(next.id); return draw(); }
}
$("prev-image").onclick = () => moveImage(-1);
$("next-image").onclick = () => moveImage(1);
$("image").onchange = draw;
document.onkeydown = event => {
  if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName?.toUpperCase())) return;
  if (["ArrowLeft", "ArrowRight"].includes(event.key)) {
    event.preventDefault(); moveImage(event.key === "ArrowLeft" ? -1 : 1);
  }
};
async function loadReference() {
  const response = await fetch("/automation/reference/" + split);
  if (response.status === 404) {
    referenceHash = null;
    $("hash").textContent = "Chưa có ground truth cho " + split;
    return;
  }
  if (!response.ok) throw Error("HTTP " + response.status);
  const data = await response.json();
  reference = data.reference;
  referenceHash = data.reference_sha256;
  $("image").replaceChildren();
  $("hash").textContent = "Reference SHA256: " + data.reference_sha256;
  for (const im of reference.images) {
    const option = document.createElement("option");
    option.value = String(im.id); option.textContent = im.file_name;
    $("image").append(option);
  }
  $("image").value = String(reference.images[0]?.id ?? "");
  await draw();
}
$("split-label").textContent = "Tập đang chọn: " + split.toUpperCase();
loadReference().then(() => {
  $("upload-button").disabled = false;
  $("upload-status").textContent = "Sẵn sàng nhận COCO JSON.";
}).catch(e => $("upload-status").textContent = "Không tải được phiên bản: " + e.message);
$("upload-reference").onsubmit = async event => {
  event.preventDefault();
  $("upload-button").disabled = true;
  try {
    const file = $("reference-file").files[0];
    if (!file) throw Error("Chọn một tệp JSON.");
    if (file.size > 20 * 1024 * 1024) throw Error("Tệp tối đa 20 MiB.");
    const candidate = JSON.parse(await file.text());
    const response = await fetch("/automation/reference/" + split, {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({reference: candidate, reference_sha256: referenceHash, notes: $("revision-notes").value})
    });
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || "HTTP " + response.status);
    referenceHash = result.reference_sha256;
    $("upload-status").textContent = `Đã lưu ${result.images} ảnh, ${result.annotations} bbox. ${result.audit_current ? "Phiên bản đã có audit." : "Cần soi nhãn và audit tại Workflow."}`;
    $("reference-file").value = "";
    $("revision-notes").value = "";
    try { await loadReference(); }
    catch (_) { $("upload-status").textContent += " Chưa tải được phần xem nhãn; tải lại trang để xem."; }
  } catch (error) {
    $("upload-status").textContent = "Chưa lưu: " + error.message;
  } finally { $("upload-button").disabled = false; }
};
