<script setup>
import { ref } from "vue";
import { api } from "../api";

const props = defineProps({
  breadcrumbs: { type: Array, required: true },
  folders: { type: Array, required: true },
  currentFolderId: { type: String, default: null },
});
const emit = defineEmits(["open", "root", "created", "deleted"]);

const newName = ref("");
const error = ref("");

async function createFolder() {
  error.value = "";
  const name = newName.value.trim();
  if (!name) return;
  const { res } = await api("/api/folders", {
    method: "POST",
    json: { name, parent_id: props.currentFolderId },
  });
  if (res.status === 201) {
    newName.value = "";
    emit("created");
  } else if (res.status === 409) {
    error.value = "文件夹已存在";
  } else if (res.status === 422) {
    error.value = "名称不合法";
  } else {
    error.value = "创建失败";
  }
}

async function deleteFolder(folder) {
  if (!confirm(`删除文件夹 ${folder.name} 及其中所有文件?`)) return;
  const { res } = await api(`/api/folders/${folder.id}`, { method: "DELETE" });
  if (res.status === 204) emit("deleted");
}
</script>

<template>
  <section class="panel folder-bar">
    <nav class="breadcrumbs" aria-label="路径">
      <button type="button" class="link-btn" @click="$emit('root')">根目录</button>
      <template v-for="crumb in breadcrumbs" :key="crumb.id">
        <span class="crumb-sep">/</span>
        <button type="button" class="link-btn" @click="$emit('open', crumb.id)">{{ crumb.name }}</button>
      </template>
    </nav>

    <form class="folder-create" @submit.prevent="createFolder">
      <label class="field-inline">新建文件夹
        <input v-model="newName" maxlength="100" placeholder="名称">
      </label>
      <button type="submit" class="btn btn-primary">创建</button>
    </form>
    <p class="error">{{ error }}</p>

    <ul v-if="folders.length" class="folder-list">
      <li v-for="folder in folders" :key="folder.id" class="folder-card">
        <button type="button" class="folder-open" @click="$emit('open', folder.id)">
          <span class="folder-icon" aria-hidden="true">▸</span>
          <span>{{ folder.name }}</span>
        </button>
        <button type="button" class="btn btn-small btn-danger" @click="deleteFolder(folder)">删除</button>
      </li>
    </ul>
  </section>
</template>
