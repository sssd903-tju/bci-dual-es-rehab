<script setup lang="ts">
import { nextTick, ref, useId, watch } from "vue";

const props = defineProps<{ action: string; warning: string; disabled: boolean }>();
const emit = defineEmits<{ confirm: [] }>();
const dialog = ref<HTMLDialogElement | null>(null);
const confirming = ref(false);
const id = useId();

async function open() {
  confirming.value = true;
  await nextTick();
  if (props.disabled) confirming.value = false;
  else dialog.value?.showModal();
}

watch(() => props.disabled, locked => { if (locked) dialog.value?.close(); });

function confirm() {
  dialog.value?.close();
  if (!props.disabled) emit("confirm");
}
</script>

<template>
  <button type="button" class="btn delete-trigger" :disabled="disabled" aria-haspopup="dialog"
    @click="open">{{ action }}</button>
  <dialog v-if="confirming" ref="dialog" class="acquisition-dialog" :aria-labelledby="id + '-title'"
    :aria-describedby="id + '-details ' + id + '-warning'" @close="confirming = false" @click.self="dialog?.close()">
    <div class="acquisition-content stack">
      <h2 :id="id + '-title'" class="section-title">{{ action }}？</h2>
      <div :id="id + '-details'" class="delete-details tabular"><slot /></div>
      <p :id="id + '-warning'" class="warning">{{ warning }}</p>
      <footer class="row">
        <button type="button" class="btn" autofocus @click="dialog?.close()">取消</button>
        <button type="button" class="btn confirm" :disabled="disabled" @click="confirm">{{ action }}</button>
      </footer>
    </div>
  </dialog>
</template>

<style scoped>
.delete-trigger { padding-inline: 8px; }
.delete-trigger:not(:disabled) { color: var(--ink-secondary); }
.delete-trigger:not(:hover) { background: transparent; border-color: transparent; }
.delete-trigger:hover:not(:disabled) { background: var(--danger-soft); border-color: transparent; color: var(--danger); }
dialog { text-align: left; }
.delete-details { display: grid; gap: 4px; padding-top: 12px; border-top: 1px solid var(--line); color: var(--ink-secondary); overflow-wrap: anywhere; }
.warning { margin: 0; color: var(--danger); font-weight: 500; }
footer { justify-content: end; margin-top: 4px; }
footer .btn { min-width: 84px; }
.confirm:not(:disabled) { color: var(--surface); border-color: var(--danger); background: var(--danger); }
.confirm:hover:not(:disabled) { text-decoration: underline; text-underline-offset: 4px; }
</style>
