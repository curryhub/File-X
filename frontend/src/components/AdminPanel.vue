<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ currentUsername: { type: String, required: true } });
const emit = defineEmits(["close"]);

const dialogEl = ref(null);
const users = ref([]);
const codes = ref([]);
const logs = ref([]);
const error = ref("");
const newUsername = ref("");
const newPassword = ref("");
const createError = ref("");
const createMessage = ref("");
const activeTab = ref("users");
const codeCount = ref("1");
const codeExpiryMinutes = ref("");
const copiedCode = ref("");
const logsLoaded = ref(false);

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

async function loadLogs() {
  const { res, data } = await api("/api/admin/audit-logs?limit=200");
  if (res.status === 200) {
    logs.value = data || [];
    logsLoaded.value = true;
  }
}

function selectTab(tab) {
  activeTab.value = tab;
  if (tab === "audit" && !logsLoaded.value) loadLogs();
}

onMounted(async () => {
  dialogEl.value.showModal();
  await loadAll();
});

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

async function toggleDisabled(user) {
  const { res } = await api(`/api/admin/users/${user.id}`, {
    method: "PATCH",
    json: { disabled: !user.disabled },
  });
  if (res.status === 200) await loadAll();
  else if (res.status === 400) error.value = "不能禁用自己";
  else error.value = "操作失败";
}

async function resetPassword(user) {
  const pwd = prompt(`输入 ${user.username} 的新密码`);
  if (!pwd) return;
  const { res } = await api(`/api/admin/users/${user.id}/reset-password`, {
    method: "POST",
    json: { new_password: pwd },
  });
  if (res.status === 200) createMessage.value = "密码已重置";
  else if (res.status === 422) createError.value = "密码需 10-128 位且包含字母和数字";
  else createError.value = "重置失败";
}

async function deleteUser(user) {
  if (!confirm(`删除用户 ${user.username} 及其所有文件?`)) return;
  const { res } = await api(`/api/admin/users/${user.id}`, { method: "DELETE" });
  if (res.status === 204) await loadAll();
  else if (res.status === 400) error.value = "不能删除自己";
  else error.value = "删除失败";
}

async function generateCode() {
  error.value = "";
  const payload = { count: Number(codeCount.value) || 1 };
  if (codeExpiryMinutes.value !== "") {
    payload.expires_in_seconds = Math.round(Number(codeExpiryMinutes.value) * 60);
  }
  const { res } = await api("/api/admin/activation-codes", { method: "POST", json: payload });
  if (res.status === 201) await loadAll();
  else if (res.status === 422) error.value = "参数不合法";
  else error.value = "生成失败";
}

async function copyCode(item) {
  try {
    await navigator.clipboard.writeText(item.code);
    copiedCode.value = item.code;
    setTimeout(() => {
      if (copiedCode.value === item.code) copiedCode.value = "";
    }, 1500);
  } catch {
    error.value = "复制失败";
  }
}

async function deleteCode(item) {
  const { res } = await api(`/api/admin/activation-codes/${encodeURIComponent(item.code)}`, {
    method: "DELETE",
  });
  if (res.status === 204) await loadAll();
  else error.value = "删除失败";
}

function codeStatus(item) {
  if (item.used) return "已使用";
  if (item.expired) return "已过期";
  return "未使用";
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
        @click="selectTab('users')"
      >用户管理</button>
      <button
        type="button"
        role="tab"
        class="tab"
        :class="{ active: activeTab === 'codes' }"
        :aria-selected="activeTab === 'codes'"
        @click="selectTab('codes')"
      >激活码</button>
      <button
        type="button"
        role="tab"
        class="tab"
        :class="{ active: activeTab === 'audit' }"
        :aria-selected="activeTab === 'audit'"
        @click="selectTab('audit')"
      >审计日志</button>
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
            <tr><th>用户名</th><th>角色</th><th>状态</th><th>存储空间</th><th>文件数</th><th>文件夹数</th><th>创建时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="user in users" :key="user.id">
              <td :title="user.username">{{ user.username }}</td>
              <td>{{ user.is_admin ? "管理员" : "用户" }}</td>
              <td>{{ user.disabled ? "已禁用" : "正常" }}</td>
              <td>{{ formatSize(user.storage_bytes) }}</td>
              <td>{{ user.file_count }}</td>
              <td>{{ user.folder_count }}</td>
              <td>{{ formatTime(user.created_at) }}</td>
              <td class="admin-actions">
                <template v-if="user.username !== currentUsername">
                  <button type="button" class="btn btn-small" @click="toggleDisabled(user)">
                    {{ user.disabled ? "启用" : "禁用" }}
                  </button>
                  <button type="button" class="btn btn-small" @click="resetPassword(user)">重置密码</button>
                  <button type="button" class="btn btn-small btn-danger" @click="deleteUser(user)">删除</button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="activeTab === 'codes'" class="admin-section">
      <h3 class="settings-title">激活码</h3>
      <form class="admin-inline-form" @submit.prevent="generateCode">
        <label class="field-inline">数量<input v-model="codeCount" type="number" min="1" max="50"></label>
        <label class="field-inline">有效期(分钟)<input v-model="codeExpiryMinutes" type="number" min="1"></label>
        <button type="submit" class="btn btn-small btn-primary">生成激活码</button>
      </form>
      <div class="admin-scroll">
        <table class="admin-table">
          <thead>
            <tr><th>激活码</th><th>状态</th><th>使用人</th><th>过期时间</th><th>创建时间</th><th>操作</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in codes" :key="item.code">
              <td class="code-cell">{{ item.code }}</td>
              <td>{{ codeStatus(item) }}</td>
              <td>{{ item.used_by || "—" }}</td>
              <td>{{ item.expires_at ? formatTime(item.expires_at) : "永久" }}</td>
              <td>{{ formatTime(item.created_at) }}</td>
              <td class="admin-actions">
                <button type="button" class="btn btn-small" @click="copyCode(item)">
                  {{ copiedCode === item.code ? "已复制" : "复制" }}
                </button>
                <button type="button" class="btn btn-small btn-danger" @click="deleteCode(item)">删除</button>
              </td>
            </tr>
            <tr v-if="!codes.length">
              <td colspan="6" class="empty-cell">暂无激活码</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <section v-if="activeTab === 'audit'" class="admin-section">
      <h3 class="settings-title">审计日志</h3>
      <div class="admin-scroll admin-scroll-tall">
        <table class="admin-table">
          <thead>
            <tr><th>时间</th><th>用户</th><th>操作</th><th>目标</th><th>详情</th><th>IP</th></tr>
          </thead>
          <tbody>
            <tr v-for="log in logs" :key="log.id">
              <td>{{ formatTime(log.created_at) }}</td>
              <td>{{ log.username || "—" }}</td>
              <td>{{ log.action }}</td>
              <td :title="log.target">{{ log.target || "—" }}</td>
              <td :title="log.detail">{{ log.detail || "—" }}</td>
              <td>{{ log.ip || "—" }}</td>
            </tr>
            <tr v-if="!logs.length">
              <td colspan="6" class="empty-cell">暂无日志</td>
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
