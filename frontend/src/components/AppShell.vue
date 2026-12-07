<template>
  <div class="app-shell">
    <div class="app-shell-header">
      <div class="app-shell-brand">
        <img
          :src="iconLogo"
          alt="Parkour LIMS"
          class="statistics-header-icon"
        />
        <div class="header-title app-shell-title">
          <span class="app-shell-title-text">Parkour LIMS</span>
          <span v-if="instanceVersion" class="app-shell-version">{{
            instanceVersion
          }}</span>
        </div>
      </div>

      <div class="app-shell-bar" ref="appShellBar">
        <nav
          ref="appShellNav"
          class="app-shell-nav"
          :class="{ 'app-shell-nav-collapsed': navCollapsed }"
        >
          <template v-for="node in navNodes" :key="node.text">
            <router-link
              v-if="node.leaf"
              :to="navPath(node)"
              class="app-shell-nav-link"
              :aria-label="navCollapsed ? node.text : null"
              :title="navCollapsed ? node.text : null"
            >
              <font-awesome-icon
                v-if="navIcon(node)"
                :icon="navIcon(node)"
                class="app-shell-nav-icon"
              />
              <span>{{ node.text }}</span>
            </router-link>

            <div v-else class="app-shell-nav-dropdown">
              <button
                :id="`app-shell-dropdown-${node.text}`"
                class="app-shell-nav-link app-shell-nav-button"
                :aria-label="navCollapsed ? node.text : null"
                :title="navCollapsed ? node.text : null"
                :aria-expanded="openDropdown === node.text"
                @click="toggleDropdown(node.text)"
              >
                <font-awesome-icon
                  v-if="dropdownIcon(node)"
                  :icon="dropdownIcon(node)"
                  class="app-shell-nav-icon"
                />
                <span>{{ node.text }}</span>
                <font-awesome-icon
                  icon="fa-solid fa-caret-down"
                  class="app-shell-nav-icon"
                />
              </button>
              <div
                v-if="openDropdown === node.text"
                class="app-shell-dropdown-menu"
              >
                <router-link
                  v-for="child in node.children"
                  :key="child.text"
                  :to="navPath(child)"
                  class="app-shell-dropdown-item"
                  @click="openDropdown = null"
                >
                  <font-awesome-icon
                    v-if="navIcon(child)"
                    :icon="navIcon(child)"
                    class="app-shell-nav-icon"
                  />
                  <span>{{ child.text }}</span>
                </router-link>
              </div>
            </div>
          </template>
        </nav>

        <!--
          Invisible full-text clone used only to measure the nav's natural
          (uncollapsed) width, so we can tell whether it actually fits
          rather than guessing off the viewport width.
        -->
        <div
          class="app-shell-nav app-shell-nav-measure"
          ref="navMeasure"
          aria-hidden="true"
        >
          <template v-for="node in navNodes" :key="`measure-${node.text}`">
            <span class="app-shell-nav-link">
              <font-awesome-icon
                v-if="navIcon(node) || dropdownIcon(node)"
                :icon="navIcon(node) || dropdownIcon(node)"
                class="app-shell-nav-icon"
              />
              <span>{{ node.text }}</span>
              <font-awesome-icon
                v-if="!node.leaf"
                icon="fa-solid fa-caret-down"
                class="app-shell-nav-icon"
              />
            </span>
          </template>
        </div>

        <div class="app-shell-user-actions">
          <span class="app-shell-username">{{ userName }}</span>
          <div class="app-shell-user-icons">
            <router-link
              v-if="isStaff"
              to="/duties"
              class="app-shell-icon-button"
              title="Duties"
            >
              <font-awesome-icon icon="fa-regular fa-calendar-days" />
            </router-link>
            <a
              v-if="isStaff"
              :href="`${urlStringStart}/admin`"
              target="_blank"
              rel="noopener"
              class="app-shell-icon-button"
              title="Site Administration"
            >
              <font-awesome-icon icon="fa-solid fa-gear" />
            </a>
            <span class="app-shell-user-divider"></span>
            <button
              class="app-shell-icon-button"
              title="Logout"
              @click="logout"
            >
              <font-awesome-icon icon="fa-solid fa-right-from-bracket" />
            </button>
          </div>
        </div>
      </div>
    </div>

    <div class="app-shell-content">
      <router-view></router-view>
    </div>
  </div>
</template>

<script>
import { getCurrentInstance, ref } from "vue";
import { onClickOutside, onKeyStroke, useResizeObserver } from "@vueuse/core";
import {
  createAxiosObject,
  handleError,
  urlStringStartsWith
} from "../utilities/utilityFunctions";
import {
  NAV_VIEW_TYPE_MAP,
  NAV_DROPDOWN_ICON_MAP
} from "../constants/appShellConsts";
import iconLogo from "../assets/icons/parkour_logo_white.svg";
import { useUserStore } from "../stores/userStore";
import { showNotification } from "../utilities/notificationUtils";

const axiosRef = createAxiosObject();
const urlStringStart = urlStringStartsWith();

export default {
  name: "AppShell",
  setup() {
    const instance = getCurrentInstance();
    // Real refs (not `$refs` getters): `$refs` isn't reactive, so a getter
    // evaluated during setup() resolved to undefined and the observer was
    // never attached -- the nav only measured once, on mount.
    const appShellBar = ref(null);
    const navMeasure = ref(null);
    onClickOutside(
      () => instance.proxy.$refs.appShellNav,
      (event) => instance.proxy.handleDocumentClick(event)
    );
    onKeyStroke("Escape", (event) => instance.proxy.handleKeyDown(event));
    useResizeObserver([appShellBar, navMeasure], () =>
      instance.proxy.updateNavCollapse()
    );
    return { appShellBar, navMeasure };
  },
  data() {
    return {
      navNodes: [],
      openDropdown: null,
      navCollapsed: false,
      urlStringStart,
      iconLogo
    };
  },
  async mounted() {
    await Promise.all([this.loadNavigationTree(), this.loadUserDetails()]);
    await this.$nextTick();
    this.updateNavCollapse();
  },
  computed: {
    userName() {
      return useUserStore().name;
    },
    isStaff() {
      return useUserStore().isStaff;
    },
    instanceVersion() {
      return useUserStore().instanceVersion;
    }
  },
  methods: {
    navPath(node) {
      return NAV_VIEW_TYPE_MAP[node.viewType]?.path || "/not_found";
    },
    navIcon(node) {
      return NAV_VIEW_TYPE_MAP[node.viewType]?.icon || null;
    },
    dropdownIcon(node) {
      return NAV_DROPDOWN_ICON_MAP[node.text] || null;
    },
    updateNavCollapse() {
      const nav = this.$refs.appShellNav;
      const measure = this.$refs.navMeasure;
      if (!nav || !measure) return;
      // nav is a flex:1 item, so its own width already reflects the space
      // actually left over for it once user-actions/gaps are accounted for;
      // subpixel widths + a small safety margin avoid off-by-a-hair wraps
      // at fractional browser zoom levels (e.g. 110%).
      const available = nav.getBoundingClientRect().width;
      const required = measure.getBoundingClientRect().width;
      this.navCollapsed = required > available - 2;
    },
    toggleDropdown(text) {
      this.openDropdown = this.openDropdown === text ? null : text;
    },
    handleDocumentClick(event) {
      if (!this.openDropdown) return;
      const target = event.target;
      if (target.closest(`#app-shell-dropdown-${this.openDropdown}`)) return;
      if (target.closest(".app-shell-dropdown-menu")) return;
      this.openDropdown = null;
    },
    handleKeyDown(event) {
      if (event.key === "Escape") {
        this.openDropdown = null;
      }
    },
    async loadNavigationTree() {
      try {
        const response = await axiosRef.get(
          `${urlStringStart}/get_navigation_tree`
        );
        this.navNodes = response.data?.children || [];
      } catch (error) {
        handleError(error);
      }
    },
    async loadUserDetails() {
      try {
        await useUserStore().loadUser();
      } catch (error) {
        if (error.response?.status === 403) {
          handleError(error); // session expired: redirects to login
          return;
        }
        // Client-side axios values only (never the response body), so
        // screenshots carry the technical cause.
        const detail = [error.code, error.response?.status, error.message]
          .filter(Boolean)
          .join(", ");
        showNotification(`User details fetch failed (${detail}).`, "error");
      }
    },
    async logout() {
      try {
        await axiosRef.post(`${urlStringStart}/logout/`);
      } finally {
        window.location.href = `${urlStringStart}/login/`;
      }
    }
  }
};
</script>

<style scoped>
.app-shell {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
}

.app-shell-header {
  margin: 10px 10px 0;
  width: calc(100% - 20px);
  height: 70px;
  flex: 0 0 auto;
  display: flex;
  align-items: stretch;
}

.app-shell-brand {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  padding: 16px 28px 16px 14px;
  background: linear-gradient(135deg, #0a8a82 0%, #006c66 50%, #00504c 100%);
  border-radius: 8px 0 0 8px;
}

.app-shell-title {
  flex: 0 0 auto;
  width: auto;
  white-space: nowrap;
  display: flex;
  flex-direction: column;
  color: white;
}

.app-shell-title-text {
  line-height: 1.2;
}

.app-shell-version {
  font-size: 12px;
  line-height: 1.2;
  opacity: 0.75;
  font-weight: normal;
}

.app-shell-bar {
  flex: 1;
  display: flex;
  align-items: center;
  min-width: 0;
  gap: 6px;
  padding: 8px 16px;
  background: var(--app-nav-bg);
  border-radius: 0 8px 8px 0;
}

.app-shell-nav {
  flex: 1;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.app-shell-nav-link {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-radius: 8px;
  color: #333;
  text-decoration: none;
  white-space: nowrap;
  background: white;
  border: 1px solid var(--app-nav-pill-border);
  font-size: 12px;
  cursor: pointer;
}

.app-shell-nav-icon {
  font-size: 14px;
}

.app-shell-nav-link:hover {
  border-color: #006c66;
}

.app-shell-nav-link.router-link-active {
  background: var(--app-nav-pill-active-bg);
  border-color: #006c66;
  color: #006c66;
  font-weight: 600;
}

.app-shell-nav-dropdown {
  position: relative;
}

.app-shell-dropdown-menu {
  position: absolute;
  top: 100%;
  left: 0;
  margin-top: 4px;
  background: white;
  border-radius: 8px;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.25);
  min-width: 200px;
  z-index: 20;
  overflow: hidden;
}

.app-shell-dropdown-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 14px;
  color: #333;
  text-decoration: none;
  font-size: 14px;
}

.app-shell-dropdown-item:hover {
  background: #f0f0f0;
}

.app-shell-user-actions {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  margin-left: 12px;
}

.app-shell-user-icons {
  display: flex;
  align-items: center;
  gap: 10px;
}

.app-shell-username {
  color: #006c66;
  font-weight: 600;
  max-width: 160px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 14px;
}

.app-shell-user-divider {
  width: 1px;
  height: 20px;
  background: var(--app-nav-pill-border);
}

.app-shell-icon-button {
  color: #555;
  background: none;
  border: none;
  cursor: pointer;
  font-size: 16px;
  display: flex;
  align-items: center;
  text-decoration: none;
}

.app-shell-icon-button:hover {
  color: #006c66;
}

.app-shell-content {
  flex: 1;
  overflow: hidden;
}

.app-shell-nav-measure {
  position: absolute;
  visibility: hidden;
  height: 0;
  overflow: hidden;
  pointer-events: none;
  flex-wrap: nowrap;
}

.app-shell-nav-collapsed .app-shell-nav-link span,
.app-shell-nav-collapsed .app-shell-nav-button span {
  display: none;
}

.app-shell-nav-collapsed .app-shell-nav-link,
.app-shell-nav-collapsed .app-shell-nav-button {
  padding: 6px 10px;
}
</style>
