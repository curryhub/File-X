<script setup>
defineProps({ username: { type: String, required: true } });
defineEmits(["logout"]);
</script>

<template>
  <header class="topbar">
    <span class="brand">
      <img class="brand-logo-inline" :src="'/static/logo.svg'" alt="" width="32" height="32">
      File X
    </span>
    <div class="user-area">
      <span class="username">{{ username }}</span>
      <button type="button" class="btn btn-small" @click="$emit('logout')">退出</button>
    </div>
  </header>
</template>
