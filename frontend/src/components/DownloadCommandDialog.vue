<script setup>
import { computed, onMounted, ref } from "vue";

const props = defineProps({ share: { type: Object, required: true } });
const emit = defineEmits(["close"]);

const dialogEl = ref(null);
const copiedIndex = ref(-1);
const error = ref("");

const downloadUrl = computed(() => `${location.origin}/s/${props.share.token}/download`);

const commands = computed(() => {
  const url = downloadUrl.value;
  const locked = Boolean(props.share.has_password);
  return [
    {
      label: "Linux / macOS · wget",
      command: `wget --content-disposition${locked ? " --post-data='password=<密码>'" : ""} '${url}'`,
    },
    {
      label: "Linux / macOS · curl",
      command: `curl -fLOJ${locked ? " --data-urlencode 'password=<密码>'" : ""} '${url}'`,
    },
    {
      label: "Windows · curl.exe",
      command: `curl.exe -fLOJ${locked ? ' --data-urlencode "password=<密码>"' : ""} "${url}"`,
    },
  ];
});

onMounted(() => {
  dialogEl.value.showModal();
});

async function copyCommand(index) {
  error.value = "";
  try {
    await navigator.clipboard.writeText(commands.value[index].command);
    copiedIndex.value = index;
    setTimeout(() => {
      if (copiedIndex.value === index) copiedIndex.value = -1;
    }, 1500);
  } catch {
    error.value = "复制失败";
  }
}
</script>

<template>
  <dialog
    ref="dialogEl"
    class="dialog cmd-dialog"
    aria-labelledby="cmd-title"
    @close="$emit('close')"
  >
    <header class="cmd-head">
      <h2 id="cmd-title" class="dialog-title">下载命令</h2>
      <button
        type="button"
        class="btn btn-icon cmd-close"
        aria-label="关闭"
        title="关闭"
        @click="dialogEl.close()"
      >
        <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true">
          <path d="M6 6l12 12M18 6L6 18"/>
        </svg>
      </button>
    </header>
    <p v-if="error" class="error" role="alert">{{ error }}</p>
    <ul class="cmd-list">
      <li v-for="(item, index) in commands" :key="item.label" class="cmd-item">
        <div class="cmd-item-head">
          <span class="cmd-label">{{ item.label }}</span>
          <button
            type="button"
            class="btn btn-small"
            :class="{ 'btn-copied': copiedIndex === index }"
            @click="copyCommand(index)"
          >
            {{ copiedIndex === index ? "已复制" : "复制" }}
          </button>
        </div>
        <code class="cmd-code">{{ item.command }}</code>
      </li>
    </ul>
  </dialog>
</template>
