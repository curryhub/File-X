<script setup>
import { onMounted, ref } from "vue";
import { api, downloadBatch } from "./api";
import { currentTheme, setTheme } from "./theme";
import AuthView from "./components/AuthView.vue";
import AppHeader from "./components/AppHeader.vue";
import FolderBar from "./components/FolderBar.vue";
import UploadForm from "./components/UploadForm.vue";
import FileTable from "./components/FileTable.vue";
import ShareDialog from "./components/ShareDialog.vue";
import SharedFilesDialog from "./components/SharedFilesDialog.vue";
import MoveDialog from "./components/MoveDialog.vue";
import SettingsDialog from "./components/SettingsDialog.vue";
import AdminPanel from "./components/AdminPanel.vue";
import RenameDialog from "./components/RenameDialog.vue";
import CopyDialog from "./components/CopyDialog.vue";
import PreviewDialog from "./components/PreviewDialog.vue";

const user = ref(null);
const currentFolderId = ref(null);
const breadcrumbs = ref([]);
const folders = ref([]);
const files = ref([]);
const shareFile = ref(null);
const sharedFilesOpen = ref(false);
const moveTargets = ref({ files: [], folders: [] });
const selectedIds = ref([]);
const settingsOpen = ref(false);
const adminOpen = ref(false);
const renameItem = ref(null);
const copyItem = ref(null);
const previewFile = ref(null);

const searchQuery = ref("");
const searchMode = ref(false);
const searchResults = ref([]);
const searchPage = ref(1);
const searchTotal = ref(0);
const pageSize = 20;

const theme = ref(currentTheme());

function toggleTheme() {
  theme.value = setTheme(theme.value === "dark" ? "light" : "dark");
}

async function stopImpersonating() {
  const { res } = await api("/api/auth/stop-impersonating", { method: "POST" });
  if (res.status === 200) location.assign("/");
}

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
    if (foldersRes.res.status === 401 || filesRes.res.status === 401) {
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

async function openFolder(id) {
  searchMode.value = false;
  searchQuery.value = "";
  await loadFolder(id);
}

async function openRoot() {
  searchMode.value = false;
  searchQuery.value = "";
  await loadFolder(null);
}

async function runSearch(page = 1) {
  const q = searchQuery.value.trim();
  if (!q) {
    searchMode.value = false;
    searchResults.value = [];
    searchTotal.value = 0;
    await loadFolder(currentFolderId.value);
    return;
  }
  searchMode.value = true;
  const { res, data } = await api(
    `/api/files/search?q=${encodeURIComponent(q)}&page=${page}&page_size=${pageSize}`
  );
  if (res.status === 401) {
    user.value = null;
    return;
  }
  if (res.status === 200) {
    searchResults.value = data.items || [];
    searchTotal.value = data.total || 0;
    searchPage.value = data.page || page;
    selectedIds.value = [];
  }
}

function handleSearchInput() {
  if (!searchQuery.value.trim() && searchMode.value) runSearch(1);
}

async function refreshCurrent() {
  if (searchMode.value) await runSearch(searchPage.value);
  else await loadFolder(currentFolderId.value);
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
  searchMode.value = false;
}

function visibleFiles() {
  return searchMode.value ? searchResults.value : files.value;
}

function selectedSplit() {
  const visibleFolders = searchMode.value ? [] : folders.value;
  const fileIds = visibleFiles().filter((f) => selectedIds.value.includes(f.id)).map((f) => f.id);
  const folderIds = visibleFolders.filter((f) => selectedIds.value.includes(f.id)).map((f) => f.id);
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
  if (res.status === 200) {
    selectedIds.value = [];
    await refreshCurrent();
  } else if (res.status === 401) user.value = null;
}

async function reloadAfterShare() {
  await refreshCurrent();
  if (shareFile.value) {
    const updated = visibleFiles().find((f) => f.id === shareFile.value.id);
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
        :theme="theme"
        :impersonator="user.impersonator || ''"
        @logout="logout"
        @open-settings="settingsOpen = true"
        @open-admin="adminOpen = true"
        @toggle-theme="toggleTheme"
        @stop-impersonate="stopImpersonating"
      />
      <section class="folder-panel">
        <FolderBar
          :breadcrumbs="breadcrumbs"
          :current-folder-id="currentFolderId"
          @open="openFolder"
          @root="openRoot"
          @created="refreshCurrent"
        >
          <template #actions>
            <UploadForm
              :folder-id="currentFolderId"
              @uploaded="refreshCurrent"
              @unauthorized="user = null"
            />
          </template>
          <template #search>
            <div class="search-area">
              <button
                type="button"
                class="btn btn-icon search-share-btn"
                aria-label="我的分享"
                title="我的分享"
                @click="sharedFilesOpen = true"
              >
                <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <circle cx="18" cy="5" r="3"/>
                  <circle cx="6" cy="12" r="3"/>
                  <circle cx="18" cy="19" r="3"/>
                  <path d="M8.59 13.51l6.83 3.98M15.41 6.51l-6.82 3.98"/>
                </svg>
              </button>
              <form class="search-bar" @submit.prevent="runSearch(1)">
                <input
                  v-model="searchQuery"
                  type="search"
                  placeholder="搜索文件"
                  aria-label="搜索文件"
                  @input="handleSearchInput"
                >
              </form>
            </div>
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
          :folders="searchMode ? [] : folders"
          :files="visibleFiles()"
          @open="openFolder"
          @share="shareFile = $event"
          @move="moveTargets = { files: [$event], folders: [] }"
          @rename="renameItem = $event"
          @copy="copyItem = $event"
          @preview="previewFile = $event"
          @deleted="refreshCurrent"
          @unauthorized="user = null"
        />
        <div v-if="searchMode && searchTotal > pageSize" class="pager">
          <button type="button" class="btn btn-small" :disabled="searchPage <= 1" @click="runSearch(searchPage - 1)">上一页</button>
          <span>{{ searchPage }} / {{ Math.ceil(searchTotal / pageSize) }}</span>
          <button
            type="button"
            class="btn btn-small"
            :disabled="searchPage * pageSize >= searchTotal"
            @click="runSearch(searchPage + 1)"
          >下一页</button>
        </div>
      </section>
      <ShareDialog
        v-if="shareFile"
        :key="shareFile.id"
        :file="shareFile"
        @close="shareFile = null"
        @updated="reloadAfterShare"
      />
      <SharedFilesDialog
        v-if="sharedFilesOpen"
        @close="sharedFilesOpen = false"
        @updated="refreshCurrent"
      />
      <MoveDialog
        v-if="moveTargets.files.length || moveTargets.folders.length"
        :key="[...moveTargets.files, ...moveTargets.folders].map((item) => item.id).join(',')"
        :files="moveTargets.files"
        :folders="moveTargets.folders"
        @close="moveTargets = { files: [], folders: [] }"
        @moved="moveTargets = { files: [], folders: [] }; refreshCurrent()"
      />
      <RenameDialog
        v-if="renameItem"
        :key="`${renameItem.type}:${renameItem.id}`"
        :item="renameItem"
        @close="renameItem = null"
        @renamed="renameItem = null; refreshCurrent()"
      />
      <CopyDialog
        v-if="copyItem"
        :key="`${copyItem.type}:${copyItem.id}`"
        :item="copyItem"
        @close="copyItem = null"
        @copied="copyItem = null; refreshCurrent()"
      />
      <PreviewDialog
        v-if="previewFile"
        :key="previewFile.id"
        :file="previewFile"
        @close="previewFile = null"
      />
      <SettingsDialog
        v-if="settingsOpen"
        @close="settingsOpen = false"
        @username-changed="user.username = $event"
      />
      <AdminPanel
        v-if="adminOpen"
        :current-username="user.username"
        @close="adminOpen = false; refreshCurrent()"
      />
    </section>
  </main>
</template>
