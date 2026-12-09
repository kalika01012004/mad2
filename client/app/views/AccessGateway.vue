<template>
  <div class="container py-4 py-lg-5">
    <div class="row g-4 align-items-stretch">
      <div class="col-lg-6">
        <div class="gateway-panel p-4 p-lg-5 h-100 d-flex flex-column justify-content-between">
          <div>
            <span
              class="badge mb-3 px-3 py-2 fw-medium"
              style="background: rgba(247, 248, 245, 0.14); color: #e6f4f1; border: 1px solid rgba(247, 248, 245, 0.2);"
            >
              Examination Management Portal
            </span>
            <h1 class="fw-bold display-6 mb-3" style="letter-spacing: -0.02em;">EMP — V2</h1>
            <p class="mb-4" style="color: rgba(247, 248, 245, 0.85); line-height: 1.65;">
              A calm, centralized workspace for course examinations, examiner slot scheduling, student slot bookings, rubric evaluations, and official result scorecards.
            </p>
            <div class="row g-3">
              <div class="col-sm-6">
                <div class="p-3 gateway-feature-box h-100">
                  <h6 class="fw-semibold mb-1"><i class="bi bi-shield-check me-2" style="color: #a7e3d4;"></i>Admin</h6>
                  <small style="color: rgba(247, 248, 245, 0.78);">Courses, timelines, rubrics, rescheduling &amp; reports</small>
                </div>
              </div>
              <div class="col-sm-6">
                <div class="p-3 gateway-feature-box h-100">
                  <h6 class="fw-semibold mb-1"><i class="bi bi-person-workspace me-2" style="color: #a7e3d4;"></i>Examiner</h6>
                  <small style="color: rgba(247, 248, 245, 0.78);">Slot creation &amp; criterion-wise rubric grading</small>
                </div>
              </div>
              <div class="col-sm-6">
                <div class="p-3 gateway-feature-box h-100">
                  <h6 class="fw-semibold mb-1"><i class="bi bi-calendar2-check me-2" style="color: #a7e3d4;"></i>Student</h6>
                  <small style="color: rgba(247, 248, 245, 0.78);">Slot booking, CSV history export &amp; PDF scorecards</small>
                </div>
              </div>
              <div class="col-sm-6">
                <div class="p-3 gateway-feature-box h-100">
                  <h6 class="fw-semibold mb-1"><i class="bi bi-activity me-2" style="color: #a7e3d4;"></i>Resilient Jobs</h6>
                  <small style="color: rgba(247, 248, 245, 0.78);">Daily reminders, monthly reports &amp; fault-tolerant cache</small>
                </div>
              </div>
            </div>
          </div>
          <div class="mt-4 pt-3 border-top" style="border-color: rgba(247, 248, 245, 0.15) !important;">
            <small style="color: rgba(247, 248, 245, 0.7);">
              Unified JWT authentication · Automatic cache &amp; worker fallbacks
            </small>
          </div>
        </div>
      </div>

      <div class="col-lg-6">
        <div class="minimal-panel p-4 p-lg-5 h-100">
          <ul class="nav nav-pills nav-fill mb-4 sage-callout p-1">
            <li class="nav-item">
              <button
                :class="['nav-link', authTab === 'login' ? 'active' : '']"
                @click="authTab = 'login'"
              >
                <i class="bi bi-box-arrow-in-right me-1"></i>Login
              </button>
            </li>
            <li class="nav-item">
              <button
                :class="['nav-link', authTab === 'register' ? 'active' : '']"
                @click="authTab = 'register'"
              >
                <i class="bi bi-person-plus me-1"></i>Student Register
              </button>
            </li>
          </ul>

          <form v-if="authTab === 'login'" @submit.prevent="handleLogin" novalidate>
            <h4 class="fw-semibold mb-1">Sign In</h4>
            <p class="text-ink-muted small mb-4">
              Log in as Admin, Examiner, or Student.
            </p>
            <div class="mb-3">
              <label class="form-label small fw-medium">Email or Username <span class="text-danger">*</span></label>
              <div class="input-group">
                <span class="input-group-text"><i class="bi bi-envelope"></i></span>
                <input
                  type="text"
                  class="form-control"
                  v-model.trim="loginForm.identifier"
                  placeholder="Enter your email or username"
                  required
                />
              </div>
            </div>
            <div class="mb-4">
              <label class="form-label small fw-medium">Password <span class="text-danger">*</span></label>
              <div class="input-group">
                <span class="input-group-text"><i class="bi bi-key"></i></span>
                <input
                  type="password"
                  class="form-control"
                  v-model="loginForm.password"
                  placeholder="Enter your password"
                  required
                  minlength="6"
                />
              </div>
            </div>
            <button type="submit" class="btn btn-primary w-100 py-2 fw-semibold" :disabled="loading">
              <span v-if="loading" class="spinner-border spinner-border-sm me-2"></span>
              Sign In
            </button>
          </form>

          <form v-else @submit.prevent="handleRegister">
            <h4 class="fw-semibold mb-1">Student Registration</h4>
            <div class="alert alert-info py-2 small mb-3">
              Only students can self-register. Examiners are onboarded by the Admin.
            </div>
            <div class="row g-3">
              <div class="col-md-6">
                <label class="form-label small fw-medium">Full Name <span class="text-danger">*</span></label>
                <input type="text" class="form-control" v-model.trim="registerForm.name" required minlength="2" placeholder="Full Name" />
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-medium">Roll Number</label>
                <input type="text" class="form-control" v-model.trim="registerForm.roll_number" placeholder="Roll Number" />
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-medium">Email <span class="text-danger">*</span></label>
                <input type="email" class="form-control" v-model.trim="registerForm.email" required placeholder="Email Address" />
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-medium">Username</label>
                <input type="text" class="form-control" v-model.trim="registerForm.username" placeholder="Username" />
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-medium">Department <span class="text-danger">*</span></label>
                <select class="form-select" v-model="registerForm.department" required>
                  <option>Computer Science &amp; Engineering</option>
                  <option>Data Science &amp; Applications</option>
                  <option>Artificial Intelligence &amp; ML</option>
                  <option>Electronic Systems</option>
                </select>
              </div>
              <div class="col-md-6">
                <label class="form-label small fw-medium">Contact Number</label>
                <input type="tel" class="form-control" v-model.trim="registerForm.contact_details" placeholder="Phone Number" />
              </div>
              <div class="col-12">
                <label class="form-label small fw-medium">Password (min 6 chars) <span class="text-danger">*</span></label>
                <input type="password" class="form-control" v-model="registerForm.password" required minlength="6" placeholder="Password" />
              </div>
              <div class="col-12 mt-3">
                <button type="submit" class="btn btn-success w-100 py-2 fw-semibold" :disabled="loading">
                  Register
                </button>
              </div>
            </div>
          </form>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import portalHttp from "../network/httpClient";

export default {
  name: "AccessGateway",
  emits: ["authenticated", "notify"],
  data() {
    return {
      authTab: "login",
      loading: false,
      loginForm: { identifier: "", password: "" },
      registerForm: {
        name: "",
        email: "",
        username: "",
        password: "",
        contact_details: "",
        department: "Computer Science & Engineering",
        roll_number: "",
      },
    };
  },
  methods: {
    async handleLogin() {
      if (!this.loginForm.identifier || !this.loginForm.password) {
        this.$emit("notify", "Enter your username/email and password.", "danger");
        return;
      }
      this.loading = true;
      try {
        const res = await portalHttp.post("/api/auth/login", this.loginForm);
        portalHttp.setToken(res.access_token);
        portalHttp.setUser(res.user);
        this.$emit("notify", `Signed in as ${res.user.name}.`, "success");
        this.$emit("authenticated", res.user);
      } catch (err) {
        this.$emit("notify", err.message, "danger");
      } finally {
        this.loading = false;
      }
    },
    async handleRegister() {
      if (!this.registerForm.name || !this.registerForm.email || !this.registerForm.password) {
        this.$emit("notify", "Name, email, and password are required.", "danger");
        return;
      }
      if (this.registerForm.password.length < 6) {
        this.$emit("notify", "Password must be at least 6 characters.", "danger");
        return;
      }
      this.loading = true;
      try {
        const res = await portalHttp.post("/api/auth/register", this.registerForm);
        portalHttp.setToken(res.access_token);
        portalHttp.setUser(res.user);
        this.$emit("notify", "Registration complete.", "success");
        this.$emit("authenticated", res.user);
      } catch (err) {
        this.$emit("notify", err.message, "danger");
      } finally {
        this.loading = false;
      }
    },
  },
};
</script>
