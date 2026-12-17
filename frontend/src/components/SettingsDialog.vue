<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "../api";

const emit = defineEmits(["close", "username-changed"]);
const dialogEl = ref(null);
const newUsername = ref("");
const usernameMessage = ref("");
const usernameError = ref("");
const savingUsername = ref(false);
const currentPassword = ref("");
const newPassword = ref("");
const passwordMessage = ref("");
const passwordError = ref("");
const wipeOnFailure = ref(false);
const maxFailures = ref(5);
const settingError = ref("");
const savingPassword = ref(false);
const sessionMessage = ref("");
const sessionError = ref("");

const wipeLabel = computed(() =>
  maxFailures.value > 0 ? `输错 ${maxFailures.value} 次清空全部文件` : "清空全部文件"
);

onMounted(async () => {
  dialogEl.value.showModal();
  const { res, data } = await api("/api/settings");
  if (res.status === 200) {
    wipeOnFailure.value = data.wipe_on_failure;
    maxFailures.value = data.max_login_failures;
  }
});

async function changeUsername() {
  usernameError.value = "";
  usernameMessage.value = "";
  savingUsername.value = true;
  try {
    const { res, data } = await api("/api/auth/change-username", {
      method: "POST",
      json: { username: newUsername.value },
    });
    if (res.status === 200) {
      newUsername.value = "";
      usernameMessage.value = "用户名已修改";
      emit("username-changed", data.username);
    } else if (res.status === 409) {
      usernameError.value = "用户名已存在";
    } else if (res.status === 422) {
      usernameError.value = "用户名需 3-64 位字母数字下划线点横线";
    } else {
      usernameError.value = "修改失败";
    }
  } finally {
    savingUsername.value = false;
  }
}

async function changePassword() {
  passwordError.value = "";
  passwordMessage.value = "";
  savingPassword.value = true;
  try {
    const { res } = await api("/api/auth/change-password", {
      method: "POST",
      json: { current_password: currentPassword.value, new_password: newPassword.value },
    });
    if (res.status === 200) {
      currentPassword.value = "";
      newPassword.value = "";
      passwordMessage.value = "密码已修改";
    } else if (res.status === 400) {
      passwordError.value = "当前密码错误";
    } else if (res.status === 422) {
      passwordError.value = "新密码需 10-128 位且包含字母和数字";
    } else {
      passwordError.value = "修改失败";
    }
  } finally {
    savingPassword.value = false;
  }
}

async function revokeOtherSessions() {
  sessionMessage.value = "";
  sessionError.value = "";
  const { res } = await api("/api/auth/sessions/revoke-others", { method: "POST" });
  if (res.status === 200) sessionMessage.value = "已退出其他设备";
  else sessionError.value = "操作失败";
}

async function toggleWipe(event) {
  settingError.value = "";
  const target = event.target.checked;
  const { res, data } = await api("/api/settings", {
    method: "PATCH",
    json: { wipe_on_failure: target },
  });
  if (res.status === 200) {
    wipeOnFailure.value = data.wipe_on_failure;
  } else {
    event.target.checked = wipeOnFailure.value;
    settingError.value = "保存失败";
  }
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="dialog settings-dialog"
    aria-labelledby="settings-title"
    @close="$emit('close')"
  >
    <header class="settings-head">
      <h2 id="settings-title" class="dialog-title">设置</h2>
      <button
        type="button"
        class="btn btn-icon settings-close"
        aria-label="关闭"
        title="关闭"
        @click="dialogEl.close()"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18"/>
        </svg>
      </button>
    </header>

    <div class="settings-body">
      <form
        class="settings-card"
        aria-labelledby="settings-username-title"
        @submit.prevent="changeUsername"
      >
        <div class="settings-card-head">
          <span class="settings-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <circle cx="12" cy="8" r="3.5"/>
              <path d="M5 20c.8-3.6 3.4-5.5 7-5.5s6.2 1.9 7 5.5"/>
            </svg>
          </span>
          <h3 id="settings-username-title" class="settings-title">修改用户名</h3>
        </div>
        <div class="field">
          <label for="settings-new-username">新用户名</label>
          <input
            id="settings-new-username"
            v-model="newUsername"
            autocomplete="username"
            autocapitalize="none"
            spellcheck="false"
            required
            minlength="3"
            maxlength="64"
            autofocus
            :aria-invalid="usernameError ? 'true' : undefined"
            :aria-describedby="usernameError ? 'settings-username-error' : undefined"
            @input="usernameError = ''; usernameMessage = ''"
          >
        </div>
        <p v-if="usernameError" id="settings-username-error" class="error" role="alert">
          {{ usernameError }}
        </p>
        <p v-if="usernameMessage" class="success" role="status">{{ usernameMessage }}</p>
        <div class="settings-actions">
          <button type="submit" class="btn btn-primary" :disabled="savingUsername">保存用户名</button>
        </div>
      </form>

      <form
        class="settings-card"
        aria-labelledby="settings-password-title"
        @submit.prevent="changePassword"
      >
        <div class="settings-card-head">
          <span class="settings-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <rect x="5" y="10" width="14" height="10" rx="2.5"/>
              <path d="M8 10V7a4 4 0 0 1 8 0v3"/>
            </svg>
          </span>
          <h3 id="settings-password-title" class="settings-title">修改密码</h3>
        </div>
        <div class="field">
          <label for="settings-current-password">当前密码</label>
          <input
            id="settings-current-password"
            v-model="currentPassword"
            type="password"
            autocomplete="current-password"
            required
            maxlength="128"
            :aria-invalid="passwordError ? 'true' : undefined"
            :aria-describedby="passwordError ? 'settings-password-error' : undefined"
            @input="passwordError = ''; passwordMessage = ''"
          >
        </div>
        <div class="field">
          <label for="settings-new-password">新密码</label>
          <input
            id="settings-new-password"
            v-model="newPassword"
            type="password"
            autocomplete="new-password"
            required
            maxlength="128"
            :aria-invalid="passwordError ? 'true' : undefined"
            :aria-describedby="passwordError ? 'settings-password-error' : undefined"
            @input="passwordError = ''; passwordMessage = ''"
          >
        </div>
        <p v-if="passwordError" id="settings-password-error" class="error" role="alert">
          {{ passwordError }}
        </p>
        <p v-if="passwordMessage" class="success" role="status">{{ passwordMessage }}</p>
        <div class="settings-actions">
          <button type="submit" class="btn btn-primary" :disabled="savingPassword">保存密码</button>
        </div>
      </form>

      <div class="settings-card">
        <label class="toggle-row">
          <span class="settings-icon" aria-hidden="true">
            <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">
              <path d="M12 3l7 3v6c0 4.2-2.9 7.6-7 9-4.1-1.4-7-4.8-7-9V6z"/>
              <path d="M12 8v5"/>
              <path d="M12 16h.01"/>
            </svg>
          </span>
          <span class="toggle-text">{{ wipeLabel }}</span>
          <input
            type="checkbox"
            role="switch"
            class="switch"
            :checked="wipeOnFailure"
            :disabled="maxFailures === 0"
            :aria-describedby="settingError ? 'settings-toggle-error' : undefined"
            @change="toggleWipe"
          >
        </label>
        <p v-if="settingError" id="settings-toggle-error" class="error" role="alert">
          {{ settingError }}
        </p>
      </div>

      <div class="settings-card">
        <p v-if="sessionError" class="error" role="alert">{{ sessionError }}</p>
        <p v-if="sessionMessage" class="success" role="status">{{ sessionMessage }}</p>
        <div class="button-row">
          <button type="button" class="btn settings-session-btn" @click="revokeOtherSessions">
            <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <rect x="3" y="5" width="13" height="10" rx="1.8"/>
              <path d="M7 20h5"/>
              <path d="M9.5 15v5"/>
              <rect x="16.5" y="9" width="4.5" height="8" rx="1.4"/>
            </svg>
            退出其他设备
          </button>
        </div>
      </div>
    </div>
  </dialog>
</template>
