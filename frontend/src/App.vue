<script setup>
import { onMounted, ref } from "vue";
import { api } from "./api";
import AuthView from "./components/AuthView.vue";
import AppHeader from "./components/AppHeader.vue";
import FolderBar from "./components/FolderBar.vue";
import UploadForm from "./components/UploadForm.vue";
import FileTable from "./components/FileTable.vue";
import ShareDialog from "./components/ShareDialog.vue";
import MoveDialog from "./components/MoveDialog.vue";
import SettingsDialog from "./components/SettingsDialog.vue";

const user = ref(null);
const currentFolderId = ref(null);
const breadcrumbs = ref([]);
const folders = ref([]);
const files = ref([]);
const shareFile = ref(null);
const moveFile = ref(null);
const settingsOpen = ref(false);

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
  moveFile.value = null;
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
        @logout="logout"
        @open-settings="settingsOpen = true"
      />
      <section class="panel folder-panel">
        <FolderBar
          :breadcrumbs="breadcrumbs"
          :folders="folders"
          :current-folder-id="currentFolderId"
          @open="loadFolder"
          @root="loadFolder(null)"
          @created="loadFolder(currentFolderId)"
          @deleted="loadFolder(currentFolderId)"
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
        <FileTable
          :files="files"
          @share="shareFile = $event"
          @move="moveFile = $event"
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
        v-if="moveFile"
        :key="moveFile.id"
        :file="moveFile"
        @close="moveFile = null"
        @moved="loadFolder(currentFolderId)"
      />
      <SettingsDialog v-if="settingsOpen" @close="settingsOpen = false" />
    </section>
  </main>
</template>
