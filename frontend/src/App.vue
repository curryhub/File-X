<script setup>
import { onMounted, ref } from "vue";
import { api, downloadBatch } from "./api";
import AuthView from "./components/AuthView.vue";
import AppHeader from "./components/AppHeader.vue";
import FolderBar from "./components/FolderBar.vue";
import UploadForm from "./components/UploadForm.vue";
import FileTable from "./components/FileTable.vue";
import ShareDialog from "./components/ShareDialog.vue";
import MoveDialog from "./components/MoveDialog.vue";
import SettingsDialog from "./components/SettingsDialog.vue";
import AdminPanel from "./components/AdminPanel.vue";

const user = ref(null);
const currentFolderId = ref(null);
const breadcrumbs = ref([]);
const folders = ref([]);
const files = ref([]);
const shareFile = ref(null);
const moveTargets = ref({ files: [], folders: [] });
const selectedIds = ref([]);
const settingsOpen = ref(false);
const adminOpen = ref(false);

async function loadFolder(id = currentFolderId.value) {
  if (id) {
    const { res, data } = await api(`/api/folders/${id}`);
    if (res.status === 401) {
      user.value = null;
      return;
    }
    if (res.status === 404) {
      await loadFolder(null);
      return;
    }
    if (res.status !== 200) return;
    currentFolderId.value = id;
    breadcrumbs.value = data.breadcrumbs;
    folders.value = data.folders;
    files.value = data.files;
    selectedIds.value = [];
  } else {
    const [foldersRes, filesRes] = await Promise.all([api("/api/folders"), api("/api/files")]);
    if (foldersRes.res.status === 401) {
      user.value = null;
      return;
    }
    currentFolderId.value = null;
    breadcrumbs.value = [];
    folders.value = foldersRes.data || [];
    files.value = filesRes.data || [];
    selectedIds.value = [];
  }
}

async function refresh() {
  const { res, data } = await api("/api/auth/me");
  if (res.status === 200) {
    user.value = data;
    await loadFolder(null);
  } else {
    user.value = null;
  }
}

async function logout() {
  await api("/api/auth/logout", { method: "POST" });
  user.value = null;
  shareFile.value = null;
  moveTargets.value = { files: [], folders: [] };
  selectedIds.value = [];
}

function selectedSplit() {
  const fileIds = files.value.filter((f) => selectedIds.value.includes(f.id)).map((f) => f.id);
  const folderIds = folders.value.filter((f) => selectedIds.value.includes(f.id)).map((f) => f.id);
  return { fileIds, folderIds };
}

async function downloadSelected() {
  const { fileIds, folderIds } = selectedSplit();
  const status = await downloadBatch(fileIds, folderIds);
  if (status === 401) user.value = null;
}

function moveSelected() {
  const { fileIds, folderIds } = selectedSplit();
  moveTargets.value = {
    files: files.value.filter((f) => fileIds.includes(f.id)),
    folders: folders.value.filter((f) => folderIds.includes(f.id)),
  };
}

async function deleteSelected() {
  const { fileIds, folderIds } = selectedSplit();
  const total = fileIds.length + folderIds.length;
  if (!total) return;
  if (!confirm(`删除选中的 ${total} 项?`)) return;
  const { res } = await api("/api/files/batch/delete", {
    method: "POST",
    json: { ids: fileIds, folder_ids: folderIds },
  });
  if (res.status === 200) await loadFolder(currentFolderId.value);
  else if (res.status === 401) user.value = null;
}

async function reloadAfterShare() {
  await loadFolder(currentFolderId.value);
  if (shareFile.value) {
    const updated = files.value.find((f) => f.id === shareFile.value.id);
    if (updated) shareFile.value = updated;
  }
}

onMounted(refresh);
</script>

<template>
  <main>
    <AuthView v-if="!user" @authenticated="refresh" />
    <section v-else id="app-view">
      <AppHeader
        :username="user.username"
        :is-admin="user.is_admin"
        @logout="logout"
        @open-settings="settingsOpen = true"
        @open-admin="adminOpen = true"
      />
      <section class="folder-panel">
        <FolderBar
          :breadcrumbs="breadcrumbs"
          :current-folder-id="currentFolderId"
          @open="loadFolder"
          @root="loadFolder(null)"
          @created="loadFolder(currentFolderId)"
        >
          <template #actions>
            <UploadForm
              :folder-id="currentFolderId"
              @uploaded="loadFolder(currentFolderId)"
              @unauthorized="user = null"
            />
          </template>
        </FolderBar>
      </section>
      <section class="panel table-panel">
        <div v-if="selectedIds.length" class="batch-bar">
          <span class="batch-count">已选 {{ selectedIds.length }} 项</span>
          <button type="button" class="btn btn-small" @click="downloadSelected">下载</button>
          <button type="button" class="btn btn-small" @click="moveSelected">移动</button>
          <button type="button" class="btn btn-small btn-danger" @click="deleteSelected">删除</button>
          <button type="button" class="btn btn-small" @click="selectedIds = []">取消选择</button>
        </div>
        <FileTable
          v-model:selected-ids="selectedIds"
          :folders="folders"
          :files="files"
          @open="loadFolder"
          @share="shareFile = $event"
          @move="moveTargets = { files: [$event], folders: [] }"
          @deleted="loadFolder(currentFolderId)"
          @unauthorized="user = null"
        />
      </section>
      <ShareDialog
        v-if="shareFile"
        :key="shareFile.id"
        :file="shareFile"
        @close="shareFile = null"
        @updated="reloadAfterShare"
      />
      <MoveDialog
        v-if="moveTargets.files.length || moveTargets.folders.length"
        :key="[...moveTargets.files, ...moveTargets.folders].map((item) => item.id).join(',')"
        :files="moveTargets.files"
        :folders="moveTargets.folders"
        @close="moveTargets = { files: [], folders: [] }"
        @moved="moveTargets = { files: [], folders: [] }; loadFolder(currentFolderId)"
      />
      <SettingsDialog
        v-if="settingsOpen"
        @close="settingsOpen = false"
        @username-changed="user.username = $event"
      />
      <AdminPanel
        v-if="adminOpen"
        :current-username="user.username"
        @close="adminOpen = false; loadFolder(currentFolderId)"
      />
    </section>
  </main>
</template>
