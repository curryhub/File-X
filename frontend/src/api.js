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

let refreshPromise = null;

export async function refreshAccessToken() {
  if (refreshPromise) return refreshPromise;
  refreshPromise = (async () => {
    try {
      await ensureCsrf();
      const res = await fetch("/api/auth/refresh", {
        method: "POST",
        credentials: "same-origin",
        headers: { "X-CSRF-Token": getCookie("csrf_token") },
      });
      return res.ok;
    } catch {
      return false;
    } finally {
      refreshPromise = null;
    }
  })();
  return refreshPromise;
}

const NO_REFRESH_PATHS = new Set([
  "/api/auth/login",
  "/api/auth/register",
  "/api/auth/refresh",
  "/api/auth/logout",
  "/api/auth/csrf",
]);

async function requestOnce(path, options = {}) {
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

export async function api(path, options = {}) {
  const result = await requestOnce(path, options);
  if (result.res.status === 401 && !options._retried && !NO_REFRESH_PATHS.has(path)) {
    if (await refreshAccessToken()) {
      return api(path, { ...options, _retried: true });
    }
  }
  return result;
}

export async function uploadFile(file, options = {}) {
  await ensureCsrf();
  return uploadOnce(file, options);
}

function uploadOnce(file, { expiresInSeconds, folderId, onProgress, _retried = false } = {}) {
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
    xhr.addEventListener("load", async () => {
      let data = null;
      try {
        data = JSON.parse(xhr.responseText);
      } catch {
        data = null;
      }
      if (xhr.status === 401 && !_retried) {
        if (await refreshAccessToken()) {
          try {
            resolve(
              await uploadFile(file, { expiresInSeconds, folderId, onProgress, _retried: true })
            );
            return;
          } catch (err) {
            reject(err);
            return;
          }
        }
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
