<script setup>
import { nextTick, onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({ currentUsername: { type: String, required: true } });
const emit = defineEmits(["close"]);

const TAB_ORDER = ["users", "codes", "audit"];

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

function onTabKeydown(event, index) {
  let next;
  if (event.key === "ArrowRight") next = (index + 1) % TAB_ORDER.length;
  else if (event.key === "ArrowLeft") next = (index - 1 + TAB_ORDER.length) % TAB_ORDER.length;
  else if (event.key === "Home") next = 0;
  else if (event.key === "End") next = TAB_ORDER.length - 1;
  else return;
  event.preventDefault();
  const tab = TAB_ORDER[next];
  selectTab(tab);
  nextTick(() => document.getElementById(`admin-tab-${tab}`)?.focus());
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

async function impersonate(user) {
  if (!confirm(`以 ${user.username} 身份登录?`)) return;
  const { res } = await api(`/api/admin/users/${user.id}/impersonate`, { method: "POST" });
  if (res.status === 200) {
    location.assign("/");
  } else if (res.status === 400) {
    error.value = "无法伪装该用户";
  } else {
    error.value = "伪装登录失败";
  }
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

function codeStatusClass(item) {
  if (item.used) return "badge-neutral";
  if (item.expired) return "badge-danger";
  return "badge-success";
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="dialog dialog-large admin-dialog"
    aria-labelledby="admin-title"
    @close="$emit('close')"
  >
    <header class="admin-head">
      <h2 id="admin-title" class="dialog-title">后台管理</h2>
      <button
        type="button"
        class="btn btn-icon admin-close"
        aria-label="关闭"
        title="关闭"
        @click="dialogEl.close()"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18"/>
        </svg>
      </button>
    </header>

    <div class="admin-body">
      <p v-if="error" class="error admin-alert" role="alert">{{ error }}</p>

      <div class="tabs" role="tablist" aria-label="后台管理">
        <button
          id="admin-tab-users"
          type="button"
          role="tab"
          class="tab"
          aria-controls="admin-panel-users"
          :aria-selected="activeTab === 'users'"
          :tabindex="activeTab === 'users' ? 0 : -1"
          :class="{ active: activeTab === 'users' }"
          @click="selectTab('users')"
          @keydown="onTabKeydown($event, 0)"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="9" cy="8" r="3.2"/>
            <path d="M3.5 19c.7-3.2 2.9-4.9 5.5-4.9s4.8 1.7 5.5 4.9"/>
            <path d="M16 6.5a3 3 0 0 1 0 5.8"/>
            <path d="M17.5 14.5c1.7.5 2.8 2 3.2 4.2"/>
          </svg>
          用户管理
        </button>
        <button
          id="admin-tab-codes"
          type="button"
          role="tab"
          class="tab"
          aria-controls="admin-panel-codes"
          :aria-selected="activeTab === 'codes'"
          :tabindex="activeTab === 'codes' ? 0 : -1"
          :class="{ active: activeTab === 'codes' }"
          @click="selectTab('codes')"
          @keydown="onTabKeydown($event, 1)"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M4 8.5V6a2 2 0 0 1 2-2h12a2 2 0 0 1 2 2v2.5a2.5 2.5 0 0 0 0 5V18a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-4.5a2.5 2.5 0 0 0 0-5z"/>
            <path d="M10 8v2M10 14v2M14 8v2M14 14v2"/>
          </svg>
          激活码
        </button>
        <button
          id="admin-tab-audit"
          type="button"
          role="tab"
          class="tab"
          aria-controls="admin-panel-audit"
          :aria-selected="activeTab === 'audit'"
          :tabindex="activeTab === 'audit' ? 0 : -1"
          :class="{ active: activeTab === 'audit' }"
          @click="selectTab('audit')"
          @keydown="onTabKeydown($event, 2)"
        >
          <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M5 4h14a1 1 0 0 1 1 1v14a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1z"/>
            <path d="M8 9h8M8 13h8M8 17h5"/>
          </svg>
          审计日志
        </button>
      </div>

      <section
        v-if="activeTab === 'users'"
        id="admin-panel-users"
        class="admin-section"
        role="tabpanel"
        aria-labelledby="admin-tab-users"
      >
        <h3 class="settings-title admin-section-title">用户管理</h3>
        <form class="admin-inline-form" @submit.prevent="createAccount">
          <div class="field-inline">
            <label for="admin-new-username">用户名</label>
            <input
              id="admin-new-username"
              v-model="newUsername"
              autocomplete="off"
              autocapitalize="none"
              spellcheck="false"
              maxlength="64"
              required
              :aria-invalid="createError ? 'true' : undefined"
              :aria-describedby="createError ? 'admin-create-error' : undefined"
              @input="createError = ''; createMessage = ''"
            >
          </div>
          <div class="field-inline">
            <label for="admin-new-password">密码</label>
            <input
              id="admin-new-password"
              v-model="newPassword"
              type="password"
              autocomplete="new-password"
              maxlength="128"
              required
              :aria-invalid="createError ? 'true' : undefined"
              :aria-describedby="createError ? 'admin-create-error' : undefined"
              @input="createError = ''; createMessage = ''"
            >
          </div>
          <button type="submit" class="btn btn-small btn-primary">创建账号</button>
        </form>
        <p v-if="createError" id="admin-create-error" class="error admin-alert" role="alert">
          {{ createError }}
        </p>
        <p v-if="createMessage" class="success admin-alert" role="status">{{ createMessage }}</p>
        <div class="admin-scroll">
          <table class="admin-table">
            <thead>
              <tr><th>用户名</th><th>角色</th><th>状态</th><th>存储空间</th><th>文件数</th><th>文件夹数</th><th>创建时间</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="user in users" :key="user.id">
                <td class="name-cell" :title="user.username">{{ user.username }}</td>
                <td>
                  <span class="badge" :class="user.is_admin ? 'badge-accent' : 'badge-neutral'">
                    {{ user.is_admin ? "管理员" : "用户" }}
                  </span>
                </td>
                <td>
                  <span class="badge" :class="user.disabled ? 'badge-danger' : 'badge-success'">
                    {{ user.disabled ? "已禁用" : "正常" }}
                  </span>
                </td>
                <td>{{ formatSize(user.storage_bytes) }}</td>
                <td>{{ user.file_count }}</td>
                <td>{{ user.folder_count }}</td>
                <td>{{ formatTime(user.created_at) }}</td>
                <td class="admin-actions">
                  <template v-if="user.username !== currentUsername">
                    <button
                      v-if="!user.is_admin"
                      type="button"
                      class="btn btn-small"
                      :disabled="user.disabled"
                      @click="impersonate(user)"
                    >伪装登录</button>
                    <button type="button" class="btn btn-small" @click="toggleDisabled(user)">
                      {{ user.disabled ? "启用" : "禁用" }}
                    </button>
                    <button type="button" class="btn btn-small" @click="resetPassword(user)">重置密码</button>
                    <button type="button" class="btn btn-small btn-danger" @click="deleteUser(user)">删除</button>
                  </template>
                </td>
              </tr>
              <tr v-if="!users.length">
                <td colspan="8" class="empty-cell">暂无用户</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section
        v-if="activeTab === 'codes'"
        id="admin-panel-codes"
        class="admin-section"
        role="tabpanel"
        aria-labelledby="admin-tab-codes"
      >
        <h3 class="settings-title admin-section-title">激活码</h3>
        <form class="admin-inline-form" @submit.prevent="generateCode">
          <div class="field-inline">
            <label for="admin-code-count">数量</label>
            <input id="admin-code-count" v-model="codeCount" type="number" min="1" max="50" inputmode="numeric">
          </div>
          <div class="field-inline">
            <label for="admin-code-expiry">有效期(分钟)</label>
            <input id="admin-code-expiry" v-model="codeExpiryMinutes" type="number" min="1" inputmode="numeric">
          </div>
          <button type="submit" class="btn btn-small btn-primary">生成激活码</button>
        </form>
        <div class="admin-scroll">
          <table class="admin-table">
            <thead>
              <tr><th>激活码</th><th>状态</th><th>使用人</th><th>过期时间</th><th>创建时间</th><th>操作</th></tr>
            </thead>
            <tbody>
              <tr v-for="item in codes" :key="item.code">
                <td><span class="code-chip">{{ item.code }}</span></td>
                <td><span class="badge" :class="codeStatusClass(item)">{{ codeStatus(item) }}</span></td>
                <td>{{ item.used_by || "—" }}</td>
                <td>{{ item.expires_at ? formatTime(item.expires_at) : "永久" }}</td>
                <td>{{ formatTime(item.created_at) }}</td>
                <td class="admin-actions">
                  <button
                    type="button"
                    class="btn btn-small"
                    :class="{ 'btn-copied': copiedCode === item.code }"
                    @click="copyCode(item)"
                  >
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

      <section
        v-if="activeTab === 'audit'"
        id="admin-panel-audit"
        class="admin-section"
        role="tabpanel"
        aria-labelledby="admin-tab-audit"
      >
        <h3 class="settings-title admin-section-title">审计日志</h3>
        <div class="admin-scroll admin-scroll-tall">
          <table class="admin-table">
            <thead>
              <tr><th>时间</th><th>用户</th><th>操作</th><th>目标</th><th>详情</th><th>IP</th></tr>
            </thead>
            <tbody>
              <tr v-for="log in logs" :key="log.id">
                <td>{{ formatTime(log.created_at) }}</td>
                <td>{{ log.username || "—" }}</td>
                <td><span class="log-action">{{ log.action }}</span></td>
                <td class="log-detail" :title="log.target">{{ log.target || "—" }}</td>
                <td class="log-detail" :title="log.detail">{{ log.detail || "—" }}</td>
                <td>{{ log.ip || "—" }}</td>
              </tr>
              <tr v-if="!logs.length">
                <td colspan="6" class="empty-cell">暂无日志</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>
    </div>
  </dialog>
</template>
