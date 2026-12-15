<script setup>
import { api } from "../api";

const props = defineProps({ files: { type: Array, required: true } });
const emit = defineEmits(["share", "move", "deleted", "unauthorized"]);

function formatSize(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

function formatExpiry(ts) {
  return ts ? new Date(ts * 1000).toLocaleString() : "永不过期";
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
        <tr><th>文件名</th><th>大小</th><th>过期时间</th><th>操作</th></tr>
      </thead>
      <tbody>
        <tr v-if="!files.length">
          <td colspan="4" class="empty-cell">暂无文件</td>
        </tr>
        <tr v-for="file in files" :key="file.id">
          <td>{{ file.original_name }}</td>
          <td>{{ formatSize(file.size) }}</td>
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
