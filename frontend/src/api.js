export function getCookie(name) {
  const prefix = `${name}=`;
  for (const part of document.cookie.split(";")) {
    const item = part.trim();
    if (item.startsWith(prefix)) {
      return decodeURIComponent(item.slice(prefix.length));
    }
  }
  return "";
}

export async function ensureCsrf() {
  if (!getCookie("csrf_token")) {
    await fetch("/api/auth/csrf", { credentials: "same-origin" });
  }
}

export async function api(path, options = {}) {
  const method = (options.method || "GET").toUpperCase();
  const headers = { ...(options.headers || {}) };
  let body = options.body;
  if (options.json !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(options.json);
  }
  if (!["GET", "HEAD"].includes(method)) {
    await ensureCsrf();
    headers["X-CSRF-Token"] = getCookie("csrf_token");
  }
  const res = await fetch(path, { credentials: "same-origin", method, headers, body });
  let data = null;
  if ((res.headers.get("content-type") || "").includes("application/json")) {
    try {
      data = await res.json();
    } catch {
      data = null;
    }
  }
  return { res, data };
}

export async function uploadFile(file, { expiresInSeconds, folderId, onProgress } = {}) {
  await ensureCsrf();
  return new Promise((resolve, reject) => {
    const fd = new FormData();
    fd.append("file", file);
    if (expiresInSeconds !== undefined && expiresInSeconds !== null && expiresInSeconds !== "") {
      fd.append("expires_in_seconds", String(expiresInSeconds));
    }
    if (folderId) fd.append("folder_id", folderId);
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/files");
    xhr.withCredentials = true;
    xhr.setRequestHeader("X-CSRF-Token", getCookie("csrf_token"));
    xhr.upload.addEventListener("progress", (ev) => {
      if (ev.lengthComputable && onProgress) {
        onProgress(Math.round((ev.loaded / ev.total) * 100));
      }
    });
    xhr.addEventListener("load", () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      resolve({ status: xhr.status, data });
    });
    xhr.addEventListener("error", () => reject(new Error("network")));
    xhr.addEventListener("abort", () => reject(new Error("abort")));
    xhr.send(fd);
  });
}


export async function downloadBatch(ids, folderIds = []) {
  await ensureCsrf();
  const res = await fetch("/api/files/batch/download", {
    method: "POST",
    credentials: "same-origin",
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Token": getCookie("csrf_token"),
    },
    body: JSON.stringify({ ids, folder_ids: folderIds }),
  });
  if (!res.ok) return res.status;
  const blob = await res.blob();
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = "files.zip";
  document.body.append(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
  return res.status;
}
