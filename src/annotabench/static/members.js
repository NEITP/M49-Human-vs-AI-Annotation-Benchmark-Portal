const memberNodes = id => document.getElementById(id);
let membersVersion, currentUser, memberRoles;
function memberRow(username = "", member = {}) {
  const row = document.createElement("tr");
  const name = document.createElement("input");
  name.value = username; name.required = true; name.maxLength = 150; name.className = "cut-input";
  name.setAttribute("aria-label", "Username CVAT");
  const id = document.createElement("input");
  id.type = "number"; id.min = "1"; id.step = "1"; id.required = true; id.value = member.id ?? ""; id.className = "cut-input";
  id.setAttribute("aria-label", "ID CVAT");
  const role = document.createElement("select");
  role.className = "cut-input"; role.setAttribute("aria-label", "Vai trò Portal");
  for (const value of memberRoles) {
    const option = document.createElement("option"); option.value = value; option.textContent = value;
    role.append(option);
  }
  role.value = member.role || "A1";
  const remove = document.createElement("button");
  remove.type = "button"; remove.className = "key"; remove.textContent = "Gỡ"; remove.onclick = () => row.remove();
  if (username === currentUser.username) { name.disabled = id.disabled = role.disabled = remove.disabled = true; }
  for (const node of [name, id, role, remove]) { const cell = document.createElement("td"); cell.append(node); row.append(cell); }
  memberNodes("members").append(row);
}
async function loadMembers() {
  memberNodes("save-members").disabled = memberNodes("add-member").disabled = true;
  try {
    currentUser = await identityReady;
    const response = await fetch("/admin/members");
    if (!response.ok) throw Error("HTTP " + response.status);
    const result = await response.json();
    membersVersion = result.version; memberRoles = result.roles;
    memberNodes("members").replaceChildren();
    for (const [username, member] of Object.entries(result.users)) memberRow(username, member);
    memberNodes("members-status").textContent = "Đã tải danh sách thành viên.";
    memberNodes("save-members").disabled = memberNodes("add-member").disabled = false;
  } catch (error) { memberNodes("members-status").textContent = "Không tải được: " + error.message; }
}
memberNodes("add-member").onclick = () => memberRow();
memberNodes("reload-members").onclick = loadMembers;
memberNodes("members-form").onsubmit = async event => {
  event.preventDefault(); memberNodes("save-members").disabled = true;
  try {
    const users = Object.create(null);
    for (const row of memberNodes("members").children) {
      const [name, id] = row.querySelectorAll("input");
      if (Object.hasOwn(users, name.value)) throw Error("Username bị trùng.");
      users[name.value] = {id: Number(id.value), role: row.querySelector("select").value};
    }
    const response = await fetch("/admin/members", {method: "PUT", headers: {"Content-Type": "application/json"}, body: JSON.stringify({users, version: membersVersion})});
    const result = await response.json();
    if (!response.ok) throw Error(result.detail || "HTTP " + response.status);
    membersVersion = result.version;
    memberNodes("members-status").textContent = "Đã lưu phân quyền. Phiên bị thu hồi sẽ cần đăng nhập lại.";
  } catch (error) { memberNodes("members-status").textContent = "Chưa lưu: " + error.message; }
  finally { memberNodes("save-members").disabled = false; }
};
loadMembers();
