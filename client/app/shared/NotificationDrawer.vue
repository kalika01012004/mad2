<template>
  <div class="card notification-drawer position-fixed">
    <div class="card-header bg-transparent d-flex justify-content-between align-items-center py-2 px-3 border-bottom">
      <h6 class="mb-0 fw-semibold text-teal">
        <i class="bi bi-bell me-1"></i>Notifications
      </h6>
      <div class="d-flex align-items-center gap-2">
        <button class="btn btn-link btn-sm text-decoration-none p-0 text-teal" @click="$emit('mark-all-read')">
          Mark all read
        </button>
        <button class="btn-close btn-sm" @click="$emit('close')"></button>
      </div>
    </div>

    <div class="list-group list-group-flush">
      <div v-if="notifications.length === 0" class="p-4 text-center text-ink-muted small">
        No notifications yet.
      </div>
      <div
        v-for="n in notifications"
        :key="n.id"
        :class="['list-group-item px-3 py-2', !n.is_read ? 'bg-light' : '']"
      >
        <div class="d-flex justify-content-between align-items-start gap-2">
          <strong class="small text-teal">{{ n.title }}</strong>
          <span class="badge badge-muted">{{ n.notif_type }}</span>
        </div>
        <p class="small mb-1 text-ink-muted mt-1">{{ n.message }}</p>
        <a
          v-if="n.action_url"
          :href="resolveUrl(n.action_url)"
          target="_blank"
          class="btn btn-outline-primary btn-sm py-0 px-2 mt-1"
          style="font-size: 0.78rem;"
        >
          <i class="bi bi-download me-1"></i>Download
        </a>
      </div>
    </div>
  </div>
</template>

<script>
import portalHttp from "../network/httpClient";

export default {
  name: "NotificationDrawer",
  props: {
    notifications: { type: Array, default: () => [] },
  },
  emits: ["mark-all-read", "close"],
  methods: {
    resolveUrl(path) {
      return portalHttp.resolveUrl(path);
    },
  },
};
</script>
