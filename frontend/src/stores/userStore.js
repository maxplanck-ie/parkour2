import { defineStore } from "pinia";
import {
  createAxiosObject,
  urlStringStartsWith
} from "../utilities/utilityFunctions";

const axiosRef = createAxiosObject();
const urlStringStart = urlStringStartsWith();

// Concurrent loadUser() calls (AppShell and a view mounting together) share
// one request.
let pendingLoad = null;

// The logged-in user, loaded once from /api_user_details and read by every
// component that needs it.
export const useUserStore = defineStore("user", {
  state: () => ({
    loaded: false,
    id: null,
    name: "",
    isStaff: false,
    paperlessApproval: false,
    instanceVersion: ""
  }),
  actions: {
    // Rejects on failure so each caller decides how to report it.
    loadUser() {
      if (this.loaded) return Promise.resolve();
      if (!pendingLoad) {
        pendingLoad = axiosRef
          .get(`${urlStringStart}/api_user_details`)
          .then((response) => {
            const payload = response.data?.USER;
            const user =
              typeof payload === "string" ? JSON.parse(payload) : payload;
            this.id = user?.id ?? null;
            this.name = user?.name || "";
            this.isStaff = user?.is_staff === true;
            this.paperlessApproval = user?.paperless_approval === true;
            this.instanceVersion = response.data?.INSTANCE_VERSION || "";
            this.loaded = true;
          })
          .finally(() => {
            pendingLoad = null;
          });
      }
      return pendingLoad;
    }
  }
});
