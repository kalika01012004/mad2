<template>
  <div class="modal fade show d-block sage-modal-backdrop" tabindex="-1">
    <div class="modal-dialog modal-dialog-centered">
      <div class="modal-content border-0 shadow-sm minimal-panel overflow-hidden">
        <div class="modal-header sage-modal-header py-3">
          <h5 class="modal-title fw-semibold fs-6">
            <i class="bi bi-sliders text-teal me-2"></i>Profile Settings
          </h5>
          <button type="button" class="btn-close" @click="$emit('close')"></button>
        </div>
        <form @submit.prevent="save">
          <div class="modal-body p-4">
            <div class="mb-2">
              <label class="form-label small fw-medium">Full Name *</label>
              <input type="text" class="form-control" v-model.trim="form.name" required />
            </div>
            <div class="row g-2 mb-2">
              <div class="col-6">
                <label class="form-label small fw-medium">Department</label>
                <input type="text" class="form-control" v-model.trim="form.department" />
              </div>
              <div class="col-6">
                <label class="form-label small fw-medium">Contact Number</label>
                <input type="text" class="form-control" v-model.trim="form.contact_details" />
              </div>
            </div>
            <div v-if="user.role === 'student'" class="mb-2">
              <label class="form-label small fw-medium">Roll Number</label>
              <input type="text" class="form-control" v-model.trim="form.roll_number" />
            </div>
            <div v-if="user.role === 'examiner'" class="mb-2">
              <label class="form-label small fw-medium">Specialization</label>
              <input type="text" class="form-control" v-model.trim="form.specialization" />
            </div>
            <div class="mb-2">
              <label class="form-label small fw-medium">Google Chat Webhook URL</label>
              <input
                type="url"
                class="form-control"
                v-model.trim="form.gchat_webhook"
                placeholder="https://chat.googleapis.com/v1/spaces/..."
              />
            </div>
            <div class="mb-2">
              <label class="form-label small fw-medium">New Password</label>
              <input type="password" class="form-control" v-model="form.new_password" minlength="6" placeholder="Leave blank to keep current" />
            </div>
          </div>
          <div class="modal-footer border-top py-2 px-4 bg-transparent">
            <button type="button" class="btn btn-sage-ghost btn-sm px-3" @click="$emit('close')">Cancel</button>
            <button type="submit" class="btn btn-primary btn-sm px-4">Save Changes</button>
          </div>
        </form>
      </div>
    </div>
  </div>
</template>

<script>
import portalHttp from "../network/httpClient";

export default {
  name: "AccountSettingsDialog",
  props: {
    user: { type: Object, required: true },
  },
  emits: ["close", "updated", "notify"],
  data() {
    return {
      form: {
        name: this.user.name || "",
        contact_details: this.user.contact_details || "",
        department: this.user.department || "",
        roll_number: this.user.roll_number || "",
        designation: this.user.designation || "",
        specialization: this.user.specialization || "",
        bio: this.user.bio || "",
        gchat_webhook: this.user.gchat_webhook || "",
        new_password: "",
      },
    };
  },
  methods: {
    async save() {
      try {
        const res = await portalHttp.put("/api/auth/profile", this.form);
        portalHttp.setUser(res.user);
        this.$emit("notify", "Profile updated.", "success");
        this.$emit("updated", res.user);
        this.$emit("close");
      } catch (err) {
        this.$emit("notify", err.message, "danger");
      }
    },
  },
};
</script>
