<script setup lang="ts">
defineProps<{ label: string; number: string; detail: string }>()
</script>
<template><div class="metric"><span>{{ label }}</span><strong>{{ number }}</strong><small>{{ detail }}</small></div></template>
