<script setup>
import { ref } from "vue";
import { uploadFile } from "../api";

const props = defineProps({ folderId: { type: String, default: null } });
const emit = defineEmits(["uploaded", "unauthorized"]);

const dialogEl = ref(null);
const fileInput = ref(null);
const selectedFiles = ref([]);
const dragActive = ref(false);
const expiry = ref("");
const customMinutes = ref("");
const progress = ref(null);
const uploading = ref(false);
const error = ref("");

function open() {
  selectedFiles.value = [];
  dragActive.value = false;
  expiry.value = "";
  customMinutes.value = "";
  progress.value = null;
  error.value = "";
  dialogEl.value.showModal();
}

function close() {
  if (!uploading.value) dialogEl.value.close();
}

function chooseFile() {
  fileInput.value.click();
}

function onPick(event) {
  const files = Array.from(event.target.files || []);
  if (files.length) {
    selectedFiles.value = files;
    error.value = "";
  }
}

function onDrop(event) {
  dragActive.value = false;
  const files = Array.from(event.dataTransfer?.files || []);
  if (files.length) {
    selectedFiles.value = files;
    error.value = "";
  }
}

async function upload() {
  if (!selectedFiles.value.length || uploading.value) return;
  error.value = "";
  let expiresInSeconds;
  if (expiry.value === "custom") {
    expiresInSeconds = customMinutes.value === "" ? "" : Number(customMinutes.value) * 60;
  } else if (expiry.value !== "") {
    expiresInSeconds = Number(expiry.value);
  }
  uploading.value = true;
  let failed = false;
  try {
    for (const file of selectedFiles.value) {
      progress.value = 0;
      try {
        const { status } = await uploadFile(file, {
          expiresInSeconds,
          folderId: props.folderId,
          onProgress: (pct) => { progress.value = pct; },
        });
        if (status === 201) continue;
        if (status === 401) {
          dialogEl.value.close();
          emit("unauthorized");
          return;
        }
        error.value = status === 413 ? "文件过大" : status === 422 ? "参数错误" : "上传失败";
        failed = true;
        break;
      } catch {
        error.value = "上传失败";
        failed = true;
        break;
      }
    }
    if (!failed) {
      progress.value = null;
      dialogEl.value.close();
      emit("uploaded");
    }
  } finally {
    uploading.value = false;
    if (failed) progress.value = null;
  }
}
</script>

<template>
  <button type="button" class="btn btn-ink" @click="open">
    <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
      <path d="M12 5v14M5 12h14"/>
    </svg>
    上传文件
  </button>
  <dialog ref="dialogEl" class="dialog" @cancel="uploading && $event.preventDefault()">
    <h2 class="dialog-title">上传文件</h2>
    <div
      class="dropzone"
      :class="{ active: dragActive }"
      @dragover.prevent="dragActive = true"
      @dragleave.prevent="dragActive = false"
      @drop.prevent="onDrop"
    >
      <span class="dropzone-text">拖入文件</span>
      <button type="button" class="btn" @click="chooseFile">选择文件</button>
      <input
        ref="fileInput"
        type="file"
        class="visually-hidden"
        tabindex="-1"
        aria-hidden="true"
        multiple
        @change="onPick"
      >
      <span v-if="selectedFiles.length" class="selected-file">{{ selectedFiles.map((f) => f.name).join("、") }}</span>
    </div>
    <form class="upload-options" @submit.prevent="upload">
      <label class="field-inline">过期
        <select v-model="expiry" :disabled="uploading">
          <option value="">默认</option>
          <option value="3600">1 小时</option>
          <option value="86400">1 天</option>
          <option value="604800">7 天</option>
          <option value="custom">自定义(分钟)</option>
        </select>
      </label>
      <input
        v-if="expiry === 'custom'"
        v-model="customMinutes"
        type="number"
        min="0"
        placeholder="分钟"
        :disabled="uploading"
      >
      <div v-if="progress !== null" id="upload-progress" class="upload-progress">
        <progress max="100" :value="progress" aria-label="上传进度"></progress>
        <span class="progress-text">{{ progress }}%</span>
      </div>
      <p class="error">{{ error }}</p>
      <div class="button-row">
        <button type="submit" class="btn btn-primary" :disabled="!selectedFiles.length || uploading">上传</button>
        <button type="button" class="btn" :disabled="uploading" @click="close">关闭</button>
      </div>
    </form>
  </dialog>
</template>
