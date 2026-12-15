<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ currentUsername: { type: String, required: true } });
const emit = defineEmits(["close"]);

const dialogEl = ref(null);
const users = ref([]);
const codes = ref([]);
const error = ref("");
const newUsername = ref("");
const newPassword = ref("");
const createError = ref("");
const createMessage = ref("");
const activeTab = ref("users");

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
  const [usersRes, codesRes] = await Promise.all([
    api("/api/admin/users"),
    api("/api/admin/activation-codes"),
  ]);
  if (usersRes.res.status === 200) users.value = usersRes.data || [];
  else if (usersRes.res.status === 403) emit("close");
  else error.value = "加载失败";
  if (codesRes.res.status === 200) codes.value = codesRes.data || [];
}

async function createAccount() {
  createError.value = "";
  createMessage.value = "";
  const { res } = await api("/api/admin/users", {
    method: "POST",
    json: { username: newUsername.value, password: newPassword.value },
  });
  if (res.status === 201) {
    newUsername.value = "";
    newPassword.value = "";
    createMessage.value = "账号已创建";
    await loadAll();
  } else if (res.status === 409) {
    createError.value = "用户名已存在";
  } else if (res.status === 422) {
    createError.value = "用户名需 3-64 位，密码需 10-128 位且包含字母和数字";
  } else {
    createError.value = "创建失败";
  }
}

async function generateCode() {
  error.value = "";
  const { res } = await api("/api/admin/activation-codes", { method: "POST" });
  if (res.status === 201) await loadAll();
  else error.value = "生成失败";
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
    <h2 class="dialog-title">后台管理</h2>
    <p class="error">{{ error }}</p>

    <div class="tabs" role="tablist">
      <button
        type="button"
        role="tab"
        class="tab"
        :class="{ active: activeTab === 'users' }"
        :aria-selected="activeTab === 'users'"
        @click="activeTab = 'users'"
      >用户管理</button>
      <button
        type="button"
        role="tab"
        class="tab"
        :class="{ active: activeTab === 'codes' }"
        :aria-selected="activeTab === 'codes'"
        @click="activeTab = 'codes'"
      >激活码</button>
    </div>

    <section v-if="activeTab === 'users'" class="admin-section">
      <h3 class="settings-title">用户管理</h3>
      <form class="admin-inline-form" @submit.prevent="createAccount">
        <label class="field-inline">用户名<input v-model="newUsername" maxlength="64" required></label>
        <label class="field-inline">密码<input v-model="newPassword" type="password" maxlength="128" required></label>
        <button type="submit" class="btn btn-small btn-primary">创建账号</button>
      </form>
      <p v-if="createError" class="error">{{ createError }}</p>
      <p v-if="createMessage" class="success">{{ createMessage }}</p>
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

    <section v-if="activeTab === 'codes'" class="admin-section">
      <div class="admin-section-head">
        <h3 class="settings-title">激活码</h3>
        <button type="button" class="btn btn-small btn-primary" @click="generateCode">生成激活码</button>
      </div>
      <div class="admin-scroll">
        <table class="admin-table">
          <thead>
            <tr><th>激活码</th><th>状态</th><th>使用人</th><th>创建时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in codes" :key="item.code">
              <td class="code-cell">{{ item.code }}</td>
              <td>{{ item.used ? "已使用" : "未使用" }}</td>
              <td>{{ item.used_by || "—" }}</td>
              <td>{{ formatTime(item.created_at) }}</td>
            </tr>
            <tr v-if="!codes.length">
              <td colspan="4" class="empty-cell">暂无激活码</td>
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
