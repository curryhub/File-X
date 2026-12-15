<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "../api";

const emit = defineEmits(["close"]);
const dialogEl = ref(null);
const currentPassword = ref("");
const newPassword = ref("");
const passwordMessage = ref("");
const passwordError = ref("");
const wipeOnFailure = ref(false);
const maxFailures = ref(5);
const settingError = ref("");
const savingPassword = ref(false);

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
  <dialog ref="dialogEl" class="dialog dialog-small" @close="$emit('close')">
    <h2 class="dialog-title">设置</h2>
    <form class="settings-section" @submit.prevent="changePassword">
      <h3 class="settings-title">修改密码</h3>
      <label class="field">当前密码
        <input v-model="currentPassword" type="password" autocomplete="current-password" required maxlength="128">
      </label>
      <label class="field">新密码
        <input v-model="newPassword" type="password" autocomplete="new-password" required maxlength="128">
      </label>
      <p v-if="passwordError" class="error">{{ passwordError }}</p>
      <p v-if="passwordMessage" class="success">{{ passwordMessage }}</p>
      <div class="button-row">
        <button type="submit" class="btn btn-primary" :disabled="savingPassword">保存密码</button>
      </div>
    </form>
    <div class="settings-section">
      <label class="toggle-row">
        <input
          type="checkbox"
          role="switch"
          class="switch"
          :checked="wipeOnFailure"
          :disabled="maxFailures === 0"
          @change="toggleWipe"
        >
        <span>{{ wipeLabel }}</span>
      </label>
      <p class="error">{{ settingError }}</p>
    </div>
    <div class="button-row">
      <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
    </div>
  </dialog>
</template>
