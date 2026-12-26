<script setup lang="ts">
import { computed } from "vue";
import type { Calibration } from "../types/protocol";

const props = defineProps<{ result: Calibration["stats"] }>();
const scores = computed(() => [
  { name: "有效校准窗", value: props.result?.epochs },
  { name: "对侧 ERD 对比", value: props.result && props.result.erd_db.toFixed(2) + " dB" },
]);
</script>

<template>
  <div class="validation tabular">
    <div class="scores">
      <template v-for="item in scores" :key="item.name">
        <span>{{ item.name }}</span><strong :class="{ placeholder: item.value == null }">{{ item.value ?? "—" }}</strong>
      </template>
    </div>
  </div>
</template>

<style scoped>
.validation {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 16px;
  padding-top: 12px;
  border-top: 1px solid var(--line);
  font-size: var(--fs-body);
  font-variant-numeric: tabular-nums;
}
.scores {
  display: grid;
  grid-template-columns: 1fr auto;
  grid-auto-rows: 1fr;
  align-items: center;
  column-gap: 8px;
  flex: 1 1 auto;
  white-space: nowrap;
}
.scores span { padding-block: 4px; }
.scores strong { text-align: right; color: var(--ink); font-weight: 600; }
</style>
