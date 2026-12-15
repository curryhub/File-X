<script setup>
import { onMounted, ref } from "vue";

const props = defineProps({ file: { type: Object, required: true } });
const emit = defineEmits(["close"]);

const dialogEl = ref(null);
const textContent = ref("");
const error = ref("");
const isImage = (props.file.content_type || "").startsWith("image/");
const isText =
  (props.file.content_type || "").startsWith("text/") ||
  props.file.content_type === "application/json";

onMounted(async () => {
  dialogEl.value.showModal();
  if (isImage) return;
  if (!isText) {
    error.value = "暂不支持预览";
    return;
  }
  try {
    const res = await fetch(`/api/files/${props.file.id}/preview`, {
      credentials: "same-origin",
    });
    if (res.ok) textContent.value = await res.text();
    else error.value = "预览失败";
  } catch {
    error.value = "预览失败";
  }
});
</script>

<template>
  <dialog ref="dialogEl" class="dialog dialog-large" @close="$emit('close')">
    <h2 class="dialog-title preview-title">{{ file.original_name }}</h2>
    <div class="preview-body">
      <img v-if="isImage" class="preview-image" :src="`/api/files/${file.id}/preview`" :alt="file.original_name">
      <pre v-else-if="isText && !error" class="preview-text">{{ textContent }}</pre>
      <p v-if="error" class="error">{{ error }}</p>
    </div>
    <div class="button-row">
      <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
    </div>
  </dialog>
</template>
