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
          <td>
            <button type="button" class="btn btn-small" @click="$emit('open', folder.id)">打开</button>
            <button type="button" class="btn btn-small btn-danger" @click="deleteFolder(folder)">删除</button>
          </td>
        </tr>
        <tr v-for="file in files" :key="file.id">
          <td>{{ file.original_name }}</td>
          <td>{{ formatSize(file.size) }}</td>
          <td>{{ formatTime(file.created_at) }}</td>
          <td>{{ formatExpiry(file.expires_at) }}</td>
          <td>
            <a class="btn btn-small" :href="`/api/files/${file.id}/download`">下载</a>
            <button type="button" class="btn btn-small" @click="$emit('share', file)">分享</button>
            <button type="button" class="btn btn-small" @click="$emit('move', file)">移动</button>
            <button type="button" class="btn btn-small btn-danger" @click="deleteFile(file)">删除</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
