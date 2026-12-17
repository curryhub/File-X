<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
import DownloadCommandDialog from "./DownloadCommandDialog.vue";

const emit = defineEmits(["close", "updated"]);

const dialogEl = ref(null);
const shares = ref([]);
const loading = ref(true);
const error = ref("");
const copiedId = ref("");
const commandShare = ref(null);

onMounted(() => {
  dialogEl.value.showModal();
  load();
});

async function load() {
  loading.value = true;
  error.value = "";
  const { res, data } = await api("/api/shares");
  loading.value = false;
  if (res.status === 200) {
    shares.value = data || [];
  } else {
    error.value = "加载失败";
  }
}

function formatTime(ts) {
  if (!ts) return "永久";
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

function shareUrl(share) {
  return `${location.origin}/s/${share.token}`;
}

async function copyLink(share) {
  error.value = "";
  try {
    await navigator.clipboard.writeText(shareUrl(share));
    copiedId.value = share.id;
    setTimeout(() => {
      if (copiedId.value === share.id) copiedId.value = "";
    }, 1500);
  } catch {
    error.value = "复制失败";
  }
}

async function revokeShare(share) {
  error.value = "";
  const { res } = await api(`/api/shares/${share.id}`, { method: "DELETE" });
  if (res.status === 204) {
    shares.value = shares.value.filter((s) => s.id !== share.id);
    emit("updated");
  } else {
    error.value = "取消分享失败";
  }
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="dialog shared-dialog"
    aria-labelledby="shared-title"
    @close="$emit('close')"
  >
    <header class="shared-head">
      <h2 id="shared-title" class="dialog-title">我的分享</h2>
      <button
        type="button"
        class="btn btn-icon cmd-close"
        aria-label="关闭"
        title="关闭"
        @click="dialogEl.close()"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18"/>
        </svg>
      </button>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <p v-else-if="loading" class="shared-empty">加载中…</p>
    <p v-else-if="!shares.length" class="shared-empty">暂无分享</p>
    <ul v-else class="share-list shared-list">
      <li v-for="share in shares" :key="share.id" class="shared-item">
        <div class="shared-file">
          <span class="shared-name" :title="share.original_name">{{ share.original_name }}</span>
          <span class="shared-meta">{{ share.download_count }}{{ share.max_downloads ? "/" + share.max_downloads : "" }} 次 · {{ formatTime(share.expires_at) }}<template v-if="share.has_password"> · 有密码</template></span>
        </div>
        <a class="shared-url" :href="`/s/${share.token}`" :title="shareUrl(share)" target="_blank" rel="noopener">{{ shareUrl(share) }}</a>
        <div class="shared-actions">
          <button type="button" class="btn btn-small" @click="copyLink(share)">
            {{ copiedId === share.id ? "已复制" : "复制链接" }}
          </button>
          <button type="button" class="btn btn-small" @click="commandShare = share">下载命令</button>
          <button type="button" class="btn btn-small btn-danger" @click="revokeShare(share)">取消分享</button>
        </div>
      </li>
    </ul>
    <DownloadCommandDialog
      v-if="commandShare"
      :key="commandShare.id"
      :share="commandShare"
      @close="commandShare = null"
    />
  </dialog>
</template>
