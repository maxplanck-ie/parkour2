<template>
  <div
    v-if="activeAction === requestActions.uploadSigned"
    class="popup-overlay"
    :class="{ 'drag-over': isUploadDragOver }"
    tabindex="0"
    @keydown="handlePopupKeydown"
    @dragover.prevent="handleUploadDragOver"
    @dragenter.prevent="handleUploadDragEnter"
    @dragleave.prevent="handleUploadDragLeave"
    @drop.prevent="handleUploadDrop"
  >
    <div
      class="popup-container request-action-modal"
      :style="{ width: '520px' }"
    >
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_upload_signed_request.svg"
            alt=""
          />
          <span>Upload file</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body">
        <div class="upload-row">
          <label class="upload-label">File:</label>
          <input
            class="upload-input"
            type="text"
            :value="uploadFileName"
            readonly
            placeholder="Select a file"
          />
          <button
            class="popup-button secondary"
            type="button"
            @click="triggerUploadInput"
          >
            Select
          </button>
          <input
            ref="uploadInput"
            type="file"
            class="hidden-input"
            @change="handleUploadSelection"
          />
        </div>
        <div class="upload-drop-zone" :class="{ active: isUploadDragOver }">
          <div class="drop-title">Drag &amp; drop the signed request here</div>
          <div class="drop-subtitle">Accepted formats: PDF, DOCX</div>
        </div>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultUploadButton"
          class="popup-button yes-button"
          type="button"
          :disabled="uploadBusy"
          @click="submitSignedRequest"
        >
          <span v-if="uploadBusy">Uploading...</span>
          <span v-else>Upload</span>
        </button>
        <button class="popup-button secondary" type="button" @click="close">
          Cancel
        </button>
      </div>
    </div>
  </div>

  <div
    v-if="activeAction === requestActions.filePaths"
    class="popup-overlay"
    tabindex="0"
    @keydown="handlePopupKeydown"
  >
    <div class="popup-container request-action-modal filepaths-modal">
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_view_file_paths.svg"
            alt=""
          />
          <span>File Paths</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body filepaths-body">
        <div class="filepaths-request-name">
          <span class="label">Request Name:</span>
          <span class="value">{{ requestContext?.name || "-" }}</span>
        </div>
        <div class="filepaths-columns">
          <div class="filepaths-column filepaths-left">
            <div class="filepaths-header">
              <span>Request File Paths:</span>
              <div
                class="filepaths-os-select"
                title="Change OS to format file paths"
              >
                <font-awesome-icon
                  class="filepaths-os-icon"
                  icon="fa-solid fa-desktop"
                />
                <select v-model="selectedOS" class="filepaths-select">
                  <option :value="filepathOs.linux">Linux</option>
                  <option :value="filepathOs.macOS">macOS</option>
                  <option :value="filepathOs.windows">Windows</option>
                </select>
              </div>
            </div>
            <div class="filepaths-list filepaths-list-box">
              <div class="filepaths-scroll">
                <div
                  v-for="entry in formattedFilepaths"
                  :key="entry.key"
                  class="filepaths-row"
                >
                  <div class="filepaths-key">{{ entry.key }}</div>
                  <button
                    class="filepaths-value filepaths-input"
                    type="button"
                    @click="copyText(entry.copyValue)"
                  >
                    <span>{{ entry.value || "Empty" }}</span>
                    <span v-if="entry.md5" class="filepaths-md5">
                      Checksum: {{ entry.md5 }}
                    </span>
                  </button>
                </div>
              </div>
            </div>
          </div>
          <div class="filepaths-column filepaths-right">
            <div class="filepaths-header">
              <span>Request User Paths:</span>
              <button
                class="popup-button secondary small"
                type="button"
                @click="startAddUserPath"
                title="Add User Path"
              >
                <font-awesome-icon icon="fa-solid fa-square-plus" />
                <span>Add</span>
              </button>
            </div>
            <div class="filepaths-list filepaths-list-box">
              <div class="userpaths-scroll">
                <div v-if="showUserPathForm" class="userpath-form">
                  <input
                    v-model.trim="userPathForm.name"
                    type="text"
                    placeholder="Name"
                  />
                  <input
                    v-model.trim="userPathForm.value"
                    type="text"
                    placeholder="Path"
                  />
                  <input
                    v-model.trim="userPathForm.md5"
                    type="text"
                    placeholder="MD5 (optional)"
                  />
                  <div class="userpath-actions">
                    <button
                      class="popup-button yes-button small"
                      type="button"
                      :disabled="!canSaveUserPath"
                      @click="saveUserPath"
                    >
                      Save
                    </button>
                    <button
                      class="popup-button small"
                      type="button"
                      @click="cancelUserPath"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
                <div v-if="!hasUserPaths" class="empty-state">
                  No User Paths
                </div>
                <div
                  v-for="path in displayUserPaths"
                  :key="path.id"
                  class="filepaths-row userpath-row"
                >
                  <div class="filepaths-key">{{ path.name }}</div>
                  <button
                    class="filepaths-value filepaths-input userpath-value"
                    type="button"
                    @click="copyText(path.copyValue || 'Empty')"
                  >
                    <span>{{ path.value || "Empty" }}</span>
                    <span v-if="path.md5" class="filepaths-md5">
                      Checksum: {{ path.md5 }}
                    </span>
                  </button>
                  <div class="userpath-icons">
                    <button
                      class="icon-button"
                      type="button"
                      title="Edit"
                      @click="startEditUserPath(path)"
                    >
                      <font-awesome-icon icon="fa-solid fa-pen" />
                    </button>
                    <button
                      class="icon-button danger"
                      type="button"
                      title="Delete"
                      @click="confirmDeleteUserPath(path)"
                    >
                      <font-awesome-icon icon="fa-solid fa-trash" />
                    </button>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultFilepathsButton"
          class="popup-button yes-button"
          type="button"
          @click="close"
        >
          Close
        </button>
      </div>
    </div>
  </div>

  <div
    v-if="activeAction === requestActions.composeEmail"
    class="popup-overlay"
    tabindex="0"
    @keydown="handlePopupKeydown"
  >
    <div class="popup-container request-action-modal email-modal">
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_compose_email.svg"
            alt=""
          />
          <span>New Email</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body email-body">
        <label class="email-field">
          <span>Subject:</span>
          <input
            v-model="emailForm.subject"
            type="text"
            placeholder="Subject"
            :class="{ 'input-error': emailErrors.subject }"
            @input="clearEmailFieldError('subject')"
          />
          <div v-if="emailErrors.subject" class="field-error">
            {{ emailErrors.subject }}
          </div>
        </label>
        <label class="email-field">
          <span>Message:</span>
          <textarea
            v-model="emailForm.message"
            rows="6"
            placeholder="Message"
            :class="{ 'input-error': emailErrors.message }"
            @input="clearEmailFieldError('message')"
          ></textarea>
          <div v-if="emailErrors.message" class="field-error">
            {{ emailErrors.message }}
          </div>
        </label>
        <label class="email-checkbox">
          <input type="checkbox" v-model="emailForm.includeFailed" />
          <span>Include the list of all failed libraries and samples</span>
        </label>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultComposeButton"
          class="popup-button yes-button with-icon"
          type="button"
          :disabled="emailBusy"
          @click="sendEmail"
        >
          <font-awesome-icon icon="fa-solid fa-paper-plane" />
          <span>{{ emailBusy ? "Sending..." : "Send" }}</span>
        </button>
      </div>
    </div>
  </div>

  <div
    v-if="activeAction === requestActions.solicitApproval"
    class="popup-overlay"
    tabindex="0"
    @keydown="handlePopupKeydown"
  >
    <div class="popup-container request-action-modal approval-modal">
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_solicit_approval.svg"
            alt=""
          />
          <span>New Email for Approval Solicitation</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body email-body">
        <label class="email-field">
          <span>Subject:</span>
          <input
            v-model="approvalForm.subject"
            type="text"
            placeholder="Subject"
            :class="{ 'input-error': approvalErrors.subject }"
            @input="clearApprovalFieldError('subject')"
          />
          <div v-if="approvalErrors.subject" class="field-error">
            {{ approvalErrors.subject }}
          </div>
        </label>
        <label class="email-field">
          <span>Message:</span>
          <textarea
            v-model="approvalForm.message"
            rows="6"
            placeholder="Message"
            :class="{ 'input-error': approvalErrors.message }"
            @input="clearApprovalFieldError('message')"
          ></textarea>
          <div v-if="approvalErrors.message" class="field-error">
            {{ approvalErrors.message }}
          </div>
        </label>
        <label class="email-checkbox">
          <input type="checkbox" v-model="approvalForm.includeRecords" />
          <span>Include the list of all libraries and samples</span>
        </label>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultApprovalButton"
          class="popup-button yes-button with-icon"
          type="button"
          :disabled="approvalBusy"
          @click="sendApprovalEmail"
        >
          <font-awesome-icon icon="fa-solid fa-paper-plane" />
          <span>{{ approvalBusy ? "Sending..." : "Send" }}</span>
        </button>
      </div>
    </div>
  </div>

  <div
    v-if="activeAction === requestActions.deleteRequest"
    class="popup-overlay"
    tabindex="0"
    @keydown="handlePopupKeydown"
  >
    <div
      class="popup-container request-action-modal"
      :style="{ width: '420px' }"
    >
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_delete_request.svg"
            alt=""
          />
          <span>Delete Request</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body">
        <div class="confirm-message">
          Are you sure that you want to delete the request "{{
            requestContext?.name
          }}"?
        </div>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultDeleteButton"
          class="popup-button yes-button"
          type="button"
          :disabled="deleteBusy"
          @click="confirmDelete"
        >
          <span v-if="deleteBusy">Deleting...</span>
          <span v-else>Delete</span>
        </button>
        <button class="popup-button secondary" type="button" @click="close">
          Cancel
        </button>
      </div>
    </div>
  </div>

  <div
    v-if="activeAction === requestActions.attachments"
    class="popup-overlay"
    :class="{ 'drag-over': isAttachmentsDragOver }"
    tabindex="0"
    @keydown="handlePopupKeydown"
    @dragover.prevent="handleAttachmentsDragOver"
    @dragenter.prevent="handleAttachmentsDragEnter"
    @dragleave.prevent="handleAttachmentsDragLeave"
    @drop.prevent="handleAttachmentsDrop"
  >
    <div v-if="canEditAttachments" class="drag-drop-indicator">
      <div
        style="
          display: flex;
          justify-content: center;
          align-items: center;
          height: 200px;
        "
      >
        <p>
          Drop <span style="font-weight: bold">request related documents</span>
          here to upload
        </p>
      </div>
    </div>
    <div class="popup-container request-action-modal attachments-modal">
      <div class="popup-header">
        <div class="popup-title">
          <img
            class="popup-title-icon"
            src="@/assets/icons/action_attachments.svg"
            alt=""
          />
          <span>Attachments</span>
        </div>
        <button class="popup-close-button" type="button" @click="close">
          &times;
        </button>
      </div>
      <div class="popup-body attachments-body">
        <div class="files-section">
          <div class="files-header">
            <div>
              <span>Files</span>
              <small>Upload request related documents.</small>
            </div>
            <button
              v-if="canEditAttachments"
              class="header-button ghost attachment-file-add-button"
              type="button"
              :disabled="attachmentsBusy"
              @click="triggerAttachmentsUpload"
            >
              <font-awesome-icon
                icon="fa-solid fa-square-plus"
                style="color: white"
              />
              <span>Add Files</span>
            </button>
            <input
              ref="attachmentsFileInput"
              type="file"
              multiple
              @change="handleAttachmentsSelection"
              style="display: none"
            />
          </div>
          <div class="files-table-wrapper">
            <table
              class="files-table"
              :class="{ 'files-table-empty': !attachmentsFiles.length }"
            >
              <thead>
                <tr>
                  <th class="file-col-name">Name</th>
                  <th class="file-col-type">File Type</th>
                  <th class="file-col-size">Size</th>
                  <th class="file-col-actions"></th>
                </tr>
              </thead>
              <tbody>
                <tr v-if="!attachmentsFiles.length">
                  <td colspan="4" class="empty-cell">No files uploaded yet.</td>
                </tr>
                <tr v-for="file in attachmentsFiles" :key="file.id">
                  <td class="file-name-cell">
                    <span class="file-name-text" :title="file.name">{{
                      file.name
                    }}</span>
                  </td>
                  <td class="file-type-cell">
                    <select
                      v-model="file.fileTypeChoice"
                      class="file-type-select"
                      :class="{
                        'has-custom-input':
                          file.fileTypeChoice === requestFileTypeOther
                      }"
                      :disabled="!canEditAttachments || attachmentsBusy"
                      :aria-label="`File type for ${file.name}`"
                      @change="handleAttachmentFileTypeChoice(file)"
                    >
                      <option
                        v-for="option in requestFileTypeOptions"
                        :key="option"
                        :value="option"
                      >
                        {{ option }}
                      </option>
                    </select>
                    <div
                      v-if="file.fileTypeChoice === requestFileTypeOther"
                      class="file-type-custom-input-wrapper"
                    >
                      <input
                        :value="file.customFileType"
                        class="file-type-custom-input"
                        :class="{
                          invalid:
                            file.customFileTypeTouched &&
                            !isValidRequestFileType(file.customFileType),
                          'has-save-button': file.customFileTypeDirty
                        }"
                        :disabled="!canEditAttachments || attachmentsBusy"
                        maxlength="100"
                        placeholder="Custom_File_Type"
                        :aria-label="`Custom file type for ${file.name}`"
                        @focus="markCustomFileTypeTouched(file)"
                        @input="handleCustomAttachmentFileType(file, $event)"
                        @blur="saveCustomAttachmentFileType(file)"
                        @keyup.enter="saveCustomAttachmentFileType(file)"
                      />
                      <button
                        v-if="file.customFileTypeDirty"
                        class="file-type-inline-save"
                        type="button"
                        title="Save custom file type"
                        :aria-label="`Save custom file type for ${file.name}`"
                        :disabled="
                          attachmentsBusy ||
                          !isValidRequestFileType(file.customFileType)
                        "
                        @mousedown.prevent
                        @click="saveCustomAttachmentFileType(file)"
                      >
                        <font-awesome-icon icon="fa-solid fa-floppy-disk" />
                      </button>
                    </div>
                    <small
                      v-if="
                        file.fileTypeChoice === requestFileTypeOther &&
                        file.customFileTypeTouched &&
                        !isValidRequestFileType(file.customFileType)
                      "
                      class="file-type-required-error"
                    >
                      A file type name is required.
                    </small>
                  </td>
                  <td class="file-size-cell" :title="formatFileSize(file.size)">
                    {{ formatFileSize(file.size) }}
                  </td>
                  <td class="actions-cell">
                    <button
                      type="button"
                      class="icon-action"
                      :title="
                        file.path
                          ? `Download ${file.name}`
                          : 'Download unavailable'
                      "
                      :disabled="!file.path"
                      @click="downloadAttachment(file)"
                    >
                      <font-awesome-icon icon="fa-solid fa-download" />
                    </button>
                    <button
                      v-if="canEditAttachments"
                      type="button"
                      class="icon-action danger"
                      :title="`Remove ${file.name}`"
                      :disabled="attachmentsBusy"
                      @click="removeAttachment(file)"
                    >
                      <font-awesome-icon icon="fa-solid fa-xmark" />
                    </button>
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </div>
      <div class="popup-footer">
        <button
          ref="defaultAttachmentsButton"
          class="popup-button yes-button"
          type="button"
          :disabled="attachmentsBusy"
          @click="close"
        >
          Close
        </button>
      </div>
    </div>
  </div>
  <div
    v-if="pendingAttachmentFiles.length"
    class="popup-overlay file-type-selection-overlay"
    tabindex="0"
    @keydown.esc.prevent.stop="cancelAttachmentUpload"
  >
    <div class="popup-container file-type-selection-modal">
      <div class="popup-header">
        <div class="popup-title">Select File Types</div>
        <button
          class="popup-close-button"
          type="button"
          :disabled="attachmentsBusy"
          aria-label="Close file type selection"
          @click="cancelAttachmentUpload"
        >
          &times;
        </button>
      </div>
      <div class="popup-body file-type-selection-body">
        <p>Select a file type for each file before uploading.</p>
        <div class="file-type-selection-list">
          <div
            v-for="file in pendingAttachmentFiles"
            :key="file.pendingId"
            class="file-type-selection-row"
          >
            <span class="file-type-selection-name" :title="file.name">
              {{ file.name }}
            </span>
            <div class="file-type-selection-controls">
              <select v-model="file.fileTypeChoice" :disabled="attachmentsBusy">
                <option value="" disabled>Select file type</option>
                <option
                  v-for="option in requestFileTypeOptions"
                  :key="option"
                  :value="option"
                >
                  {{ option }}
                </option>
              </select>
              <input
                v-if="file.fileTypeChoice === requestFileTypeOther"
                :value="file.customFileType"
                :class="{
                  invalid: !isValidRequestFileType(file.customFileType)
                }"
                :disabled="attachmentsBusy"
                maxlength="100"
                placeholder="Custom_File_Type"
                @input="handleCustomAttachmentFileType(file, $event)"
              />
              <small
                v-if="
                  file.fileTypeChoice === requestFileTypeOther &&
                  !isValidRequestFileType(file.customFileType)
                "
                class="file-type-selection-error"
              >
                A file type name is required.
              </small>
            </div>
          </div>
        </div>
      </div>
      <div class="popup-footer">
        <button
          class="popup-button secondary"
          type="button"
          :disabled="attachmentsBusy"
          @click="cancelAttachmentUpload"
        >
          Cancel
        </button>
        <button
          class="popup-button yes-button"
          type="button"
          :disabled="
            attachmentsBusy ||
            !areRequestFileTypesSelected(pendingAttachmentFiles)
          "
          @click="confirmAttachmentUpload"
        >
          {{ attachmentsBusy ? "Uploading..." : "Save" }}
        </button>
      </div>
    </div>
  </div>
</template>

<script>
import { onKeyStroke, useClipboard } from "@vueuse/core";
import { getCurrentInstance } from "vue";
import { useUserStore } from "../stores/userStore";
import {
  showNotification,
  handleError,
  createAxiosObject,
  urlStringStartsWith,
  trackModalOpen,
  trackModalSave
} from "../utilities/utilityFunctions";
import {
  REQUEST_FILE_TYPE_OPTIONS,
  REQUEST_FILE_TYPE_OTHER,
  areRequestFileTypesSelected,
  isValidRequestFileType,
  normaliseRequestFile,
  requestFileTypeOptionsFromResponse,
  requestFileTypesPayload,
  resolveRequestFileType
} from "../utilities/requestFileTypes";

const axiosRef = createAxiosObject();
const urlStringStart = urlStringStartsWith();

const REQUEST_ACTIONS = {
  uploadSigned: "uploadSigned",
  filePaths: "filePaths",
  composeEmail: "composeEmail",
  solicitApproval: "solicitApproval",
  deleteRequest: "deleteRequest",
  attachments: "attachments"
};

const REQUEST_ACTION_EVENT_NAMES = {
  [REQUEST_ACTIONS.uploadSigned]: "request-upload-signed",
  [REQUEST_ACTIONS.filePaths]: "request-file-paths",
  [REQUEST_ACTIONS.composeEmail]: "request-compose-email",
  [REQUEST_ACTIONS.solicitApproval]: "request-solicit-approval",
  [REQUEST_ACTIONS.deleteRequest]: "request-delete",
  [REQUEST_ACTIONS.attachments]: "request-attachments"
};

const REQUEST_ACTION_DEFAULT_REFS = {
  [REQUEST_ACTIONS.uploadSigned]: "defaultUploadButton",
  [REQUEST_ACTIONS.filePaths]: "defaultFilepathsButton",
  [REQUEST_ACTIONS.deleteRequest]: "defaultDeleteButton",
  [REQUEST_ACTIONS.attachments]: "defaultAttachmentsButton"
};

const REQUEST_API_ENDPOINTS = {
  request: (requestId) => `/api/requests/${requestId}/`,
  requestRecords: (requestId) => `/api/requests/${requestId}/get_records/`,
  requestEdit: (requestId) => `/api/requests/${requestId}/edit/`,
  uploadSignedRequest: (requestId) =>
    `/api/requests/${requestId}/upload_deep_sequencing_request/`,
  putMetapaths: (requestId) => `/api/requests/${requestId}/put_metapaths/`,
  sendEmail: (requestId) => `/api/requests/${requestId}/send_email/`,
  solicitApproval: (requestId) =>
    `/api/requests/${requestId}/solicit_approval/`,
  uploadFiles: "/api/requests/upload_files/",
  filesAfterUpload: "/api/requests/get_files_after_upload/"
};

const apiUrl = (endpoint) => `${urlStringStart}${endpoint}`;

const FILEPATH_OS = {
  linux: "Linux",
  macOS: "macOS",
  windows: "Windows"
};

const USER_PATH_MODES = {
  add: "add",
  edit: "edit"
};

const MULTIPART_FORM_HEADERS = {
  headers: { "Content-Type": "multipart/form-data" }
};

const RESPONSE_TYPES = {
  blob: "blob"
};

const NOTIFICATION_TYPES = {
  success: "success",
  warning: "warning",
  error: "error"
};

const FORM_FIELDS = {
  file: "file",
  files: "files",
  data: "data",
  subject: "subject",
  message: "message",
  includeFailedRecords: "include_failed_records",
  includeRecords: "include_records"
};

const REQUEST_DATA_FIELDS = {
  filepathsData: "data",
  filepathsMetadata: "metadata",
  costUnit: "cost_unit",
  description: "description",
  recordType: "record_type"
};

export default {
  name: "RequestActionsPopups",
  emits: ["close", "refresh"],
  props: {
    activeAction: {
      type: String,
      default: null
    },
    requestContext: {
      type: Object,
      default: null
    },
    paperlessApproval: {
      type: Boolean,
      default: false
    }
  },
  setup() {
    const instance = getCurrentInstance();
    const { copy } = useClipboard({ legacy: true });

    onKeyStroke("Escape", (event) => {
      instance.proxy.handleGlobalKeydown(event);
    });

    return {
      copyToClipboard: copy
    };
  },
  data() {
    return {
      requestActions: REQUEST_ACTIONS,
      filepathOs: FILEPATH_OS,
      uploadFile: null,
      isUploadDragOver: false,
      uploadBusy: false,
      filepaths: [],
      userPaths: [],
      selectedOS: FILEPATH_OS.linux,
      showUserPathForm: false,
      userPathForm: {
        mode: USER_PATH_MODES.add,
        id: null,
        name: "",
        value: "",
        md5: ""
      },
      emailForm: {
        subject: "",
        message: "",
        includeFailed: false
      },
      emailErrors: {
        subject: "",
        message: ""
      },
      approvalForm: {
        subject: "",
        message: "",
        includeRecords: true
      },
      approvalErrors: {
        subject: "",
        message: ""
      },
      emailBusy: false,
      approvalBusy: false,
      deleteBusy: false,
      attachmentsFiles: [],
      attachmentsFileIds: [],
      pendingAttachmentFiles: [],
      requestFileTypeOptions: REQUEST_FILE_TYPE_OPTIONS,
      requestFileTypeOther: REQUEST_FILE_TYPE_OTHER,
      attachmentsBusy: false,
      isAttachmentsDragOver: false,
      attachmentsRequestDetails: {
        [REQUEST_DATA_FIELDS.costUnit]: null,
        [REQUEST_DATA_FIELDS.description]: ""
      },
      attachmentsRecords: []
    };
  },
  computed: {
    isStaffUser() {
      return useUserStore().isStaff;
    },
    uploadFileName() {
      return this.uploadFile ? this.uploadFile.name : "";
    },
    formattedFilepaths() {
      const entries = [];
      const filepaths = this.filepaths;
      const records = Array.isArray(filepaths)
        ? filepaths
        : filepaths && typeof filepaths === "object"
          ? [filepaths]
          : [];
      records.forEach((record, index) => {
        const suffix = records.length > 1 ? ` (${index + 1})` : "";
        Object.keys(record || {}).forEach((key) => {
          const rawValue = record[key];
          const pathValue = this.pathReferencePath(rawValue);
          const formatted =
            key === REQUEST_DATA_FIELDS.filepathsData ||
            key === REQUEST_DATA_FIELDS.filepathsMetadata
              ? this.formatPathForOS(pathValue)
              : pathValue || "";
          const md5 = this.pathReferenceMd5(rawValue);
          entries.push({
            key: `${key}${suffix}`,
            value: formatted,
            md5,
            copyValue: this.pathReferenceCopyValue(formatted, md5)
          });
        });
      });
      return entries;
    },
    hasUserPaths() {
      return this.userPaths.some(
        (item) => item.value !== null && item.value !== ""
      );
    },
    displayUserPaths() {
      return this.hasUserPaths
        ? this.userPaths.map((path) => {
            const md5 = this.pathReferenceMd5(path.rawValue ?? path.value);
            return {
              ...path,
              md5,
              copyValue: this.pathReferenceCopyValue(path.value, md5)
            };
          })
        : [];
    },
    canSaveUserPath() {
      return Boolean(this.userPathForm.name && this.userPathForm.value);
    },
    canEditAttachments() {
      const canEdit = this.requestContext?.canEditRequest;
      return canEdit === undefined ? true : Boolean(canEdit);
    }
  },
  watch: {
    activeAction(newVal) {
      if (!newVal) return;
      const eventName = REQUEST_ACTION_EVENT_NAMES[newVal];
      if (eventName) trackModalOpen(eventName);
      this.resetStateForAction(newVal);
      if (newVal === REQUEST_ACTIONS.filePaths) {
        this.fetchFilepaths();
      }
      if (newVal === REQUEST_ACTIONS.composeEmail) {
        this.emailForm.subject = this.requestContext?.name || "";
        this.emailForm.message = "";
        this.emailForm.includeFailed = false;
        this.clearEmailErrors();
      }
      if (newVal === REQUEST_ACTIONS.solicitApproval) {
        this.approvalForm.subject = this.requestContext?.name || "";
        this.approvalForm.message = "";
        this.approvalForm.includeRecords = true;
        this.clearApprovalErrors();
      }
      if (newVal === REQUEST_ACTIONS.attachments) {
        this.prepareAttachments();
      }

      this.$nextTick(() => {
        const refName = REQUEST_ACTION_DEFAULT_REFS[newVal];
        if (refName && this.$refs[refName]?.focus) {
          this.$refs[refName].focus();
        }
      });
    },
    requestContext() {
      if (this.activeAction === REQUEST_ACTIONS.composeEmail) {
        this.emailForm.subject = this.requestContext?.name || "";
        this.clearEmailFieldError("subject");
      }
      if (this.activeAction === REQUEST_ACTIONS.solicitApproval) {
        this.approvalForm.subject = this.requestContext?.name || "";
        this.clearApprovalFieldError("subject");
      }
      if (this.activeAction === REQUEST_ACTIONS.attachments) {
        this.prepareAttachments();
      }
    }
  },
  methods: {
    areRequestFileTypesSelected,
    async prepareAttachments() {
      await this.fetchRequestFileTypeOptions();
      await this.loadAttachments();
    },
    async fetchRequestFileTypeOptions() {
      try {
        const response = await axiosRef.get(
          apiUrl("/api/attachment_file_types/")
        );
        this.requestFileTypeOptions = requestFileTypeOptionsFromResponse(
          response?.data
        );
      } catch (error) {
        handleError(error);
      }
    },
    handleGlobalKeydown(event) {
      if (!this.activeAction) return;
      if (event.key !== "Escape") return;
      event.preventDefault();
      this.close();
    },
    handlePopupKeydown(event) {
      if (event.key === "Escape") {
        event.preventDefault();
        this.close();
        return;
      }
      if (event.key === "Enter") {
        if (
          this.activeAction === REQUEST_ACTIONS.composeEmail ||
          this.activeAction === REQUEST_ACTIONS.solicitApproval
        ) {
          return;
        }
        event.preventDefault();
        if (this.activeAction === REQUEST_ACTIONS.uploadSigned) {
          if (!this.uploadBusy) this.submitSignedRequest();
          return;
        }
        if (this.activeAction === REQUEST_ACTIONS.deleteRequest) {
          if (!this.deleteBusy) this.confirmDelete();
          return;
        }
        if (this.activeAction === REQUEST_ACTIONS.filePaths) {
          this.close();
        }
      }
    },
    close() {
      this.$emit("close");
    },
    resetStateForAction(action) {
      this.uploadFile = null;
      this.isUploadDragOver = false;
      this.uploadBusy = false;
      this.filepaths = [];
      this.userPaths = [];
      this.showUserPathForm = false;
      this.userPathForm = {
        mode: USER_PATH_MODES.add,
        id: null,
        name: "",
        value: "",
        md5: ""
      };
      this.emailBusy = false;
      this.approvalBusy = false;
      this.deleteBusy = false;
      this.attachmentsFiles = [];
      this.attachmentsFileIds = [];
      this.pendingAttachmentFiles = [];
      this.attachmentsBusy = false;
      this.isAttachmentsDragOver = false;
      this.attachmentsRequestDetails = {
        [REQUEST_DATA_FIELDS.costUnit]: null,
        [REQUEST_DATA_FIELDS.description]: ""
      };
      this.attachmentsRecords = [];
      if (action === REQUEST_ACTIONS.filePaths) {
        this.selectedOS = this.detectOS(navigator.userAgent);
      }
    },
    triggerUploadInput() {
      this.$refs.uploadInput?.click?.();
    },
    handleUploadSelection(event) {
      const file = event.target.files?.[0];
      if (!file) return;
      this.uploadFile = file;
    },
    handleUploadDragOver() {
      this.isUploadDragOver = true;
    },
    handleUploadDragEnter() {
      this.isUploadDragOver = true;
    },
    handleUploadDragLeave(event) {
      if (!event.currentTarget.contains(event.relatedTarget)) {
        this.isUploadDragOver = false;
      }
    },
    handleUploadDrop(event) {
      this.isUploadDragOver = false;
      const file = event.dataTransfer?.files?.[0];
      if (file) {
        this.uploadFile = file;
      }
    },
    async submitSignedRequest() {
      if (!this.requestContext?.id) return;
      if (!this.uploadFile) {
        showNotification("No file selected.", NOTIFICATION_TYPES.warning);
        return;
      }
      const formData = new FormData();
      formData.append(FORM_FIELDS.file, this.uploadFile);
      try {
        this.uploadBusy = true;
        const response = await axiosRef.post(
          apiUrl(
            REQUEST_API_ENDPOINTS.uploadSignedRequest(this.requestContext.id)
          ),
          formData,
          MULTIPART_FORM_HEADERS
        );
        if (response?.data?.success) {
          showNotification(
            "Signed request uploaded successfully.",
            NOTIFICATION_TYPES.success
          );
          trackModalSave("request-upload-signed", "Signed request uploaded");
          this.$emit("refresh");
          this.close();
        } else {
          showNotification(
            "Signed request upload failed.",
            NOTIFICATION_TYPES.error
          );
        }
      } catch (error) {
        handleError(error);
      } finally {
        this.uploadBusy = false;
      }
    },
    async fetchFilepaths() {
      if (!this.requestContext?.id) return;
      try {
        const response = await axiosRef.get(
          apiUrl(REQUEST_API_ENDPOINTS.request(this.requestContext.id))
        );
        const data = response?.data || {};
        this.filepaths = data.filepaths || [];
        const metapaths = data.metapaths || {};
        this.userPaths = Object.entries(metapaths).map(
          ([name, value], index) => ({
            id: index + 1,
            name,
            value: this.pathReferencePath(value),
            rawValue: value
          })
        );
      } catch (error) {
        handleError(error);
      }
    },
    pathReferencePath(value) {
      if (value && typeof value === "object" && !Array.isArray(value)) {
        return value.path || "";
      }
      return value || "";
    },
    pathReferenceMd5(value) {
      if (!value || typeof value !== "object" || Array.isArray(value)) {
        return "";
      }
      return value.md5 || "";
    },
    pathReferenceCopyValue(path, md5) {
      const cleanPath = path || "Empty";
      return md5 ? `${cleanPath}\nChecksum: ${md5}` : cleanPath;
    },
    buildPathReferenceValue(path, md5) {
      if (!md5) return path;
      return {
        path,
        md5
      };
    },
    formatPathForOS(filepath) {
      const filepathRegex =
        /^\/[A-Za-z0-9_]+\/[A-Za-z0-9_]+\/[A-Za-z0-9_]+\/[A-Za-z0-9_/.]+$/;
      if (!filepath) {
        return "Empty";
      }
      if (filepathRegex.test(filepath)) {
        const filepathSplit = filepath.split("/").filter((item) => item !== "");
        if (this.selectedOS === FILEPATH_OS.windows) {
          return `\\\\${filepathSplit[0]}\\${filepathSplit[1]}-${filepathSplit[2]}\\${filepathSplit
            .slice(3)
            .join("\\")}`;
        }
        if (this.selectedOS === FILEPATH_OS.macOS) {
          return `smb://${filepathSplit[0]}/${filepathSplit[1]}-${filepathSplit[2]}/${filepathSplit
            .slice(3)
            .join("/")}`;
        }
        return filepath;
      }
      return filepath;
    },
    detectOS(userAgent) {
      if (/Mac OS X/.test(userAgent)) {
        return FILEPATH_OS.macOS;
      }
      if (/Windows NT/.test(userAgent)) {
        return FILEPATH_OS.windows;
      }
      return FILEPATH_OS.linux;
    },
    async copyText(text) {
      try {
        await this.copyToClipboard(text || "");
        showNotification(
          "Path copied to clipboard.",
          NOTIFICATION_TYPES.success
        );
      } catch {
        showNotification("Path copy failed.", NOTIFICATION_TYPES.error);
      }
    },
    startAddUserPath() {
      this.showUserPathForm = true;
      this.userPathForm = {
        mode: USER_PATH_MODES.add,
        id: null,
        name: "",
        value: "",
        md5: ""
      };
    },
    startEditUserPath(path) {
      this.showUserPathForm = true;
      this.userPathForm = {
        mode: USER_PATH_MODES.edit,
        id: path.id,
        name: path.name,
        value: path.value,
        md5: path.md5 || this.pathReferenceMd5(path.rawValue) || ""
      };
    },
    cancelUserPath() {
      this.showUserPathForm = false;
      this.userPathForm = {
        mode: USER_PATH_MODES.add,
        id: null,
        name: "",
        value: "",
        md5: ""
      };
    },
    async saveUserPath() {
      if (!this.canSaveUserPath) return;
      const newName = this.userPathForm.name;
      const newValue = this.userPathForm.value;
      const newMd5 = this.userPathForm.md5;
      const current = this.userPaths.slice();
      const map = new Map();

      if (this.userPathForm.mode === USER_PATH_MODES.add) {
        if (current.some((item) => item.name === newName)) {
          showNotification(
            "User path name already exists.",
            NOTIFICATION_TYPES.warning
          );
          return;
        }
        map.set(newName, this.buildPathReferenceValue(newValue, newMd5));
        current.forEach((item) => {
          if (item.value !== null)
            map.set(item.name, item.rawValue ?? item.value);
        });
      } else {
        current.forEach((item) => {
          if (item.id === this.userPathForm.id) {
            map.set(
              newName,
              this.buildPathReferenceValue(newValue, newMd5, item.rawValue)
            );
          } else {
            map.set(item.name, item.rawValue ?? item.value);
          }
        });
      }

      await this.persistUserPaths(Object.fromEntries(map));
    },
    confirmDeleteUserPath(path) {
      if (!path?.name) return;
      const confirmed = window.confirm(
        `Are you sure that you want to delete path '${path.name}'?`
      );
      if (!confirmed) return;
      const updated = {};
      this.userPaths.forEach((item) => {
        if (item.name !== path.name) {
          updated[item.name] = item.value;
        }
      });
      this.persistUserPaths(updated);
    },
    async persistUserPaths(userpaths) {
      if (!this.requestContext?.id) return;
      try {
        const response = await axiosRef.post(
          apiUrl(REQUEST_API_ENDPOINTS.putMetapaths(this.requestContext.id)),
          userpaths
        );
        if (response?.data?.success) {
          showNotification(
            "User path saved successfully.",
            NOTIFICATION_TYPES.success
          );
          this.userPaths = Object.entries(userpaths).map(
            ([name, value], index) => ({
              id: index + 1,
              name,
              value: this.pathReferencePath(value),
              rawValue: value
            })
          );
          this.showUserPathForm = false;
        } else {
          showNotification("User path save failed.", NOTIFICATION_TYPES.error);
        }
      } catch (error) {
        handleError(error);
      }
    },
    async sendEmail() {
      if (!this.requestContext?.id) return;
      if (!this.validateEmailForm()) {
        showNotification(
          "All fields are required.",
          NOTIFICATION_TYPES.warning
        );
        return;
      }
      const formData = new FormData();
      formData.append(FORM_FIELDS.subject, this.emailForm.subject);
      formData.append(FORM_FIELDS.message, this.emailForm.message);
      formData.append(
        FORM_FIELDS.includeFailedRecords,
        String(this.emailForm.includeFailed)
      );
      try {
        this.emailBusy = true;
        await axiosRef.post(
          apiUrl(REQUEST_API_ENDPOINTS.sendEmail(this.requestContext.id)),
          formData,
          MULTIPART_FORM_HEADERS
        );
        showNotification(
          "Email sent successfully.",
          NOTIFICATION_TYPES.success
        );
        trackModalSave("request-compose-email", "Request email sent");
        this.close();
      } catch (error) {
        handleError(error);
      } finally {
        this.emailBusy = false;
      }
    },
    clearEmailErrors() {
      this.emailErrors = this.emptyEmailFieldErrors();
    },
    clearEmailFieldError(field) {
      this.clearEmailFormFieldError("emailErrors", field);
    },
    validateEmailForm() {
      return this.validateRequiredEmailFields(this.emailForm, "emailErrors");
    },
    async sendApprovalEmail() {
      if (!this.requestContext?.id) return;
      if (!this.validateApprovalForm()) {
        showNotification(
          "All fields are required.",
          NOTIFICATION_TYPES.warning
        );
        return;
      }
      const formData = new FormData();
      formData.append(FORM_FIELDS.subject, this.approvalForm.subject);
      formData.append(FORM_FIELDS.message, this.approvalForm.message);
      formData.append(
        FORM_FIELDS.includeRecords,
        String(this.approvalForm.includeRecords)
      );
      try {
        this.approvalBusy = true;
        const response = await axiosRef.post(
          apiUrl(REQUEST_API_ENDPOINTS.solicitApproval(this.requestContext.id)),
          formData,
          MULTIPART_FORM_HEADERS
        );
        if (response?.data?.success) {
          showNotification(
            "Approval email sent to PI.",
            NOTIFICATION_TYPES.success
          );
          trackModalSave("request-solicit-approval", "Approval email sent");
          this.close();
        } else {
          showNotification("Approval email failed.", NOTIFICATION_TYPES.error);
        }
      } catch (error) {
        handleError(error);
      } finally {
        this.approvalBusy = false;
      }
    },
    clearApprovalErrors() {
      this.approvalErrors = this.emptyEmailFieldErrors();
    },
    clearApprovalFieldError(field) {
      this.clearEmailFormFieldError("approvalErrors", field);
    },
    validateApprovalForm() {
      return this.validateRequiredEmailFields(
        this.approvalForm,
        "approvalErrors"
      );
    },
    emptyEmailFieldErrors() {
      return {
        subject: "",
        message: ""
      };
    },
    clearEmailFormFieldError(errorStateKey, field) {
      if (!this[errorStateKey]?.[field]) return;
      this[errorStateKey] = {
        ...this[errorStateKey],
        [field]: ""
      };
    },
    validateRequiredEmailFields(form, errorStateKey) {
      const errors = {
        subject: "",
        message: ""
      };
      if (!String(form.subject || "").trim()) {
        errors.subject = "Subject is a required field.";
      }
      if (!String(form.message || "").trim()) {
        errors.message = "Message is a required field.";
      }
      this[errorStateKey] = errors;
      return !errors.subject && !errors.message;
    },
    async confirmDelete() {
      if (!this.requestContext?.id) return;
      try {
        this.deleteBusy = true;
        const response = await axiosRef.delete(
          apiUrl(REQUEST_API_ENDPOINTS.request(this.requestContext.id))
        );
        if (response?.status === 204 || response?.data?.success) {
          showNotification(
            "Request deleted successfully.",
            NOTIFICATION_TYPES.success
          );
          trackModalSave("request-delete", "Request deleted");
          this.$emit("refresh");
          this.close();
        } else {
          showNotification(
            "Request deletion failed.",
            NOTIFICATION_TYPES.error
          );
        }
      } catch (error) {
        handleError(error);
      } finally {
        this.deleteBusy = false;
      }
    },
    formatFileSize(size) {
      if (size === undefined || size === null) return "-";
      if (typeof size === "string") {
        const trimmed = size.trim();
        if (!trimmed.length) return "-";
        const numericValue = Number(trimmed);
        if (Number.isNaN(numericValue)) return trimmed;
        size = numericValue;
      }
      const value = Number(size);
      if (Number.isNaN(value)) return "-";
      if (value >= 1024 * 1024) {
        return `${(value / (1024 * 1024)).toFixed(1)} MB`;
      }
      if (value >= 1024) {
        return `${(value / 1024).toFixed(1)} KB`;
      }
      return `${value} B`;
    },
    async loadAttachments({ force = false } = {}) {
      if (!this.requestContext?.id) return;
      const meta = force ? null : this.requestContext?.meta || null;
      const records = Array.isArray(this.requestContext?.records)
        ? this.requestContext.records
        : [];

      if (meta) {
        const filesList = Array.isArray(meta?.files) ? meta.files : [];
        this.attachmentsFiles = filesList.map((file) =>
          normaliseRequestFile(
            {
              id: file?.id ?? file?.pk,
              name: file?.name,
              size: file?.size ?? null,
              path: file?.path,
              file_type: file?.file_type
            },
            this.requestFileTypeOptions
          )
        );
        this.attachmentsFileIds = this.attachmentsFiles
          .map((file) => file?.id)
          .filter((id) => id !== undefined && id !== null);

        this.attachmentsRequestDetails = {
          [REQUEST_DATA_FIELDS.costUnit]:
            meta?.[REQUEST_DATA_FIELDS.costUnit] ?? null,
          [REQUEST_DATA_FIELDS.description]:
            meta?.[REQUEST_DATA_FIELDS.description] ?? ""
        };
      }

      if (records.length) {
        this.attachmentsRecords = records
          .filter(
            (record) => record?.pk && record?.[REQUEST_DATA_FIELDS.recordType]
          )
          .map((record) => ({
            pk: record.pk,
            [REQUEST_DATA_FIELDS.recordType]:
              record[REQUEST_DATA_FIELDS.recordType]
          }));
      }

      const needsRequest =
        force ||
        !meta ||
        this.attachmentsRequestDetails[REQUEST_DATA_FIELDS.costUnit] === null ||
        this.attachmentsRequestDetails[REQUEST_DATA_FIELDS.description] === "";
      const needsRecords = force
        ? !records.length
        : !this.attachmentsRecords.length;

      if (!needsRequest && !needsRecords) {
        return;
      }

      this.attachmentsBusy = true;
      try {
        const requestId = this.requestContext.id;
        const [requestRes, recordsRes] = await Promise.allSettled([
          needsRequest
            ? axiosRef.get(apiUrl(REQUEST_API_ENDPOINTS.request(requestId)))
            : Promise.resolve({ data: meta }),
          needsRecords
            ? axiosRef.get(
                apiUrl(REQUEST_API_ENDPOINTS.requestRecords(requestId))
              )
            : Promise.resolve({ data: records })
        ]);

        const requestData =
          requestRes.status === "fulfilled" ? requestRes.value?.data || {} : {};
        if (needsRequest) {
          const filesList = Array.isArray(requestData?.files)
            ? requestData.files
            : [];
          this.attachmentsFiles = filesList.map((file) =>
            normaliseRequestFile(
              {
                id: file?.id ?? file?.pk,
                name: file?.name,
                size: file?.size ?? null,
                path: file?.path,
                file_type: file?.file_type
              },
              this.requestFileTypeOptions
            )
          );
          this.attachmentsFileIds = this.attachmentsFiles
            .map((file) => file?.id)
            .filter((id) => id !== undefined && id !== null);
          this.attachmentsRequestDetails = {
            [REQUEST_DATA_FIELDS.costUnit]:
              requestData?.[REQUEST_DATA_FIELDS.costUnit] ?? null,
            [REQUEST_DATA_FIELDS.description]:
              requestData?.[REQUEST_DATA_FIELDS.description] ?? ""
          };
        }

        if (needsRecords) {
          const recordsData =
            recordsRes.status === "fulfilled"
              ? recordsRes.value?.data || []
              : [];
          this.attachmentsRecords = Array.isArray(recordsData)
            ? recordsData
                .filter(
                  (record) =>
                    record?.pk && record?.[REQUEST_DATA_FIELDS.recordType]
                )
                .map((record) => ({
                  pk: record.pk,
                  [REQUEST_DATA_FIELDS.recordType]:
                    record[REQUEST_DATA_FIELDS.recordType]
                }))
            : [];
        }
      } catch (error) {
        handleError(error);
      } finally {
        this.attachmentsBusy = false;
      }
    },
    triggerAttachmentsUpload() {
      this.$refs.attachmentsFileInput?.click?.();
    },
    async handleAttachmentsSelection(event) {
      const files = Array.from(event.target.files || []);
      this.promptForAttachmentFileTypes(files);
      if (event?.target) {
        event.target.value = "";
      }
    },
    handleAttachmentsDragOver() {
      if (!this.canEditAttachments) {
        this.isAttachmentsDragOver = false;
        return;
      }
      this.isAttachmentsDragOver = true;
    },
    handleAttachmentsDragEnter() {
      if (!this.canEditAttachments) {
        this.isAttachmentsDragOver = false;
        return;
      }
      this.isAttachmentsDragOver = true;
    },
    handleAttachmentsDragLeave(event) {
      if (!event.currentTarget.contains(event.relatedTarget)) {
        this.isAttachmentsDragOver = false;
      }
    },
    handleAttachmentsDrop(event) {
      this.isAttachmentsDragOver = false;
      if (!this.canEditAttachments) {
        showNotification(
          "You lack permission to upload files.",
          NOTIFICATION_TYPES.warning
        );
        return;
      }
      const files = Array.from(event.dataTransfer?.files || []);
      if (!files.length) {
        showNotification("No files selected.", NOTIFICATION_TYPES.warning);
        return;
      }
      this.promptForAttachmentFileTypes(files);
    },
    promptForAttachmentFileTypes(files = []) {
      if (!files.length) {
        showNotification("No files selected.", NOTIFICATION_TYPES.warning);
        return;
      }
      const batchId = Date.now();
      this.pendingAttachmentFiles = files.map((localFile, index) => ({
        pendingId: `${batchId}-${index}`,
        localFile,
        name: localFile.name,
        size: localFile.size,
        fileTypeChoice: "",
        customFileType: ""
      }));
    },
    cancelAttachmentUpload() {
      this.pendingAttachmentFiles = [];
    },
    async confirmAttachmentUpload() {
      const pendingFiles = [...this.pendingAttachmentFiles];
      if (!pendingFiles.length) return;
      const formData = new FormData();
      pendingFiles.forEach((file) =>
        formData.append(FORM_FIELDS.files, file.localFile)
      );
      formData.append(
        "file_types",
        JSON.stringify(pendingFiles.map((file) => resolveRequestFileType(file)))
      );
      try {
        this.attachmentsBusy = true;
        const response = await axiosRef.post(
          apiUrl(REQUEST_API_ENDPOINTS.uploadFiles),
          formData,
          MULTIPART_FORM_HEADERS
        );
        if (response?.data?.success) {
          const ids = response.data.fileIds || [];
          this.attachmentsFileIds = [...this.attachmentsFileIds, ...ids];
          this.attachmentsFiles = [
            ...this.attachmentsFiles,
            ...ids.map((id, index) =>
              normaliseRequestFile(
                {
                  id,
                  name: pendingFiles[index]?.name,
                  size: pendingFiles[index]?.size,
                  file_type: resolveRequestFileType(pendingFiles[index])
                },
                this.requestFileTypeOptions
              )
            )
          ];
          this.pendingAttachmentFiles = [];
          await this.fetchUploadedFilesDetails();
          await this.saveAttachmentsToRequest();
          await this.loadAttachments({ force: true });
          showNotification(
            "Files uploaded successfully.",
            NOTIFICATION_TYPES.success
          );
          trackModalSave("request-attachments", "Request attachments uploaded");
        } else {
          showNotification("File upload failed.", NOTIFICATION_TYPES.error);
        }
      } catch (error) {
        handleError(error);
      } finally {
        this.attachmentsBusy = false;
      }
    },
    async fetchUploadedFilesDetails() {
      if (!this.attachmentsFileIds.length) {
        this.attachmentsFiles = [];
        return;
      }
      try {
        const response = await axiosRef.get(
          apiUrl(REQUEST_API_ENDPOINTS.filesAfterUpload),
          {
            params: {
              file_ids: JSON.stringify(this.attachmentsFileIds)
            }
          }
        );
        if (response?.data?.success) {
          const data = response.data.data || [];
          const currentFiles = new Map(
            this.attachmentsFiles.map((file) => [String(file.id), file])
          );
          this.attachmentsFiles = data.map((file) => {
            const current = currentFiles.get(String(file?.id));
            return normaliseRequestFile(
              {
                ...file,
                file_type: current?.file_type || file.file_type
              },
              this.requestFileTypeOptions
            );
          });
        }
      } catch (error) {
        handleError(error);
      }
    },
    removeAttachment(file) {
      if (!file?.id) return;
      if (!this.canEditAttachments) return;
      this.attachmentsFileIds = this.attachmentsFileIds.filter(
        (id) => id !== file.id
      );
      this.attachmentsFiles = this.attachmentsFiles.filter(
        (entry) => entry.id !== file.id
      );
      this.saveAttachmentsToRequest();
    },
    isValidRequestFileType,
    async handleAttachmentFileTypeChoice(file) {
      if (file.fileTypeChoice === REQUEST_FILE_TYPE_OTHER) {
        this.markCustomFileTypeTouched(file);
        if (!isValidRequestFileType(file.customFileType)) return;
      }
      file.file_type = resolveRequestFileType(file);
      await this.saveAttachmentsToRequest();
    },
    handleCustomAttachmentFileType(file, event) {
      this.markCustomFileTypeTouched(file);
      const value = String(event?.target?.value || "").replace(
        /[^A-Za-z0-9_]/g,
        ""
      );
      file.customFileType = value;
      file.customFileTypeDirty = true;
      file.file_type = value || REQUEST_FILE_TYPE_OTHER;
      if (event?.target && event.target.value !== value) {
        event.target.value = value;
      }
    },
    markCustomFileTypeTouched(file) {
      file.customFileTypeTouched = true;
    },
    async saveCustomAttachmentFileType(file) {
      if (!file.customFileTypeDirty) return;
      if (
        (file.customFileTypeTouched || file.customFileType) &&
        !isValidRequestFileType(file.customFileType)
      ) {
        showNotification(
          "Enter a custom file type using words separated by single underscores.",
          NOTIFICATION_TYPES.warning
        );
        return;
      }
      file.file_type = resolveRequestFileType(file);
      const saved = await this.saveAttachmentsToRequest();
      if (saved) file.customFileTypeDirty = false;
    },
    async saveAttachmentsToRequest() {
      if (!this.requestContext?.id) return false;
      const requestId = this.requestContext.id;
      const payload = {
        [REQUEST_DATA_FIELDS.costUnit]:
          this.attachmentsRequestDetails?.[REQUEST_DATA_FIELDS.costUnit] ??
          null,
        [REQUEST_DATA_FIELDS.description]: (
          this.attachmentsRequestDetails?.[REQUEST_DATA_FIELDS.description] ||
          ""
        ).trim(),
        records: this.attachmentsRecords,
        files: this.attachmentsFileIds,
        file_types: requestFileTypesPayload(this.attachmentsFiles)
      };
      const formData = new FormData();
      formData.append(FORM_FIELDS.data, JSON.stringify(payload));
      try {
        this.attachmentsBusy = true;
        const response = await axiosRef.post(
          apiUrl(REQUEST_API_ENDPOINTS.requestEdit(requestId)),
          formData,
          MULTIPART_FORM_HEADERS
        );
        if (response?.data?.success) {
          this.$emit("refresh");
          return true;
        } else {
          showNotification("Request update failed.", NOTIFICATION_TYPES.error);
          return false;
        }
      } catch (error) {
        handleError(error);
        return false;
      } finally {
        this.attachmentsBusy = false;
      }
    },
    downloadAttachment(file) {
      if (!file?.path) {
        showNotification(
          "Download link unavailable for this file.",
          NOTIFICATION_TYPES.warning
        );
        return;
      }
      const path = String(file.path || "");
      const url = path.startsWith("http") ? path : `${urlStringStart}${path}`;
      axiosRef
        .get(url, { responseType: RESPONSE_TYPES.blob })
        .then((response) => {
          const blob = response?.data;
          if (!blob || blob.size === 0) {
            showNotification(
              "Downloaded file is empty.",
              NOTIFICATION_TYPES.warning
            );
            return;
          }
          const objectUrl = URL.createObjectURL(blob);
          const link = document.createElement("a");
          link.href = objectUrl;
          link.download = file.name || "request-file";
          document.body.appendChild(link);
          link.click();
          document.body.removeChild(link);
          URL.revokeObjectURL(objectUrl);
        })
        .catch((error) => {
          handleError(error);
        });
    }
  }
};
</script>

<style scoped>
.request-action-modal {
  overflow: hidden;
  position: relative;
  z-index: 1;
}

.popup-overlay.drag-over {
  border: none;
}

.popup-overlay.drag-over::after {
  content: "";
  position: absolute;
  inset: 0;
  background-color: #00bfff36;
  border: 2px dashed #2196f3;
  pointer-events: none;
  z-index: 2;
}

.request-action-modal.attachments-modal {
  width: min(760px, 92vw);
  height: min(520px, 90vh);
  display: flex;
  flex-direction: column;
}

.request-action-modal.email-modal,
.request-action-modal.approval-modal {
  width: 520px;
  max-height: min(520px, 90vh);
  display: flex;
  flex-direction: column;
  overflow: visible;
}

.email-modal .email-body,
.approval-modal .email-body {
  flex: 0 1 auto;
  overflow-y: auto;
}

.attachments-body {
  padding: 16px;
  overflow: hidden;
  flex: 1;
  display: flex;
  flex-direction: column;
}

.files-section {
  border: 1px solid #d0d0d0;
  background: #f6f8fa;
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
}

.files-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 12px;
}

.files-header > div {
  flex: 1 1 150px;
  min-width: 0;
}

.files-header small {
  display: block;
  font-size: 11px;
  color: #6b7280;
}

.attachment-file-add-button {
  flex: 0 0 auto;
  width: auto;
  min-width: 112px;
  max-width: none;
  height: 32px;
  min-height: 32px;
  margin-left: auto;
  padding: 0 14px;
  gap: 7px;
  border-radius: 8px;
  font-size: 13px;
  font-weight: 600;
  line-height: 1;
}

.attachment-file-add-button span {
  overflow: visible;
  text-overflow: clip;
  line-height: 1;
}

.attachment-file-add-button svg {
  width: 13px;
  height: 13px;
}

.files-table-wrapper {
  width: 100%;
  border: 1px solid #d0d0d0;
  border-radius: 8px;
  overflow-y: auto;
  overflow-x: hidden;
  margin-top: 8px;
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
  background: white;
}

.files-table {
  width: 100%;
  min-width: 0;
  border-collapse: separate;
  border-spacing: 0;
  table-layout: fixed;
  font-size: 12px;
}

.files-table .file-col-name {
  width: 42%;
}

.files-table .file-col-type {
  width: 30%;
}

.files-table .file-col-size {
  width: 13%;
}

.files-table .file-col-actions {
  width: 15%;
}

.files-table.files-table-empty {
  height: 100%;
}

.files-table th,
.files-table td {
  padding: 8px 12px;
  text-align: left;
  vertical-align: middle;
  line-height: 1.4;
}

.files-table th {
  border-bottom: 1px solid #d0d0d0;
}

.files-table tbody tr:not(:last-child) td {
  border-bottom: 1px solid #e1e5e8;
}

.files-table .empty-cell {
  text-align: center;
  color: #7b7f89;
}

.files-table td.actions-cell {
  display: table-cell;
  text-align: center;
  white-space: nowrap;
}

.files-table td.actions-cell button + button {
  margin-left: 4px;
}

.file-name-cell {
  min-width: 0;
  max-width: none;
}

.file-name-text {
  display: inline-block;
  width: 100%;
  max-width: 100%;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.file-size-cell {
  max-width: 140px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.file-type-cell {
  min-width: 0;
}

.file-type-select,
.file-type-custom-input {
  width: 100%;
  box-sizing: border-box;
  min-height: 30px;
  border: 1px solid #c9d2d6;
  border-radius: 6px;
  background: #ffffff;
  color: #173f53;
  font-size: 11px;
  padding: 5px 7px;
}

.file-type-select {
  appearance: none;
  padding-right: 26px;
  background-image: url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='8' viewBox='0 0 12 8'%3E%3Cpath d='M1 1.5 6 6.5l5-5' fill='none' stroke='%23173f53' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E");
  background-repeat: no-repeat;
  background-position: right 8px center;
  background-size: 12px 8px;
}

.file-type-custom-input {
  margin-top: -1px;
  border-top-left-radius: 0;
  border-top-right-radius: 0;
}

.file-type-select.has-custom-input {
  border-bottom-right-radius: 0;
  border-bottom-left-radius: 0;
}

.file-type-custom-input-wrapper {
  position: relative;
  margin-top: 0;
}

.file-type-custom-input.has-save-button {
  padding-right: 34px;
}

.file-type-inline-save {
  position: absolute;
  right: 6px;
  top: 50%;
  width: 22px;
  height: 22px;
  padding: 0;
  border: 0;
  border-radius: 5px;
  background: transparent;
  color: #006c66;
  cursor: pointer;
  transform: translateY(-50%);
}

.file-type-inline-save:hover:not(:disabled) {
  background: #e8f2f1;
}

.file-type-inline-save:disabled {
  color: #9aa6ad;
  cursor: not-allowed;
}

.file-type-custom-input.invalid {
  border-color: #c43d43;
  box-shadow: 0 0 0 1px rgba(196, 61, 67, 0.12);
}

.icon-action {
  border: none;
  background: #e6eaef;
  color: #13415b;
  width: 24px;
  height: 24px;
  border-radius: 6px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  vertical-align: middle;
}

.icon-action:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.icon-action.danger {
  background: #f3d6d6;
  color: #a3272b;
}

.hidden-input {
  display: none;
}

.upload-row {
  display: flex;
  gap: 10px;
  align-items: center;
}

.upload-label {
  min-width: 40px;
  font-size: 13px;
  color: #333;
}

.upload-input {
  flex: 1;
  height: 32px;
  padding: 6px 8px;
  border: 1px solid #d0d0d0;
  border-radius: 6px;
  background: #f6f8fa;
  font-size: 13px;
}

.upload-drop-zone {
  border: 2px dashed #b3c2c1;
  border-radius: 8px;
  padding: 20px;
  text-align: center;
  color: #4b5563;
  background: #f8fbfb;
  transition:
    border-color 0.2s ease,
    background 0.2s ease;
}

.upload-drop-zone.active {
  border-color: #0f766e;
  background: #e8f2f1;
}

.drop-title {
  font-weight: 600;
  font-size: 14px;
}

.drop-subtitle {
  font-size: 12px;
  margin-top: 6px;
  color: #6b7280;
}

.filepaths-body {
  gap: 12px;
  display: flex;
  flex-direction: column;
  height: 100%;
}

.popup-title {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  flex-grow: 1;
}

.popup-title-icon {
  width: 20px;
  height: 20px;
  opacity: 0.9;
  filter: brightness(0) invert(1);
}

.filepaths-modal {
  width: min(1100px, 94vw);
  height: min(560px, 88vh);
}

.filepaths-request-name {
  padding: 8px 12px;
  border: 1px solid #cfcfcf;
  border-radius: 6px;
  display: flex;
  gap: 8px;
  align-items: center;
  background: #ffffff;
  box-shadow: inset 0 1px 0 #f3f3f3;
}

.filepaths-request-name .label {
  font-weight: 600;
}

.filepaths-columns {
  display: flex;
  gap: 12px;
  flex: 1;
  width: 100%;
  min-height: 0;
}

.filepaths-column {
  flex: 1 1 0;
  min-width: 0;
  border: 1px solid #cfcfcf;
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-height: 0;
  background: #ffffff;
}

.filepaths-left {
  flex: 1;
}

.filepaths-right {
  flex: 1;
}

.filepaths-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-weight: 600;
}

.filepaths-os-select {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}

.filepaths-os-icon {
  width: 18px;
  height: 18px;
  opacity: 0.75;
}

.filepaths-select {
  height: 32px;
  border: 1px solid #d0d0d0;
  border-radius: 6px;
  padding: 4px 8px;
  background: #ffffff;
}

.filepaths-list {
  flex: 1;
  overflow-y: auto;
  overflow-x: hidden;
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-height: 0;
}

.filepaths-scroll {
  overflow-y: auto;
  max-height: 260px;
  padding-right: 4px;
}

.userpaths-scroll {
  overflow-y: auto;
  max-height: 260px;
  padding-right: 4px;
}

.filepaths-list-box {
  border: 1px solid #dcdcdc;
  border-radius: 8px;
  padding: 10px;
  background: #ffffff;
  overflow-x: hidden;
}

.filepaths-row {
  display: grid;
  grid-template-columns: 110px 1fr;
  gap: 6px;
  align-items: center;
  padding: 6px 0 12px;
  position: relative;
}

.filepaths-row::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 2px;
  height: 1px;
  background: #e2e2e2;
}

.filepaths-row:last-child {
  padding-bottom: 6px;
}

.filepaths-row:last-child::after {
  display: none;
}

.filepaths-key {
  font-weight: 600;
  text-transform: none;
}

.filepaths-value {
  background: none;
  border: none;
  text-align: left;
  color: #333;
  cursor: copy;
  font-size: 12px;
  white-space: normal;
  word-break: break-all;
}

.filepaths-value:hover {
  color: #0f5c84;
}

.filepaths-input {
  background: #fdfdfd;
  border: 1px solid #d0d0d0;
  border-radius: 6px;
  padding: 8px 10px;
  font-size: 12px;
  color: #333;
  cursor: copy;
  text-align: left;
  box-shadow: inset 0 1px 0 #f3f3f3;
}

.filepaths-md5 {
  display: block;
  margin-top: 4px;
  color: #5d7480;
  font-size: 11px;
  word-break: break-all;
}

.userpath-row {
  position: relative;
  grid-template-columns: 110px 1fr 56px;
  padding-right: 0;
  padding: 8px 0 12px;
}

.userpath-row::after {
  content: "";
  position: absolute;
  left: 0;
  right: 0;
  bottom: 3px;
  height: 1px;
  background: #e2e2e2;
}

.userpath-row:last-child::after {
  display: none;
}

.userpath-icons {
  position: static;
  display: flex;
  justify-content: flex-end;
  gap: 4px;
  margin-left: 8px;
}

.icon-button {
  width: 26px;
  height: 26px;
  border-radius: 6px;
  border: none;
  background: #e6eaef;
  color: #13415b;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.icon-button svg {
  width: 14px;
  height: 14px;
}

.icon-button.danger {
  background: #f3d6d6;
  color: #a3272b;
}

.userpath-form {
  border: 1px dashed #b3c2c1;
  border-radius: 8px;
  padding: 10px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.userpath-form input {
  padding: 6px 8px;
  border-radius: 6px;
  border: 1px solid #d0d0d0;
}

.userpath-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
}

.email-body {
  gap: 12px;
}

.email-field {
  display: flex;
  flex-direction: column;
  gap: 6px;
  font-size: 13px;
}

.email-field input,
.email-field textarea {
  border: 1px solid #d0d0d0;
  border-radius: 6px;
  padding: 8px;
  font-size: 13px;
}

.email-field .input-error {
  border-color: #d14343 !important;
}

.email-field .field-error {
  margin-top: 4px;
  font-size: 12px;
  color: #b42318;
}

.email-checkbox {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 13px;
}

.confirm-message {
  font-size: 14px;
  color: #333;
}

.small {
  padding: 6px 12px;
  font-size: 12px;
}

.empty-state {
  text-align: center;
  color: #6b7280;
  padding: 20px 0;
}
</style>
