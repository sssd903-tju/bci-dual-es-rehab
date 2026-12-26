<script setup lang="ts">
defineProps<{ phases: { title: string; seconds: number }[]; duration: string }>();
</script>

<template>
  <section class="timing tabular">
    <div class="section-header">
      <h2>单试次时序</h2>
      <span>预计总时长 <strong>{{ duration }}</strong></span>
    </div>
    <ol aria-label="各阶段时长">
      <li v-for="phase in phases" :key="phase.title" :style="{ flexGrow: phase.seconds }">
        {{ phase.title }}<span>{{ phase.seconds.toFixed(1) }} s</span>
      </li>
    </ol>
  </section>
</template>

<style scoped>
.timing {
  display: grid;
  gap: 12px;
  align-content: center;
  color: var(--ink-secondary);
}
.section-header { flex-wrap: wrap; }
.section-header span { margin-left: auto; }
strong { font-weight: 600; color: var(--ink); }
ol { display: flex; gap: 4px; list-style: none; margin: 0; padding: 0; }
li {
  display: flex;
  flex-direction: column;
  align-items: center;
  flex-basis: 0;
  min-width: 0;
  white-space: nowrap;
  font-weight: 500;
}
li::before {
  content: "";
  width: 100%;
  height: 6px;
  background: var(--primary);
  opacity: .5;
  margin-bottom: 8px;
}
li:first-child::before, li:last-child::before { opacity: .25; }
li:nth-child(3)::before { opacity: 1; }
li span { font-size: var(--fs-meta); color: var(--muted); font-weight: 400; }
</style>
