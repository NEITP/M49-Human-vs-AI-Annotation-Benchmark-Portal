// Dịch lỗi API, không đưa chi tiết nội bộ lên giao diện.
function m49ErrorMessage(value) {
  const detail = String(value || "");
  const messages = [
    ["Invalid credentials or account not enrolled", "Kiểm tra tài khoản và mật khẩu CVAT. Tên đăng nhập phân biệt chữ hoa, chữ thường. Nếu vẫn lỗi, liên hệ A5."],
    ["Account identity does not match enrollment", "Thông tin tài khoản CVAT chưa khớp. Liên hệ A5."],
    ["Too many login attempts", "Đăng nhập quá nhiều lần. Vui lòng chờ một phút rồi thử lại."],
    ["CVAT unavailable", "Portal chưa kết nối được với CVAT. Vui lòng thử lại sau."],
    [
      "Invalid credentials or CVAT unavailable",
      "Thông tin đăng nhập chưa đúng hoặc CVAT chưa sẵn sàng. Kiểm tra lại và thử lại.",
    ],
    [
      "Account is not enrolled for this portal",
      "Tài khoản chưa được đăng ký trên portal. Liên hệ người phụ trách.",
    ],
    [
      "Too many sign-in attempts",
      "Đăng nhập quá nhiều lần. Chờ vài phút rồi thử lại.",
    ],
    [
      "Username and password required",
      "Nhập đầy đủ tên đăng nhập và mật khẩu.",
    ],
    [
      "Sign in required",
      "Phiên đã hết hạn. Đăng nhập trong tab mới rồi thử lại.",
    ],
    ["A5 access required", "Chức năng dành cho A5. Quay lại trang Quy trình."],
    [
      "CSRF validation failed",
      "Phiên xác thực đã thay đổi. Đăng nhập lại rồi thử gửi.",
    ],
    [
      "Timing is locked",
      "Thời gian đã khóa sau đánh giá. Dữ liệu cũ được giữ; liên hệ A5.",
    ],
    [
      "Reference changed",
      "Tham chiếu đã thay đổi. Tải lại trang và kiểm tra phiên bản trước khi xác nhận.",
    ],
    [
      "Finish the pilot benchmark",
      "Hoàn tất đánh giá Pilot trước khi khóa Final.",
    ],
  ];
  for (const [key, text] of messages) if (detail.includes(key)) return text;
  const code = detail.match(/(?:HTTP\s*)?(401|403|404|409|422|429|5\d\d)/)?.[1];
  return (
    {
      401: "Kiểm tra tài khoản và mật khẩu CVAT. Tên đăng nhập phân biệt chữ hoa, chữ thường.",
      403: "Bạn chưa có quyền thực hiện. Kiểm tra tài khoản và liên hệ A5.",
      404: "Không tìm thấy dữ liệu. Tải lại trang Quy trình.",
      409: "Dữ liệu đã thay đổi hoặc bị khóa. Kiểm tra trạng thái và liên hệ A5.",
      422: "Dữ liệu gửi chưa hợp lệ. Kiểm tra block và các trường bắt buộc.",
      429: "Quá nhiều yêu cầu. Chờ một lát rồi thử lại.",
    }[code] ||
    (code && code.startsWith("5")
      ? "Máy chủ đang gặp lỗi. Giữ phiên và thử lại sau."
      : "Không thể kết nối hoặc thực hiện yêu cầu. Kiểm tra mạng, đăng nhập rồi thử lại.")
  );
}
// Gửi form đăng nhập dạng JSON; xóa trắng ô mật khẩu sau khi nhận phản hồi, rồi chuyển trang hoặc báo lỗi.
document.getElementById("login").onsubmit = async (event) => {
  event.preventDefault();
  const button = event.target.querySelector("button");
  button.disabled = true;
  try {
    const response = await fetch("/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username: document.getElementById("username").value,
        password: document.getElementById("password").value,
      }),
    });
    document.getElementById("password").value = "";
    if (!response.ok) {
      const data = await response.json().catch(() => ({}));
      throw Error(`HTTP ${response.status} ${data?.detail || ""}`);
    }
    location.href = "/workflow.html";
  } catch (e) {
    document.getElementById("status").textContent = m49ErrorMessage(e.message);
    button.disabled = false;
  }
};
try {
  const saved = globalThis.localStorage?.getItem?.("m49-theme");
  document.documentElement?.setAttribute?.("data-theme", saved === "dusk" ? "dusk" : "cobalt");
  const toggle = document.getElementById?.("theme-toggle");
  if (toggle) {
    const isDusk = () => document.documentElement?.getAttribute?.("data-theme") === "dusk";
    toggle.textContent = isDusk() ? "Cobalt" : "Dusk";
    toggle.onclick = () => {
      const dusk = !isDusk();
      document.documentElement?.setAttribute?.("data-theme", dusk ? "dusk" : "cobalt");
      try { globalThis.localStorage?.setItem?.("m49-theme", dusk ? "dusk" : "cobalt"); } catch (_) {}
      toggle.textContent = dusk ? "Cobalt" : "Dusk";
    };
  }
} catch (_) {}
