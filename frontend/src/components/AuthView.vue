<script setup>
import { computed, ref } from "vue";
import { api } from "../api";

const emit = defineEmits(["authenticated"]);
const mode = ref("login");
const username = ref("");
const password = ref("");
const error = ref("");
const title = computed(() => (mode.value === "login" ? "登录" : "注册"));
const toggleText = computed(() => (mode.value === "login" ? "注册" : "登录"));

function toggleMode() {
  mode.value = mode.value === "login" ? "register" : "login";
  error.value = "";
}

async function submit() {
  error.value = "";
  const { res } = await api(`/api/auth/${mode.value}`, {
    method: "POST",
    json: { username: username.value, password: password.value },
  });
  if (res.status === 200 || res.status === 201) {
    emit("authenticated");
  } else if (res.status === 409) {
    error.value = "用户名已存在";
  } else if (res.status === 401) {
    error.value = "用户名或密码错误";
  } else if (res.status === 422) {
    error.value = mode.value === "register" ? "密码需 10-128 位且包含字母和数字" : "输入不符合要求";
  } else {
    error.value = "操作失败";
  }
}
</script>

<template>
  <section id="auth-view" class="auth">
    <div class="auth-card">
      <img class="brand-logo" :src="'/static/logo.svg'" alt="File X" width="64" height="64">
      <h1>File X</h1>
      <form @submit.prevent="submit">
        <label class="field">用户名
          <input v-model="username" name="username" autocomplete="username" required minlength="3" maxlength="64">
        </label>
        <label class="field">密码
          <input v-model="password" name="password" type="password" :autocomplete="mode === 'login' ? 'current-password' : 'new-password'" required maxlength="128">
        </label>
        <p class="error">{{ error }}</p>
        <div class="button-row">
          <button type="submit" class="btn btn-primary">{{ title }}</button>
          <button type="button" class="btn" @click="toggleMode">{{ toggleText }}</button>
        </div>
      </form>
    </div>
  </section>
</template>
