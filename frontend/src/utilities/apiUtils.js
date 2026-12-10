import axios from "axios";
import Cookies from "js-cookie";
import { showNotification } from "./notificationUtils";

function isAuthFailure(data) {
  return (
    typeof data?.detail === "string" &&
    data.detail.includes("Authentication credentials were not provided")
  );
}

export function handleError(error) {
  if (error.response?.status === 403 && !isAuthFailure(error.response.data)) {
    const detail = error.response.data?.detail;
    showNotification(
      `Error: ${typeof detail === "string" && detail.trim() ? detail : "Forbidden"}\nYour session changed in another tab. Please reload the page.`,
      "error"
    );
  } else if (error.response?.status === 403) {
    let slices = window.location.href.split("/vue/");
    window.location.href =
      urlStringStartsWith() + "/login/?next=/vue/" + slices[1];
  } else if (error.response?.data) {
    const { data } = error.response;

    if (typeof data === "string" && data.trim()) {
      showNotification(`Error: ${data}`, "error");
      return;
    }

    if (typeof data === "object" && data !== null) {
      const message =
        data.message ||
        data.detail ||
        data.error ||
        data.non_field_errors?.[0] ||
        data.errors?.[0];

      if (typeof message === "string" && message.trim()) {
        showNotification(`Error: ${message}`, "error");
        return;
      }
    }
  } else if (error.message) {
    showNotification("Error: " + error.message, "error");
  } else {
    showNotification(
      "An error occurred while processing your request.\nPlease contact the BioInfo department for assistance.",
      "error"
    );
  }
}

export function urlStringStartsWith() {
  return window.location.href.split("/vue/")[0];
}

export function createAxiosObject() {
  const instance = axios.create({
    withCredentials: true,
    headers: { "content-type": "application/json" }
  });
  // Django rotates the CSRF cookie on login, so read it on every request.
  instance.interceptors.request.use((config) => {
    const token = Cookies.get("csrftoken");
    if (token) config.headers["X-CSRFToken"] = token;
    return config;
  });
  return instance;
}
