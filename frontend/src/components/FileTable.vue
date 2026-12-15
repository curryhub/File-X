<script setup>
import { computed, ref } from "vue";
import { api } from "../api";

const props = defineProps({
  folders: { type: Array, required: true },
  files: { type: Array, required: true },
  selectedIds: { type: Array, default: () => [] },
});
const emit = defineEmits([
  "update:selectedIds",
  "open",
  "share",
  "move",
  "rename",
  "copy",
  "preview",
  "deleted",
  "unauthorized",
]);

let savedSort = null;
try {
  savedSort = JSON.parse(localStorage.getItem("filex.sort") || "null");
} catch {
  savedSort = null;
}
const sortKey = ref(savedSort?.key || null);
const sortDir = ref(savedSort?.dir === "desc" ? "desc" : "asc");

const columns = [
  { key: "name", label: "文件名" },
  { key: "size", label: "大小" },
  { key: "fileType", label: "类型" },
  { key: "created_at", label: "上传时间" },
  { key: "expires_at", label: "过期时间" },
];

const TYPE_MAP = {
  image: ["png", "jpg", "jpeg", "gif", "webp", "bmp", "svg", "ico", "heic", "avif"],
  video: ["mp4", "mkv", "mov", "avi", "webm", "flv", "m4v", "wmv"],
  audio: ["mp3", "wav", "flac", "aac", "ogg", "m4a"],
  document: ["pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "txt", "md", "csv", "rtf"],
  archive: ["zip", "rar", "7z", "tar", "gz", "bz2", "xz"],
  code: ["js", "ts", "jsx", "tsx", "py", "java", "go", "c", "cpp", "h", "html", "css", "json", "xml", "yaml", "yml", "sh", "sql"],
  app: ["apk", "ipa", "exe", "msi", "dmg", "deb", "rpm"],
};

function detectType(name, contentType) {
  if (name.includes(".")) {
    const ext = name.split(".").pop().toLowerCase();
    const found = Object.entries(TYPE_MAP).find(([, list]) => list.includes(ext));
    if (found) {
      const labels = {
        image: "图片",
        video: "视频",
        audio: "音频",
        document: "文档",
        archive: "压缩包",
        code: "代码",
        app: "安装包",
      };
      return labels[found[0]];
    }
  }
  const ct = (contentType || "").toLowerCase();
  if (ct.startsWith("image/")) return "图片";
  if (ct.startsWith("video/")) return "视频";
  if (ct.startsWith("audio/")) return "音频";
  if (ct.startsWith("text/") || ct === "application/pdf") return "文档";
  if (ct.includes("zip") || ct.includes("compressed") || ct.includes("tar")) return "压缩包";
  return "其他";
}

const rows = computed(() => {
  const folderRows = props.folders.map((folder) => ({
    type: "folder",
    id: folder.id,
    name: folder.name,
    size: null,
    fileType: "文件夹",
    created_at: folder.created_at,
    expires_at: null,
    data: folder,
  }));
  const fileRows = props.files.map((file) => ({
    type: "file",
    id: file.id,
    name: file.original_name,
    size: file.size,
    fileType: detectType(file.original_name, file.content_type),
    created_at: file.created_at,
    expires_at: file.expires_at,
    data: file,
  }));
  const list = [...folderRows, ...fileRows];
  if (!sortKey.value) return list;
  const key = sortKey.value;
  const dir = sortDir.value === "asc" ? 1 : -1;
  return [...list].sort((a, b) => {
    const va = key === "name" ? a.name : a[key];
    const vb = key === "name" ? b.name : b[key];
    const aNull = va === null || va === undefined;
    const bNull = vb === null || vb === undefined;
    if (aNull && bNull) return 0;
    if (aNull) return 1;
    if (bNull) return -1;
    if (va === vb) return 0;
    const cmp = typeof va === "string" ? va.localeCompare(vb) : va < vb ? -1 : 1;
    return cmp * dir;
  });
});

const selectedSet = computed(() => new Set(props.selectedIds));
const allIds = computed(() => [
  ...props.folders.map((folder) => folder.id),
  ...props.files.map((file) => file.id),
]);
const allSelected = computed(
  () => allIds.value.length > 0 && allIds.value.every((id) => selectedSet.value.has(id))
);
const someSelected = computed(
  () => props.selectedIds.length > 0 && !allSelected.value
);

function toggleSort(key) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === "asc" ? "desc" : "asc";
  } else {
    sortKey.value = key;
    sortDir.value = "asc";
  }
  try {
    localStorage.setItem(
      "filex.sort",
      JSON.stringify({ key: sortKey.value, dir: sortDir.value })
    );
  } catch {
    // ignore storage errors
  }
}

function toggleAll(event) {
  emit("update:selectedIds", event.target.checked ? [...allIds.value] : []);
}

function toggleOne(id, checked) {
  const next = new Set(props.selectedIds);
  if (checked) next.add(id);
  else next.delete(id);
  emit("update:selectedIds", [...next]);
}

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
        <tr>
          <th class="check-cell">
            <input
              type="checkbox"
              :checked="allSelected"
              :indeterminate.prop="someSelected"
              aria-label="全选"
              @change="toggleAll"
            >
          </th>
          <th v-for="col in columns" :key="col.key">
            <button
              type="button"
              class="sort-trigger"
              :class="{ active: sortKey === col.key }"
              @click="toggleSort(col.key)"
            >
              {{ col.label }}
              <span class="sort-icon" :class="sortKey === col.key ? sortDir : ''" aria-hidden="true">
                <svg viewBox="0 0 10 14" width="8" height="12">
                  <path class="up" d="M5 1l3.5 4H1.5z"/>
                  <path class="down" d="M5 13L1.5 9h7z"/>
                </svg>
              </span>
            </button>
          </th>
          <th><span class="visually-hidden">操作</span></th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="!rows.length">
          <td colspan="7" class="empty-cell">暂无文件</td>
        </tr>
        <tr v-for="row in rows" :key="`${row.type}:${row.id}`">
          <td class="check-cell">
            <input
              type="checkbox"
              class="row-check"
              :checked="selectedSet.has(row.id)"
              :aria-label="`选择 ${row.name}`"
              @change="toggleOne(row.id, $event.target.checked)"
            >
          </td>
          <td class="name-cell" :title="row.name">
            <button
              v-if="row.type === 'folder'"
              type="button"
              class="folder-link"
              @click="$emit('open', row.id)"
            >
              <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
              </svg>
              <span class="cell-ellipsis">{{ row.name }}</span>
            </button>
            <span v-else class="cell-ellipsis">{{ row.name }}</span>
          </td>
          <td>{{ row.size === null ? "—" : formatSize(row.size) }}</td>
          <td>{{ row.fileType }}</td>
          <td>{{ formatTime(row.created_at) }}</td>
          <td>{{ row.type === "folder" ? "—" : formatExpiry(row.expires_at) }}</td>
          <td class="action-cell">
            <template v-if="row.type === 'folder'">
              <button type="button" class="btn btn-icon" aria-label="打开" title="打开" @click="$emit('open', row.id)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M15 3h4a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2h-4"/>
                  <path d="M10 17l5-5-5-5"/>
                  <path d="M15 12H3"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon" aria-label="重命名" title="重命名" @click="$emit('rename', { type: 'folder', id: row.id, name: row.name })">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M4 20h4l10-10-4-4L4 16z"/>
                  <path d="M13.5 6.5l4 4"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon" aria-label="复制" title="复制" @click="$emit('copy', { type: 'folder', id: row.id, name: row.name })">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <rect x="9" y="9" width="11" height="11" rx="2"/>
                  <path d="M5 15V6a2 2 0 0 1 2-2h9"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon btn-icon-danger" aria-label="删除" title="删除" @click="deleteFolder(row.data)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M3 6h18"/>
                  <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>
                  <path d="M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/>
                  <path d="M10 11v6M14 11v6"/>
                </svg>
              </button>
            </template>
            <template v-else>
              <button type="button" class="btn btn-icon" aria-label="预览" title="预览" @click="$emit('preview', row.data)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z"/>
                  <circle cx="12" cy="12" r="3"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon" aria-label="重命名" title="重命名" @click="$emit('rename', { type: 'file', id: row.id, name: row.name })">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M4 20h4l10-10-4-4L4 16z"/>
                  <path d="M13.5 6.5l4 4"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon" aria-label="复制" title="复制" @click="$emit('copy', { type: 'file', id: row.id, name: row.name })">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <rect x="9" y="9" width="11" height="11" rx="2"/>
                  <path d="M5 15V6a2 2 0 0 1 2-2h9"/>
                </svg>
              </button>
              <a class="btn btn-icon" :href="`/api/files/${row.id}/download`" aria-label="下载" title="下载">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M12 3v12"/>
                  <path d="M7 10l5 5 5-5"/>
                  <path d="M5 21h14"/>
                </svg>
              </a>
              <button type="button" class="btn btn-icon" aria-label="分享" title="分享" @click="$emit('share', row.data)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <circle cx="18" cy="5" r="3"/>
                  <circle cx="6" cy="12" r="3"/>
                  <circle cx="18" cy="19" r="3"/>
                  <path d="M8.6 13.5l6.8 4M15.4 6.5l-6.8 4"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon" aria-label="移动" title="移动" @click="$emit('move', row.data)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
                  <path d="M10 13h5"/>
                  <path d="M13 10l3 3-3 3"/>
                </svg>
              </button>
              <button type="button" class="btn btn-icon btn-icon-danger" aria-label="删除" title="删除" @click="deleteFile(row.data)">
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M3 6h18"/>
                  <path d="M8 6V4a1 1 0 0 1 1-1h6a1 1 0 0 1 1 1v2"/>
                  <path d="M6 6l1 14a2 2 0 0 0 2 2h6a2 2 0 0 0 2-2l1-14"/>
                  <path d="M10 11v6M14 11v6"/>
                </svg>
              </button>
            </template>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
