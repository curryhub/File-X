<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ currentUsername: { type: String, required: true } });
const emit = defineEmits(["close"]);

const dialogEl = ref(null);
const users = ref([]);
const error = ref("");

function formatSize(n) {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(1)} GB`;
}

function formatTime(ts) {
  const d = new Date(ts * 1000);
  const pad = (n) => String(n).padStart(2, "0");
  return `${d.getFullYear()}/${pad(d.getMonth() + 1)}/${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

async function loadAll() {
  error.value = "";
  const { res, data } = await api("/api/admin/users");
  if (res.status === 200) users.value = data || [];
  else if (res.status === 403) emit("close");
  else error.value = "加载失败";
}

onMounted(async () => {
  dialogEl.value.showModal();
  await loadAll();
});

async function deleteUser(user) {
  if (!confirm(`删除用户 ${user.username} 及其所有文件?`)) return;
  const { res } = await api(`/api/admin/users/${user.id}`, { method: "DELETE" });
  if (res.status === 204) await loadAll();
  else if (res.status === 400) error.value = "不能删除自己";
  else error.value = "删除失败";
}
</script>

<template>
  <dialog ref="dialogEl" class="dialog dialog-large" @close="$emit('close')">
    <h2 class="dialog-title">管理</h2>
    <p class="error">{{ error }}</p>

    <section class="admin-section">
      <h3 class="settings-title">用户管理</h3>
      <div class="admin-scroll">
        <table class="admin-table">
          <thead>
            <tr><th>用户名</th><th>角色</th><th>存储空间</th><th>文件数</th><th>文件夹数</th><th>创建时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="user in users" :key="user.id">
              <td :title="user.username">{{ user.username }}</td>
              <td>{{ user.is_admin ? "管理员" : "用户" }}</td>
              <td>{{ formatSize(user.storage_bytes) }}</td>
              <td>{{ user.file_count }}</td>
              <td>{{ user.folder_count }}</td>
              <td>{{ formatTime(user.created_at) }}</td>
              <td class="admin-actions">
                <button
                  v-if="user.username !== currentUsername"
                  type="button"
                  class="btn btn-small btn-danger"
                  @click="deleteUser(user)"
                >删除</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <div class="button-row">
      <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
    </div>
  </dialog>
</template>
