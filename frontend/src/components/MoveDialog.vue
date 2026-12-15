<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ files: { type: Array, required: true } });
const emit = defineEmits(["close", "moved"]);

const dialogEl = ref(null);
const folders = ref([]);
const target = ref(props.files.length === 1 ? props.files[0].folder_id || "" : "");
const error = ref("");

async function loadTree(parentId = null, depth = 0) {
  const path = parentId ? `/api/folders?parent_id=${parentId}` : "/api/folders";
  const { res, data } = await api(path);
  if (res.status !== 200) return;
  for (const folder of data) {
    folders.value.push({ ...folder, depth });
    await loadTree(folder.id, depth + 1);
  }
}

onMounted(async () => {
  await loadTree();
  dialogEl.value.showModal();
});

async function moveFiles() {
  error.value = "";
  const { res } = await api("/api/files/batch/move", {
    method: "POST",
    json: { ids: props.files.map((f) => f.id), folder_id: target.value || null },
  });
  if (res.status === 200) {
    emit("moved");
    dialogEl.value.close();
  } else {
    error.value = "移动失败";
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="dialog" @close="$emit('close')">
    <h2 class="dialog-title">移动</h2>
    <form class="move-form" @submit.prevent="moveFiles">
      <label class="field">目标文件夹
        <select v-model="target">
          <option value="">根目录</option>
          <option v-for="folder in folders" :key="folder.id" :value="folder.id">
            {{ "　".repeat(folder.depth) }}{{ folder.name }}
          </option>
        </select>
      </label>
      <div class="button-row">
        <button type="submit" class="btn btn-primary">移动</button>
        <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
      </div>
    </form>
    <p class="error">{{ error }}</p>
  </dialog>
</template>
