// Dịch lỗi API, không đưa chi tiết nội bộ lên giao diện.
function m49ErrorMessage(value) {
  const detail = String(value || "");
  const messages = [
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
      "Session ID already",
      "Mã phiên đã có số liệu khác. Bản gốc được giữ; liên hệ A5 để kiểm tra.",
    ],
    [
      "Session must match",
      "Phiên phải khớp block CVAT được giao. Mở timer từ trang Quy trình.",
    ],
    [
      "Cannot submit timing",
      "Chỉ được gửi thời gian cho vai trò của mình. Kiểm tra tài khoản đăng nhập.",
    ],
    [
      "Valid session UUID",
      "Phiên hoặc thời lượng chưa hợp lệ. Kiểm tra thời gian và liên hệ A5.",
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
      401: "Phiên đã hết hạn. Đăng nhập lại rồi thử gửi.",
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
      const data = await response.json();
      throw Error(data.detail || response.status);
    }
    location.href = "/workflow.html";
  } catch (e) {
    document.getElementById("status").textContent = m49ErrorMessage(e.message);
    button.disabled = false;
  }
};
