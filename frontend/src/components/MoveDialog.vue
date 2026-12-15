<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({
  files: { type: Array, default: () => [] },
  folders: { type: Array, default: () => [] },
});
const emit = defineEmits(["close", "moved"]);

const dialogEl = ref(null);
const folders = ref([]);
const error = ref("");

const totalCount = props.files.length + props.folders.length;
let initialTarget = "";
if (totalCount === 1) {
  if (props.files.length === 1) initialTarget = props.files[0].folder_id || "";
  else initialTarget = props.folders[0].parent_id || "";
}
const target = ref(initialTarget);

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

async function moveItems() {
  error.value = "";
  const { res } = await api("/api/files/batch/move", {
    method: "POST",
    json: {
      ids: props.files.map((f) => f.id),
      folder_ids: props.folders.map((f) => f.id),
      folder_id: target.value || null,
    },
  });
  if (res.status === 200) {
    emit("moved");
    dialogEl.value.close();
  } else if (res.status === 409) {
    error.value = "目标文件夹已存在同名文件夹";
  } else if (res.status === 422) {
    error.value = "无法移动到该位置";
  } else {
    error.value = "移动失败";
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="dialog" @close="$emit('close')">
    <h2 class="dialog-title">移动</h2>
    <form class="move-form" @submit.prevent="moveItems">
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
