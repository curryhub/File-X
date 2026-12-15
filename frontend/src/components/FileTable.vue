<script setup>
import { api } from "../api";

const props = defineProps({
  folders: { type: Array, required: true },
  files: { type: Array, required: true },
});
const emit = defineEmits(["open", "share", "move", "deleted", "unauthorized"]);

function formatSize(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

function formatTime(ts) {
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function formatExpiry(ts) {
  return ts ? formatTime(ts) : "永不过期";
}

async function deleteFolder(folder) {
  if (!confirm(`删除文件夹 ${folder.name} 及其中所有文件?`)) return;
  const { res } = await api(`/api/folders/${folder.id}`, { method: "DELETE" });
  if (res.status === 204) emit("deleted");
  else if (res.status === 401) emit("unauthorized");
}

async function deleteFile(file) {
  if (!confirm(`删除 ${file.original_name}?`)) return;
  const { res } = await api(`/api/files/${file.id}`, { method: "DELETE" });
  if (res.status === 204) emit("deleted");
  else if (res.status === 401) emit("unauthorized");
}
</script>

<template>
  <div class="table-wrapper" tabindex="0" role="region" aria-label="文件列表">
    <table>
      <thead>
        <tr><th>文件名</th><th>大小</th><th>上传时间</th><th>过期时间</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-if="!folders.length && !files.length">
          <td colspan="5" class="empty-cell">暂无文件</td>
        </tr>
        <tr v-for="folder in folders" :key="folder.id">
          <td>
            <button type="button" class="folder-link" @click="$emit('open', folder.id)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
              </svg>
              {{ folder.name }}
            </button>
          </td>
          <td>—</td>
          <td>{{ formatTime(folder.created_at) }}</td>
          <td>—</td>
          <td class="action-cell">
            <button type="button" class="btn btn-icon" aria-label="打开" title="打开" @click="$emit('open', folder.id)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>
                <path d="M10 17l5-5-5-5"/>
                <path d="M15 12H3"/>
              </svg>
            </button>
            <button type="button" class="btn btn-icon btn-icon-danger" aria-label="删除" title="删除" @click="deleteFolder(folder)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 6h18"/>
                <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>
                <path d="M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/>
                <path d="M10 11v6M14 11v6"/>
              </svg>
            </button>
          </td>
        </tr>
        <tr v-for="file in files" :key="file.id">
          <td>{{ file.original_name }}</td>
          <td>{{ formatSize(file.size) }}</td>
          <td>{{ formatTime(file.created_at) }}</td>
          <td>{{ formatExpiry(file.expires_at) }}</td>
          <td class="action-cell">
            <a class="btn btn-icon" :href="`/api/files/${file.id}/download`" aria-label="下载" title="下载">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M12 3v12"/>
                <path d="M7 10l5 5 5-5"/>
                <path d="M5 21h14"/>
              </svg>
            </a>
            <button type="button" class="btn btn-icon" aria-label="分享" title="分享" @click="$emit('share', file)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <circle cx="18" cy="5" r="3"/>
                <circle cx="6" cy="12" r="3"/>
                <circle cx="18" cy="19" r="3"/>
                <path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/>
              </svg>
            </button>
            <button type="button" class="btn btn-icon" aria-label="移动" title="移动" @click="$emit('move', file)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                <path d="M10 13h5"/>
                <path d="M13 10l3 3-3 3"/>
              </svg>
            </button>
            <button type="button" class="btn btn-icon btn-icon-danger" aria-label="删除" title="删除" @click="deleteFile(file)">
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 6h18"/>
                <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>
                <path d="M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/>
                <path d="M10 11v6M14 11v6"/>
              </svg>
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
