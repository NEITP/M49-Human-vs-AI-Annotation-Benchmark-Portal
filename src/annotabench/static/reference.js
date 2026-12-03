// Viewer tham chiếu chỉ đọc; không sửa nhãn hay xác nhận audit.
const $ = id => document.getElementById(id);
const split = new URLSearchParams(location.search).get("split") === "final" ? "final" : "pilot";
let reference, requestId = 0;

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
fetch("/automation/reference/" + split)
  .then(async r => { if (!r.ok) throw Error(r.status); return r.json(); })
  .then(data => {
    reference = data.reference;
    $("hash").textContent = "Reference SHA256: " + data.reference_sha256;
    for (const im of reference.images) {
      const option = document.createElement("option");
      option.value = String(im.id); option.textContent = im.file_name;
      $("image").append(option);
    }
    $("image").value = String(reference.images[0]?.id ?? "");
    return draw();
  })
  .catch(e => $("status").textContent = "Không truy cập được reference: " + e.message);
