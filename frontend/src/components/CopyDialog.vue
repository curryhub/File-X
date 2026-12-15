<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ item: { type: Object, required: true } });
const emit = defineEmits(["close", "copied"]);

const dialogEl = ref(null);
const folders = ref([]);
const target = ref("");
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

async function copyItem() {
  error.value = "";
  const { res } = props.item.type === "folder"
    ? await api(`/api/folders/${props.item.id}/copy`, { method: "POST", json: { parent_id: target.value || null } })
    : await api(`/api/files/${props.item.id}/copy`, { method: "POST", json: { folder_id: target.value || null } });
  if (res.status === 201) {
    emit("copied");
    dialogEl.value.close();
  } else if (res.status === 409) {
    error.value = "目标位置已存在同名文件夹";
  } else if (res.status === 413) {
    error.value = "超出存储配额";
  } else {
    error.value = "复制失败";
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="dialog" @close="$emit('close')">
    <h2 class="dialog-title">复制</h2>
    <form class="move-form" @submit.prevent="copyItem">
      <label class="field">目标文件夹
        <select v-model="target">
          <option value="">根目录</option>
          <option v-for="folder in folders" :key="folder.id" :value="folder.id">
            {{ "　".repeat(folder.depth) }}{{ folder.name }}
          </option>
        </select>
      </label>
      <div class="button-row">
        <button type="submit" class="btn btn-primary">复制</button>
        <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
      </div>
    </form>
    <p class="error">{{ error }}</p>
  </dialog>
</template>
