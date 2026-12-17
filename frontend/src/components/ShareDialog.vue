<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";
import DownloadCommandDialog from "./DownloadCommandDialog.vue";

const props = defineProps({ file: { type: Object, required: true } });
const emit = defineEmits(["close", "updated"]);

const dialogEl = ref(null);
const shares = ref([...(props.file.shares || [])]);
const commandShare = ref(null);
const expiryMinutes = ref("10");
const maxDownloads = ref("1");
const password = ref("");
const error = ref("");
const copiedId = ref("");

onMounted(() => {
  dialogEl.value.showModal();
});

function formatTime(ts) {
  if (!ts) return "永久";
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function createShare() {
  error.value = "";
  const payload = {};
  if (expiryMinutes.value !== "") {
    payload.expires_in_seconds = Math.round(Number(expiryMinutes.value) * 60);
  }
  if (maxDownloads.value !== "") payload.max_downloads = Number(maxDownloads.value);
  if (password.value.trim() !== "") payload.password = password.value.trim();
  const { res, data } = await api(`/api/files/${props.file.id}/shares`, { method: "POST", json: payload });
  if (res.status === 201) {
    shares.value.unshift(data);
    expiryMinutes.value = "10";
    maxDownloads.value = "1";
    password.value = "";
    emit("updated");
  } else {
    error.value = "创建失败";
  }
}

async function revokeShare(share) {
  const { res } = await api(`/api/shares/${share.id}`, { method: "DELETE" });
  if (res.status === 204) {
    shares.value = shares.value.filter((s) => s.id !== share.id);
    emit("updated");
  }
}

function shareUrl(share) {
  return `${location.origin}/s/${share.token}`;
}

async function copyLink(share) {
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
</script>

<template>
  <dialog ref="dialogEl" class="dialog" @close="$emit('close')">
    <h2 class="dialog-title">分享</h2>
    <form class="share-form" @submit.prevent="createShare">
      <label class="field">链接有效期(分钟)<input v-model="expiryMinutes" type="number" min="1" step="1"></label>
      <label class="field">下载次数<input v-model="maxDownloads" type="number" min="1" step="1"></label>
      <label class="field">访问密码<input v-model="password" type="text" maxlength="128" autocomplete="off"></label>
      <div class="button-row">
        <button type="submit" class="btn btn-primary">创建分享</button>
        <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
      </div>
    </form>
    <p class="error">{{ error }}</p>
    <ul class="share-list">
      <li v-for="share in shares" :key="share.id">
        <a :href="`/s/${share.token}`" :title="shareUrl(share)" target="_blank" rel="noopener">{{ shareUrl(share) }}</a>
        <span>{{ formatTime(share.expires_at) }}</span>
        <span>{{ share.download_count }}{{ share.max_downloads ? "/" + share.max_downloads : "" }}</span>
        <span v-if="share.has_password || share.has_password === 1">有密码</span>
        <button type="button" class="btn btn-small" @click="copyLink(share)">
          {{ copiedId === share.id ? "已复制" : "复制链接" }}
        </button>
        <button type="button" class="btn btn-small" @click="commandShare = share">下载命令</button>
        <button type="button" class="btn btn-small btn-danger" @click="revokeShare(share)">取消分享</button>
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
