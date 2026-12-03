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
if (typeof window !== "undefined") window.m49ErrorMessage = m49ErrorMessage;
// Khởi tạo danh tính và thêm CSRF cho yêu cầu ghi cùng origin; quyền truy cập vẫn do máy chủ kiểm tra.
const nativeFetch = window.fetch.bind(window);
// Hết phiên thì mời đăng nhập tab mới để giữ trang timer và số liệu chưa gửi.
function signInNotice() {
  if (document.getElementById("session-expired")) return;
  const p = document.createElement("p");
  p.id = "session-expired";
  p.role = "alert";
  p.textContent = "Phiên đã hết hạn. Dữ liệu timer được giữ. ";
  const a = document.createElement("a");
  a.href = "/login.html";
  a.target = "_blank";
  a.rel = "noopener";
  a.textContent = "Đăng nhập trong tab mới, rồi thử lưu lại";
  p.append(a);
  document.body.prepend(p);
}
// Tải /auth/me, ẩn [data-manager] theo vai trò và dựng liên kết CVAT; đây là điều khiển giao diện.
const identityReady = nativeFetch("/auth/me").then(async (r) => {
  if (!r.ok) {
    location.href = "/login.html";
    throw Error("Sign in required");
  }
  const user = await r.json();
  document
    .querySelectorAll("[data-manager]")
    .forEach((e) => (e.hidden = user.role !== "A5"));
  document
    .querySelectorAll("[data-cvat]")
    .forEach((e) => (e.href = user.cvat_url.replace(/\/$/, "") + "/tasks"));
  const button = document.createElement("button");
  button.textContent = "Đăng xuất · " + user.username;
  button.onclick = async () => {
    if (
      localStorage.getItem("annotabench-timer") &&
      !confirm(
        "Có phiên timer chưa lưu. Đăng xuất sẽ giữ phiên trên máy này; hãy dùng lại đúng tài khoản để tiếp tục.",
      )
    )
      return;
    const response = await fetch("/auth/logout", { method: "POST" });
    if (response.ok) location.href = "/login.html";
  };
  const nav =
    typeof document.querySelector === "function"
      ? document.querySelector("header nav")
      : null;
  if (nav) nav.append(button);
  else document.body.prepend(button);
  return user;
});
// Yêu cầu ghi cùng origin lấy lại X-M49-CSRF từ danh tính hiện hành; 401 giữ timer để người dùng đăng nhập và gửi lại.
window.fetch = async (url, options = {}) => {
  const target = new URL(
    typeof url === "string" ? url : url.url,
    location.href,
  );
  await identityReady;
  const writing =
    target.origin === location.origin &&
    !["GET", "HEAD", "OPTIONS"].includes(
      (options.method || "GET").toUpperCase(),
    );
  if (writing) {
    const me = await nativeFetch("/auth/me");
    if (!me.ok) {
      signInNotice();
      return me;
    }
    const user = await me.json();
    options = { ...options, headers: new Headers(options.headers) };
    options.headers.set("X-M49-CSRF", user.csrf);
  }
  const response = await nativeFetch(url, options);
  if (response.status === 401) {
    if (writing) signInNotice();
    else if (!localStorage.getItem("annotabench-timer"))
      location.href = "/login.html";
    else signInNotice();
  }
  return response;
};
