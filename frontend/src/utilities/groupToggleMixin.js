// Shared "expand all / collapse all" behavior for the Tabulator wrappers
// (TabulatorTableLite, TabulatorTableFull). The wrapper must expose its
// Tabulator instance as `this.tabulatorInstance` and call `syncGroupsOpen()`
// whenever group visibility or the rendered rows change, so `allGroupsOpen`
// always mirrors the table, even after the user opens or closes a single group.
export const groupToggleMixin = {
  emits: ["groups-open-change"],
  data() {
    return { allGroupsOpen: false };
  },
  methods: {
    setAllGroupsOpen(open) {
      const table = this.tabulatorInstance;
      if (!table) return;
      table.blockRedraw();
      table
        .getGroups()
        .forEach((group) => (open ? group.show() : group.hide()));
      table.restoreRedraw();
      this.syncGroupsOpen();
    },

    toggleAllGroups() {
      this.setAllGroupsOpen(!this.allGroupsOpen);
    },

    syncGroupsOpen() {
      const groups = this.tabulatorInstance?.getGroups?.() || [];
      this.allGroupsOpen =
        groups.length > 0 && groups.every((group) => group._group.visible);
      this.$emit("groups-open-change", this.allGroupsOpen);
    }
  }
};
