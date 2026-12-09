import { createApp } from "vue";
import "bootstrap/dist/css/bootstrap.min.css";
import "bootstrap-icons/font/bootstrap-icons.css";
import "bootstrap/dist/js/bootstrap.bundle.min.js";
import "./theme/minimal-sage.css";
import PortalShell from "./PortalShell.vue";

createApp(PortalShell).mount("#portal-root");
