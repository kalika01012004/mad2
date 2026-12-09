<template>
  <div>
    <ToastStack :items="toasts" />

    <TopNavigation
      :user="user"
      :unread-count="unreadCount"
      @toggle-notifications="showNotifPanel = !showNotifPanel"
      @open-profile="showProfileModal = true"
      @logout="logout"
    />

    <NotificationDrawer
      v-if="user && showNotifPanel"
      :notifications="notifications"
      @mark-all-read="markAllRead"
      @close="showNotifPanel = false"
    />

    <AccessGateway
      v-if="!user"
      @authenticated="onAuthenticated"
      @notify="notify"
    />

    <GovernanceWorkspace
      v-else-if="user.role === 'admin'"
      @notify="notify"
      @refresh-notifications="loadNotifications"
    />

    <FacultyWorkspace
      v-else-if="user.role === 'examiner'"
      @notify="notify"
    />

    <LearnerWorkspace
      v-else-if="user.role === 'student'"
      @notify="notify"
      @refresh-notifications="loadNotifications"
    />

    <AccountSettingsDialog
      v-if="user && showProfileModal"
      :user="user"
      @close="showProfileModal = false"
      @updated="user = $event"
      @notify="notify"
    />
  </div>
</template>

<script>
import portalHttp from "./network/httpClient";
import ToastStack from "./shared/ToastStack.vue";
import TopNavigation from "./shared/TopNavigation.vue";
import NotificationDrawer from "./shared/NotificationDrawer.vue";
import AccountSettingsDialog from "./overlays/AccountSettingsDialog.vue";
import AccessGateway from "./views/AccessGateway.vue";
import GovernanceWorkspace from "./views/GovernanceWorkspace.vue";
import FacultyWorkspace from "./views/FacultyWorkspace.vue";
import LearnerWorkspace from "./views/LearnerWorkspace.vue";

export default {
  name: "PortalShell",
  components: {
    ToastStack,
    TopNavigation,
    NotificationDrawer,
    AccountSettingsDialog,
    AccessGateway,
    GovernanceWorkspace,
    FacultyWorkspace,
    LearnerWorkspace,
  },
  data() {
    return {
      user: portalHttp.getUser(),
      toasts: [],
      notifications: [],
      unreadCount: 0,
      showNotifPanel: false,
      showProfileModal: false,
    };
  },
  mounted() {
    if (this.user && portalHttp.getToken()) {
      this.loadNotifications();
    }
  },
  methods: {
    notify(message, type = "success") {
      const id = Date.now() + Math.random();
      this.toasts.push({ id, message, type });
      setTimeout(() => {
        this.toasts = this.toasts.filter((t) => t.id !== id);
      }, 4500);
    },
    onAuthenticated(usr) {
      this.user = usr;
      this.loadNotifications();
    },
    logout() {
      portalHttp.setToken("");
      portalHttp.setUser(null);
      this.user = null;
      this.showNotifPanel = false;
      this.showProfileModal = false;
      this.notify("Logged out.", "info");
    },
    async loadNotifications() {
      if (!this.user) return;
      try {
        const res = await portalHttp.get("/api/auth/notifications");
        this.notifications = res.notifications || [];
        this.unreadCount = res.unread_count || 0;
      } catch {
        // Ignore silent polling errors
      }
    },
    async markAllRead() {
      try {
        await portalHttp.put("/api/auth/notifications/read-all");
        await this.loadNotifications();
      } catch {
        // Ignore silent errors
      }
    },
  },
};
</script>
