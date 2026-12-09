<template>
  <div class="toast-stack-fixed">
    <div
      v-for="item in items"
      :key="item.id"
      :class="['alert', 'alert-' + item.type, 'shadow-sm', 'd-flex', 'align-items-center', 'py-2', 'px-3', 'mb-2']"
      role="alert"
    >
      <i class="bi bi-info-circle-fill me-2"></i>
      <div class="small fw-medium">{{ item.message }}</div>
    </div>
  </div>
</template>

<script>
export default {
  name: "ToastStack",
  props: {
    items: { type: Array, default: () => [] },
  },
};
</script>
