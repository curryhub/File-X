<script setup>
import { ref } from "vue";
import { uploadFile } from "../api";

const props = defineProps({ folderId: { type: String, default: null } });
const emit = defineEmits(["uploaded", "unauthorized"]);

const fileInput = ref(null);
const expiry = ref("");
const customMinutes = ref("");
const progress = ref(null);
const uploading = ref(false);
const error = ref("");

async function submit() {
  error.value = "";
  if (!fileInput.value || !fileInput.value.files.length) return;
  let expiresInSeconds;
  if (expiry.value === "custom") {
    expiresInSeconds = customMinutes.value === "" ? "" : Number(customMinutes.value) * 60;
  } else if (expiry.value !== "") {
    expiresInSeconds = Number(expiry.value);
  }
  uploading.value = true;
  progress.value = 0;
  try {
    const { status } = await uploadFile(fileInput.value.files[0], {
      expiresInSeconds,
      folderId: props.folderId,
      onProgress: (pct) => { progress.value = pct; },
    });
    if (status === 201) {
      fileInput.value.value = "";
      expiry.value = "";
      customMinutes.value = "";
      emit("uploaded");
    } else if (status === 413) {
      error.value = "文件过大";
    } else if (status === 401) {
      emit("unauthorized");
    } else {
      error.value = "上传失败";
    }
  } catch {
    error.value = "上传失败";
  } finally {
    uploading.value = false;
    progress.value = null;
  }
}
</script>

<template>
  <form class="upload-form" @submit.prevent="submit">
    <input ref="fileInput" type="file" name="file" required>
    <label class="field-inline">过期
      <select v-model="expiry">
        <option value="">默认</option>
        <option value="3600">1 小时</option>
        <option value="86400">1 天</option>
        <option value="604800">7 天</option>
        <option value="custom">自定义(分钟)</option>
      </select>
    </label>
    <input v-if="expiry === 'custom'" v-model="customMinutes" type="number" min="0" placeholder="分钟">
    <button type="submit" class="btn btn-primary" :disabled="uploading">上传</button>
    <div v-if="progress !== null" id="upload-progress" class="upload-progress">
      <progress max="100" :value="progress" aria-label="上传进度"></progress>
      <span class="progress-text">{{ progress }}%</span>
    </div>
    <p class="error">{{ error }}</p>
  </form>
</template>
