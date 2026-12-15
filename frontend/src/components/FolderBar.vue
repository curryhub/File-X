<script setup>
import { ref } from "vue";
import { api } from "../api";

const props = defineProps({
  breadcrumbs: { type: Array, required: true },
  folders: { type: Array, required: true },
  currentFolderId: { type: String, default: null },
});
const emit = defineEmits(["open", "root", "created", "deleted"]);

const dialogEl = ref(null);
const newName = ref("");
const dialogError = ref("");
const error = ref("");

function openCreate() {
  newName.value = "";
  dialogError.value = "";
  dialogEl.value.showModal();
}

async function createFolder() {
  dialogError.value = "";
  const name = newName.value.trim();
  if (!name) return;
  const { res } = await api("/api/folders", {
    method: "POST",
    json: { name, parent_id: props.currentFolderId },
  });
  if (res.status === 201) {
    dialogEl.value.close();
    emit("created");
  } else if (res.status === 409) {
    dialogError.value = "文件夹已存在";
  } else if (res.status === 422) {
    dialogError.value = "名称不合法";
  } else {
    dialogError.value = "创建失败";
  }
}

async function deleteFolder(folder) {
  if (!confirm(`删除文件夹 ${folder.name} 及其中所有文件?`)) return;
  error.value = "";
  const { res } = await api(`/api/folders/${folder.id}`, { method: "DELETE" });
  if (res.status === 204) emit("deleted");
  else error.value = "删除失败";
}
</script>

<template>
  <div class="folder-bar">
    <div class="folder-head">
      <nav class="breadcrumbs" aria-label="路径">
        <button type="button" class="link-btn" @click="$emit('root')">文件</button>
        <template v-for="(crumb, index) in breadcrumbs" :key="crumb.id">
          <span class="crumb-sep">/</span>
          <span v-if="index === breadcrumbs.length - 1" class="crumb-current">{{ crumb.name }}</span>
          <button v-else type="button" class="link-btn" @click="$emit('open', crumb.id)">{{ crumb.name }}</button>
        </template>
      </nav>
      <div class="folder-actions">
        <slot name="actions" />
        <button type="button" class="btn" @click="openCreate">
          <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>
            <path d="M12 11v4M10 13h4"/>
          </svg>
          新建文件夹
        </button>
      </div>
    </div>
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

    <dialog ref="dialogEl" class="dialog dialog-small">
      <h2 class="dialog-title">新建文件夹</h2>
      <form class="folder-create" @submit.prevent="createFolder">
        <label class="field">名称<input v-model="newName" maxlength="100" required autofocus></label>
        <p class="error">{{ dialogError }}</p>
        <div class="button-row">
          <button type="submit" class="btn btn-primary">创建</button>
          <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
        </div>
      </form>
    </dialog>
  </div>
</template>
