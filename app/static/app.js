const $ = (id) => document.getElementById(id);

let authMode = "login";
let files = [];
let shareFileId = null;

async function api(path, options = {}) {
  const res = await fetch(path, { credentials: "same-origin", ...options });
  let body = null;
  const ct = res.headers.get("content-type") || "";
  if (ct.includes("application/json")) body = await res.json();
  return { res, body };
}

function showAuth() {
  $("auth-view").hidden = false;
  $("app-view").hidden = true;
}

function showApp() {
  $("auth-view").hidden = true;
  $("app-view").hidden = false;
}

function formatSize(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

function formatExpiry(ts) {
  return ts ? new Date(ts * 1000).toLocaleString() : "永不过期";
}

async function loadFiles() {
  const { res, body } = await api("/api/files");
  if (res.status !== 200) {
    showAuth();
    return;
  }
  files = body;
  const tbody = $("files");
  tbody.replaceChildren();
  if (files.length === 0) {
    const empty = document.createElement("tr");
    const cell = document.createElement("td");
    cell.colSpan = 4;
    cell.className = "empty-cell";
    cell.textContent = "暂无文件";
    empty.append(cell);
    tbody.append(empty);
    return;
  }
  for (const f of files) {
    const tr = document.createElement("tr");

    const name = document.createElement("td");
    name.textContent = f.original_name;

    const size = document.createElement("td");
    size.textContent = formatSize(f.size);

    const expiry = document.createElement("td");
    expiry.textContent = formatExpiry(f.expires_at);

    const actions = document.createElement("td");
    const link = document.createElement("a");
    link.href = `/api/files/${f.id}/download`;
    link.textContent = "下载";
    link.className = "btn btn-small";
    const shareBtn = document.createElement("button");
    shareBtn.type = "button";
    shareBtn.className = "btn btn-small";
    shareBtn.textContent = "分享";
    shareBtn.addEventListener("click", () => openShare(f.id));
    const delBtn = document.createElement("button");
    delBtn.type = "button";
    delBtn.className = "btn btn-small btn-danger";
    delBtn.textContent = "删除";
    delBtn.addEventListener("click", () => deleteFile(f));
    actions.append(link, shareBtn, delBtn);

    tr.append(name, size, expiry, actions);
    tbody.append(tr);
  }
}

async function refresh() {
  const { res, body } = await api("/api/auth/me");
  if (res.status === 200) {
    $("who").textContent = body.username;
    showApp();
    await loadFiles();
  } else {
    showAuth();
  }
}

function setAuthMode(mode) {
  authMode = mode;
  $("auth-submit").textContent = mode === "login" ? "登录" : "注册";
  $("auth-toggle").textContent = mode === "login" ? "注册" : "登录";
  $("auth-error").textContent = "";
}

$("auth-toggle").addEventListener("click", () => {
  setAuthMode(authMode === "login" ? "register" : "login");
});

$("auth-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {
    username: $("username").value,
    password: $("password").value,
  };
  const { res } = await api(`/api/auth/${authMode}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.status === 200 || res.status === 201) {
    $("auth-form").reset();
    $("auth-error").textContent = "";
    await refresh();
  } else if (res.status === 409) {
    $("auth-error").textContent = "用户名已存在";
  } else if (res.status === 401) {
    $("auth-error").textContent = "用户名或密码错误";
  } else {
    $("auth-error").textContent = "操作失败";
  }
});

$("logout").addEventListener("click", async () => {
  await api("/api/auth/logout", { method: "POST" });
  showAuth();
  setAuthMode("login");
});

function updateCustomExpiry() {
  $("expiry-custom").hidden = $("expiry").value !== "custom";
}

$("expiry").addEventListener("change", updateCustomExpiry);

$("upload-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const input = $("file");
  if (!input.files.length) return;
  const fd = new FormData();
  fd.append("file", input.files[0]);
  let expiry = $("expiry").value;
  if (expiry === "custom") expiry = $("expiry-custom").value;
  if (expiry !== "") fd.append("expires_in_seconds", expiry);
  const res = await fetch("/api/files", { method: "POST", body: fd, credentials: "same-origin" });
  if (res.status === 201) {
    $("upload-error").textContent = "";
    e.target.reset();
    updateCustomExpiry();
    await loadFiles();
  } else if (res.status === 413) {
    $("upload-error").textContent = "文件过大";
  } else if (res.status === 401) {
    showAuth();
  } else {
    $("upload-error").textContent = "上传失败";
  }
});

async function deleteFile(f) {
  if (!confirm(`删除 ${f.original_name}?`)) return;
  const { res } = await api(`/api/files/${f.id}`, { method: "DELETE" });
  if (res.status === 204) await loadFiles();
}

function renderShares() {
  const ul = $("shares");
  ul.replaceChildren();
  const file = files.find((f) => f.id === shareFileId);
  if (!file) return;
  for (const s of file.shares) {
    const li = document.createElement("li");
    const link = document.createElement("a");
    link.href = `/s/${s.token}`;
    link.target = "_blank";
    link.textContent = `${location.origin}/s/${s.token}`;
    const meta = document.createElement("span");
    meta.textContent = ` ${s.download_count}${s.max_downloads ? "/" + s.max_downloads : ""}`;
    const revoke = document.createElement("button");
    revoke.type = "button";
    revoke.className = "btn btn-small btn-danger";
    revoke.textContent = "取消分享";
    revoke.addEventListener("click", async () => {
      const { res } = await api(`/api/shares/${s.id}`, { method: "DELETE" });
      if (res.status === 204) {
        await loadFiles();
        renderShares();
      }
    });
    li.append(link, meta, revoke);
    ul.append(li);
  }
}

function openShare(fileId) {
  shareFileId = fileId;
  $("share-error").textContent = "";
  $("share-form").reset();
  renderShares();
  $("share-dialog").showModal();
}

$("share-close").addEventListener("click", () => $("share-dialog").close());

$("share-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const payload = {};
  if ($("share-expiry").value !== "") payload.expires_in_seconds = Number($("share-expiry").value);
  if ($("share-max").value !== "") payload.max_downloads = Number($("share-max").value);
  const { res } = await api(`/api/files/${shareFileId}/shares`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (res.status === 201) {
    $("share-form").reset();
    $("share-error").textContent = "";
    await loadFiles();
    renderShares();
  } else {
    $("share-error").textContent = "创建失败";
  }
});

refresh();
