<template>
  <nav class="navbar navbar-expand-lg sage-navbar sticky-top py-2">
    <div class="container-fluid px-3 px-lg-4">
      <a class="navbar-brand d-flex align-items-center fw-semibold text-decoration-none" href="#" style="color: var(--ink-primary);">
        <span class="sage-brand-mark me-2">
          <i class="bi bi-mortarboard-fill"></i>
        </span>
        <span class="fw-bold">EMP</span>
        <span class="sage-brand-tag ms-2">V2</span>
        <span class="d-none d-md-inline ms-2 fw-normal fs-6 text-ink-muted">
          · Examination Management Portal
        </span>
      </a>

      <div class="d-flex align-items-center gap-2">
        <template v-if="user">
          <div class="position-relative">
            <button
              class="btn btn-sm btn-sage-ghost position-relative"
              title="Notifications"
              @click="$emit('toggle-notifications')"
            >
              <i class="bi bi-bell text-teal"></i>
              <span
                v-if="unreadCount > 0"
                class="position-absolute top-0 start-100 translate-middle badge rounded-pill"
                style="background-color: var(--green-primary); color: #fff; font-size: 0.65rem;"
              >
                {{ unreadCount }}
              </span>
            </button>
          </div>

          <button class="btn btn-sm btn-sage-ghost d-flex align-items-center gap-1" @click="$emit('open-profile')">
            <i class="bi bi-person-circle text-teal"></i>
            <span class="d-none d-sm-inline">{{ user.name }}</span>
            <span class="badge badge-teal text-uppercase ms-1" style="font-size: 0.68rem;">{{ user.role }}</span>
          </button>

          <button class="btn btn-sm btn-outline-danger" @click="$emit('logout')">
            <i class="bi bi-box-arrow-right me-1"></i>Logout
          </button>
        </template>
      </div>
    </div>
  </nav>
</template>

<script>
export default {
  name: "TopNavigation",
  props: {
    user: { type: Object, default: null },
    unreadCount: { type: Number, default: 0 },
  },
  emits: ["toggle-notifications", "open-profile", "logout"],
};
</script>
