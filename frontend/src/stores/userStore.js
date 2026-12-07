import { defineStore } from "pinia";

// Staff flag shared across views: AppShell sets it once the user details are
// loaded, so a view whose own user-details call failed still knows whether
// to show staff-only diagnostics.
export const useUserStore = defineStore("user", {
  state: () => ({ isStaff: false }),
  actions: {
    setStaff(value) {
      this.isStaff = value === true;
    }
  }
});
