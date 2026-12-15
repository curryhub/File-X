<script setup>
import { onMounted, ref } from "vue";
import { api } from "../api";

const props = defineProps({
  item: { type: Object, required: true },
});
const emit = defineEmits(["close", "renamed"]);

const dialogEl = ref(null);
const name = ref(props.item.name);
const error = ref("");

onMounted(() => dialogEl.value.showModal());

async function submit() {
  error.value = "";
  const value = name.value.trim();
  if (!value) return;
  const { res } = props.item.type === "folder"
    ? await api(`/api/folders/${props.item.id}`, { method: "PATCH", json: { name: value } })
    : await api(`/api/files/${props.item.id}`, { method: "PATCH", json: { original_name: value } });
  if (res.status === 200) {
    emit("renamed");
    dialogEl.value.close();
  } else if (res.status === 409) {
    error.value = "名称已存在";
  } else if (res.status === 422) {
    error.value = "名称不合法";
  } else {
    error.value = "重命名失败";
  }
}
</script>

<template>
  <dialog ref="dialogEl" class="dialog dialog-small" @close="$emit('close')">
    <h2 class="dialog-title">重命名</h2>
    <form class="folder-create" @submit.prevent="submit">
      <label class="field">名称<input v-model="name" maxlength="200" required autofocus></label>
      <p class="error">{{ error }}</p>
      <div class="button-row">
        <button type="submit" class="btn btn-primary">保存</button>
        <button type="button" class="btn" @click="dialogEl.close()">关闭</button>
      </div>
    </form>
  </dialog>
</template>
