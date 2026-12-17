<template>
  <div class="parent-container">
    <div v-if="loading || fakeLoading" class="loading-overlay">
      <div v-if="!fakeLoading" class="spinner"></div>
      <p v-if="!fakeLoading">
        Loading
        <span style="font-weight: bold">Sequenced Samples Statistics</span>...
      </p>
    </div>

    <div class="header">
      <img
        :src="iconStatisticsHeader"
        alt="Sequenced Samples Statistics"
        class="statistics-header-icon"
      />
      <div class="header-title">Sequenced Samples Statistics</div>

      <div class="sticky-actions">
        <div class="search-bar">
          <input v-model="searchQuery" type="text" placeholder="Search" />
          <font-awesome-icon
            icon="fa-solid fa-magnifying-glass"
            style="color: darkgrey"
          />
        </div>

        <div class="button-popup-wrapper">
          <button
            id="toggleSequencesAdvancedFiltersButton"
            class="header-button"
            @click="toggleAdvancedFilters"
          >
            <font-awesome-icon icon="fa-solid fa-filter" />
            <span>Advanced Filters</span>
          </button>
          <div
            v-if="showAdvancedFilters"
            id="sequencesAdvancedFiltersPopup"
            class="button-popup-container statistics-filters-popup"
          >
            <div class="filter-item date-filter-item">
              <label for="sequencesStartDate">From</label>
              <DateInput
                id="sequencesStartDate"
                v-model="startDateString"
                :class="{ 'invalid-date': !startDateValid }"
                @update:model-value="handleDateChange('start', $event)"
              />
            </div>
            <div class="filter-item date-filter-item">
              <label for="sequencesEndDate">To</label>
              <DateInput
                id="sequencesEndDate"
                v-model="endDateString"
                :class="{ 'invalid-date': !endDateValid }"
                @update:model-value="handleDateChange('end', $event)"
              />
            </div>
            <div class="filter-item">
              <label for="sequencesSequencer">Sequencer</label>
              <select id="sequencesSequencer" v-model="filters.sequencer">
                <option value="">All Sequencers</option>
                <option v-for="value in sequencerOptions" :key="value">
                  {{ value }}
                </option>
              </select>
            </div>
            <div class="filter-item">
              <label for="sequencesProtocol">Library Protocol</label>
              <select id="sequencesProtocol" v-model="filters.protocol">
                <option value="">All Library Protocols</option>
                <option v-for="value in protocolOptions" :key="value">
                  {{ value }}
                </option>
              </select>
            </div>
            <div class="filter-item">
              <label for="sequencesAnalysisType">Analysis Type</label>
              <select id="sequencesAnalysisType" v-model="filters.analysisType">
                <option value="">All Analysis Types</option>
                <option v-for="value in analysisTypeOptions" :key="value">
                  {{ value }}
                </option>
              </select>
            </div>
            <button class="reset-button" @click="resetAdvancedFilters">
              Reset Filters
            </button>
          </div>
        </div>

        <GroupToggleButton
          id="toggleAllSequencesFlowcellsButton"
          :open="allFlowcellsOpen"
          @click="toggleAllFlowcells"
        />

        <div class="button-popup-wrapper">
          <button
            id="toggleSequencesSelectColumnsButton"
            class="header-button"
            @click="toggleSelectColumns"
          >
            <font-awesome-icon icon="fa-solid fa-columns" />
            <span>Select Columns</span>
          </button>
          <div
            v-if="showSelectColumns"
            id="sequencesSelectColumnsPopup"
            class="button-popup-container"
            style="
              left: -50px;
              width: 250px;
              max-height: 473px;
              display: flex;
              flex-direction: column;
              padding: 10px 10px 5px 10px;
            "
          >
            <ul
              style="
                padding: 5px 7px 7px;
                margin: 0;
                flex-grow: 1;
                overflow-y: auto;
              "
            >
              <li
                v-for="(column, index) in columnsList"
                :key="index"
                style="list-style: none"
              >
                <template
                  v-if="
                    column.field !== 'selected' ||
                    (column.field === 'selected' && column.visible == false)
                  "
                >
                  <label>
                    <input
                      type="checkbox"
                      v-model="column.visible"
                      @change="toggleColumnVisibility(column)"
                    />
                    <span>{{ column.title }}</span>
                  </label>
                </template>
              </li>
            </ul>
            <div
              style="
                padding-top: 8px;
                border-top: 1px solid #eee;
                display: flex;
                flex-direction: column;
              "
            >
              <button @click="resetColumnVisibility" class="reset-button">
                Reset Visibility Settings
              </button>
              <button
                style="margin-bottom: 5px"
                @click="resetColumnWidths"
                class="reset-button"
              >
                Reset Width Settings
              </button>
            </div>
          </div>
        </div>

        <button
          class="header-button"
          id="openSequencesStatisticsExportPopupButton"
          @click="handleExportClick"
        >
          <font-awesome-icon icon="fa-solid fa-file-excel" />
          <span>Export to Excel</span>
        </button>
      </div>
    </div>

    <div class="table-container">
      <LiteTabulatorTable
        ref="tableRef"
        table-id="sequencesStatisticsTable"
        :row-data="filteredRows"
        :column-defs="columnsList"
        group-by="flowcell_group"
        :group-sort="{ field: 'flowcell_group', order: 'desc' }"
        :group-start-open="false"
        :table-options="tableOptions"
        @groups-open-change="allFlowcellsOpen = $event"
      />
    </div>

    <div
      v-if="showExportPopup"
      class="popup-overlay"
      @dragover.prevent="handleDragOver"
      @drop="handleDrop"
      @dragenter="handleDragEnter"
      @dragleave="handleDragLeave"
      :class="{ 'drag-over': isDragOver }"
    >
      <div class="drag-drop-indicator">
        <div
          style="
            display: flex;
            justify-content: center;
            align-items: center;
            height: 200px;
          "
        >
          <p>
            Drop <span style="font-weight: bold">XLSX or XLSM file</span> here
            to upload as <span style="font-weight: bold">template</span>
          </p>
        </div>
      </div>
      <div
        v-if="!isDragOver"
        class="popup-container statistics-export-popup"
        :style="{ width: '670px', height: '500px' }"
      >
        <div class="popup-header">
          <span class="popup-title">Export Options</span>
          <span
            class="popup-info-button"
            @mouseover="showExportHelpTooltip = true"
            @mouseleave="showExportHelpTooltip = false"
          >
            ?
            <div v-if="showExportHelpTooltip" class="tooltip-box">
              <div class="tooltip-scroll">
                <div class="tooltip-title">Export Guide</div>
                <p class="tooltip-intro">
                  Use export when you want to download the table data to Excel.
                  You can export only the rows you selected, or the full
                  filtered result set for the current page.
                </p>
                <section class="tooltip-section">
                  <div class="tooltip-section-title">Basic export choices</div>
                  <ul class="tooltip-list">
                    <li>
                      <strong>Export selected</strong> downloads only the rows
                      you selected in the table.
                    </li>
                    <li>
                      <strong>Export all</strong> downloads the full result set
                      for the current export view.
                    </li>
                    <li>
                      Use search and filters first if you want to narrow the
                      exported dataset.
                    </li>
                  </ul>
                </section>
                <section class="tooltip-section">
                  <div class="tooltip-section-title">
                    How template files work
                  </div>
                  <ol class="tooltip-list tooltip-steps">
                    <li>
                      Start by exporting with
                      <strong>Export without any additional sheets</strong>.
                      This creates the base Excel file and keeps the original
                      <strong>Parkour</strong> sheet.
                    </li>
                    <li>
                      Open that file in Excel and add your own extra sheets for
                      notes, calculations, or reporting.
                    </li>
                    <li>
                      Upload the edited file here as a reusable template. It
                      will appear in the list of available templates.
                    </li>
                    <li>
                      Later, when you export using that template, Parkour
                      replaces only the <strong>Parkour</strong> sheet with
                      fresh data and keeps your extra sheets unchanged.
                    </li>
                  </ol>
                </section>
                <section class="tooltip-section">
                  <div class="tooltip-section-title">When to use this</div>
                  <ul class="tooltip-list">
                    <li>
                      Download a snapshot of the current data for review or
                      sharing.
                    </li>
                    <li>
                      Reuse a prepared Excel layout with additional custom
                      sheets.
                    </li>
                    <li>
                      Keep Parkour data up to date inside your existing
                      reporting workbook.
                    </li>
                  </ul>
                </section>
              </div>
            </div>
          </span>
          <button class="popup-close-button" @click="closeExportPopup">
            &times;
          </button>
        </div>
        <div class="popup-body">
          <div class="export-section">
            <div style="font-weight: bold; margin-bottom: 8px">
              Export Options:
            </div>
            <div class="export-selection-radio-option">
              <input
                id="sequences-export-selected"
                v-model="exportSelection"
                type="radio"
                value="selected"
                :disabled="!hasSelectedRows"
              />
              <label
                for="sequences-export-selected"
                :class="{ disabled: !hasSelectedRows }"
              >
                Export selected sequenced samples statistics
              </label>
            </div>
            <div class="export-selection-radio-option">
              <input
                id="sequences-export-all"
                v-model="exportSelection"
                type="radio"
                value="all"
              />
              <label for="sequences-export-all">
                Export all sequenced samples statistics
              </label>
            </div>
          </div>
          <div class="export-section" style="height: 100%">
            <div style="font-weight: bold; margin-bottom: 8px">
              Upload additional excel sheet templates to append:
            </div>
            <div class="file-list-section">
              <div class="file-item">
                <div class="file-info">
                  <img
                    :src="iconExportTemplateFile"
                    alt="Export without any additional sheets"
                    width="24"
                    height="24"
                    style="display: block"
                  />
                  <span>Export without any additional sheets</span>
                </div>
                <div class="file-actions">
                  <div
                    class="file-actions-radio-button"
                    style="border: none; margin-right: 5px"
                  >
                    <input
                      id="sequences-without-file"
                      v-model="selectedFile"
                      type="radio"
                      title="Select"
                      :value="defaultExportTemplateSelection"
                    />
                  </div>
                </div>
              </div>
              <div
                v-for="(file, index) in uploadedExportTemplates"
                :key="index"
                class="file-item"
              >
                <div class="file-info">
                  <img
                    :src="iconExportTemplateFileLines"
                    :alt="file.name"
                    width="24"
                    height="24"
                    style="display: block"
                  />
                  <span>{{ file.name }}</span>
                </div>
                <div class="file-actions">
                  <button
                    class="download-button"
                    title="Download Original File"
                    @click.stop="downloadExportTemplate(file)"
                  >
                    <img
                      :src="iconExportDownload"
                      alt="Download"
                      width="24"
                      height="24"
                      style="display: block"
                    />
                  </button>
                  <button
                    class="remove-button"
                    title="Remove File"
                    @click.stop="removeExportTemplate(index)"
                  >
                    <img
                      :src="iconExportRemove"
                      alt="Remove"
                      width="24"
                      height="24"
                      style="display: block"
                    />
                  </button>
                  <div class="file-actions-radio-button">
                    <input
                      :id="'sequences-file-radio-' + index"
                      v-model="selectedFile"
                      type="radio"
                      title="Select File"
                      :value="file"
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
        <div class="popup-footer">
          <div class="file-upload-section">
            <label
              for="sequences-file-upload"
              class="file-upload-label"
              title="Upload additional sheet to append to the exported sheet."
            >
              <img
                :src="iconExportUpload"
                alt="Upload"
                width="24"
                height="24"
                style="display: block; margin-right: 4px"
              />
              <span>Upload</span>
            </label>
            <input
              id="sequences-file-upload"
              type="file"
              accept=".xlsx,.xlsm"
              style="display: none"
              @change="uploadExportTemplate"
            />
          </div>
          <button class="popup-button yes-button" @click="handleExport">
            OK
          </button>
          <button class="popup-button" @click="closeExportPopup">Cancel</button>
        </div>
      </div>
    </div>
  </div>
</template>

<script>
import {
  computed,
  getCurrentInstance,
  nextTick,
  onBeforeUnmount,
  onMounted,
  reactive,
  ref
} from "vue";
import {
  useLocalStorage,
  useEventListener,
  onKeyStroke,
  useDebounceFn
} from "@vueuse/core";
import { saveAs } from "file-saver";
import LiteTabulatorTable from "../components/TabulatorTableLite.vue";
import GroupToggleButton from "../components/GroupToggleButton.vue";
import DateInput from "../components/DateInput.vue";
import {
  formatSequencesStatisticsDate,
  sequencesStatisticsColumnDefs,
  sequencesStatisticsExportColumns,
  sequencesStatisticsGroupHeader,
  sequencesStatisticsRowMatchesSearch,
  uniqueSequencesStatisticsValues
} from "../constants/sequencesStatisticsConsts";
import {
  createAxiosObject,
  formatDateForInput,
  handleError,
  isValidDate,
  showNotification,
  urlStringStartsWith,
  createExcelExportBlob,
  buildExcelExportFilename,
  buildExcelDownloadFilename,
  isSupportedExcelTemplateFile,
  trackModalOpen,
  trackModalSave
} from "../utilities/utilityFunctions";
import { getToday } from "../utilities/dateUtils";
import { saveEditedCell } from "../utilities/statisticsCellEditing";
import iconExportTemplateFile from "../assets/icons/export_template.svg";
import iconExportTemplateFileLines from "../assets/icons/export_template_lines.svg";
import iconExportDownload from "../assets/icons/export_download.svg";
import iconExportRemove from "../assets/icons/export_remove.svg";
import iconExportUpload from "../assets/icons/export_upload.svg";
import iconStatisticsHeader from "../assets/icons/header_statistics.svg";

const VISIBILITY_KEY = "sequencesStatisticsColumnVisibility";
const WIDTHS_KEY = "sequencesStatisticsColumnWidthsV2";
const DATE_FILTER_DEBOUNCE_MS = 500;
const axiosRef = createAxiosObject();
const urlStringStart = urlStringStartsWith();
const TEMPLATE_API_URL = `${urlStringStart}/api/sequences-statistics-templates`;
const DEFAULT_EXPORT_TEMPLATE_SELECTION = "without-file";
const today = getToday();
const twoMonthsAgo = new Date(today);
twoMonthsAgo.setMonth(today.getMonth() - 2);

export default {
  name: "SequencesStatistics",
  components: {
    LiteTabulatorTable,
    GroupToggleButton,
    DateInput
  },
  setup() {
    const instance = getCurrentInstance();
    const tableRef = ref(null);
    const allFlowcellsOpen = ref(false);
    const loading = ref(true);
    const fakeLoading = ref(false);
    const rows = ref([]);
    const columnsList = ref([]);
    const searchQuery = ref("");
    const showExportPopup = ref(false);
    const showExportHelpTooltip = ref(false);
    const isDragOver = ref(false);
    const uploadedExportTemplates = ref([]);
    const selectedFile = ref(DEFAULT_EXPORT_TEMPLATE_SELECTION);
    const exportSelection = ref("selected");
    const startDateString = ref(formatDateForInput(twoMonthsAgo));
    const endDateString = ref(formatDateForInput(today));
    const startDateValid = ref(true);
    const endDateValid = ref(true);
    const showAdvancedFilters = ref(false);
    const showSelectColumns = ref(false);
    const filters = reactive({
      sequencer: "",
      protocol: "",
      analysisType: ""
    });
    const columnWidths = useLocalStorage(WIDTHS_KEY, {});
    const columnVisibility = useLocalStorage(VISIBILITY_KEY, {});

    const tableOptions = {
      index: "row_id",
      placeholder: "No sequenced samples statistics to show.",
      initialSort: [{ column: "barcode", dir: "asc" }],
      groupHeader: sequencesStatisticsGroupHeader,
      fakeLoadingStart,
      fakeLoadingStop,
      groupContextMenu: [
        {
          label: "Select All",
          action: (event, group) => setGroupSelection(group.getKey(), true)
        },
        {
          label: "Unselect All",
          action: (event, group) => setGroupSelection(group.getKey(), false)
        }
      ],
      handleColumnResized: (column) => {
        const field = column.getField();
        if (!field) return;
        columnWidths.value = {
          ...columnWidths.value,
          [field]: column.getWidth()
        };
        flashTableLoading(50);
      },
      handleColumnVisibilityChanged: (field, visible) => {
        if (!field) return;
        columnVisibility.value = {
          ...columnVisibility.value,
          [field]: visible
        };
        const definition = columnsList.value.find(
          (column) => column.field === field
        );
        if (definition) definition.visible = visible;
        flashTableLoading(50);
      }
    };

    const sequencerOptions = computed(() =>
      uniqueSequencesStatisticsValues(rows.value, "sequencer")
    );
    const protocolOptions = computed(() =>
      uniqueSequencesStatisticsValues(rows.value, "library_protocol")
    );
    const analysisTypeOptions = computed(() =>
      uniqueSequencesStatisticsValues(rows.value, "analysis_type")
    );
    const filteredRows = computed(() =>
      rows.value.filter(
        (row) =>
          sequencesStatisticsRowMatchesSearch(row, searchQuery.value) &&
          (!filters.sequencer || row.sequencer === filters.sequencer) &&
          (!filters.protocol || row.library_protocol === filters.protocol) &&
          (!filters.analysisType || row.analysis_type === filters.analysisType)
      )
    );
    const hasSelectedRows = computed(() =>
      rows.value.some((row) => row.selected)
    );

    function setColumns() {
      const storedVisibility = columnVisibility.value;
      const storedWidths = columnWidths.value;

      const applySettings = (columns) => {
        return columns.map((column) => {
          if (column.field) {
            if (
              Object.prototype.hasOwnProperty.call(storedWidths, column.field)
            ) {
              column.width = storedWidths[column.field];
              if (column.minWidth && column.width < column.minWidth) {
                column.width = column.minWidth;
              }
            }
            if (
              Object.prototype.hasOwnProperty.call(
                storedVisibility,
                column.field
              )
            ) {
              column.visible = storedVisibility[column.field];
            } else {
              column.visible = column.visible ?? true;
            }
          }
          return column;
        });
      };

      columnsList.value = applySettings(
        sequencesStatisticsColumnDefs(
          updateSourceSelection,
          saveEditedSequenceCell
        )
      );
      const selectionColumn = columnsList.value.find(
        (column) => column.field === "selected"
      );
      if (selectionColumn) selectionColumn.visible = true;
      const hasVisibleDataColumn = columnsList.value.some(
        (column) => column.field !== "selected" && column.visible !== false
      );
      if (!hasVisibleDataColumn) {
        columnsList.value.forEach((column) => {
          if (column.field !== "selected") column.visible = true;
        });
        columnVisibility.value = {};
      }
    }

    function saveEditedSequenceCell(cell) {
      const tableRow = cell.getRow();
      const data = tableRow.getData();
      return saveEditedCell({
        axios: axiosRef,
        url: `${urlStringStart}/api/sequences_statistics/${data.pk}/cell/`,
        key: data.barcode,
        cell,
        onError: handleError,
        onSaved: (field, value) => {
          const row = rows.value.find((item) => item.row_id === data.row_id);
          if (!row) return;
          row[field] = value;
          if (field !== "reads_pf_sequenced") return;
          const requested = Number(row.reads_pf_requested);
          const sequenced = Number(value);
          row.reads_pf_sequenced_m = value === null ? "" : sequenced / 1000000;
          row.reads_percent =
            value !== null && requested > 0
              ? (sequenced / 1000000 / requested) * 100
              : "";
          tableRow.update({
            reads_pf_sequenced_m: row.reads_pf_sequenced_m,
            reads_percent: row.reads_percent
          });
        }
      });
    }

    function updateSourceSelection(rowId, selected) {
      const row = rows.value.find((item) => item.row_id === rowId);
      if (row) row.selected = selected;
    }

    function setGroupSelection(groupKey, selected) {
      rows.value.forEach((row) => {
        if (row.flowcell_group === groupKey) row.selected = selected;
      });
      const group = tableRef.value
        ?.getTable()
        ?.getGroups()
        .find((item) => item.getKey() === groupKey);
      if (group && group._group && !group._group.visible) {
        group.getElement()?.click();
      }
      group?.getRows().forEach((row) => row.update({ selected }));
    }

    function handleGroupButtonClick(event, groupValue, action) {
      event?.stopPropagation?.();
      if (action === "selectAll") {
        setGroupSelection(groupValue, true);
        return;
      }
      if (action === "deselectAll") {
        setGroupSelection(groupValue, false);
      }
    }

    async function fetchRows() {
      if (!validateDateRange()) return;
      loading.value = true;
      try {
        const response = await axiosRef.get(
          `${urlStringStart}/api/sequences_statistics/`,
          {
            params: {
              start: `${startDateString.value}T00:00:00`,
              end: `${endDateString.value}T23:59:59`
            }
          }
        );
        rows.value = response.data.map((row, index) => {
          const requested = Number(row.reads_pf_requested);
          const sequenced = Number(row.reads_pf_sequenced);
          const readsPercent =
            Number.isFinite(requested) &&
            requested > 0 &&
            Number.isFinite(sequenced)
              ? (sequenced / 1000000 / requested) * 100
              : "";
          return {
            ...row,
            selected: false,
            row_id: `${row.pk}_${row.barcode || index}`,
            lane_display: Array.isArray(row.lane)
              ? row.lane.join(", ")
              : row.lane,
            reads_percent: readsPercent,
            reads_pf_sequenced_m:
              row.reads_pf_sequenced === null ||
              row.reads_pf_sequenced === undefined ||
              row.reads_pf_sequenced === ""
                ? ""
                : Number(row.reads_pf_sequenced) / 1000000,
            flowcell_group: `${row.pk}_${row.flowcell_id || ""}`,
            create_time_display: formatSequencesStatisticsDate(row.create_time)
          };
        });
      } catch (error) {
        handleError(error);
        rows.value = [];
      } finally {
        loading.value = false;
      }
    }

    function validateDateRange() {
      startDateValid.value = isValidDate(startDateString.value);
      endDateValid.value = isValidDate(endDateString.value);
      if (!startDateValid.value || !endDateValid.value) return false;
      if (startDateString.value > endDateString.value) {
        startDateValid.value = false;
        endDateValid.value = false;
        showNotification("Start date must precede end date.", "warning");
        return false;
      }
      return true;
    }

    const scheduleDateReload = useDebounceFn(
      fetchRows,
      DATE_FILTER_DEBOUNCE_MS
    );

    function handleDateChange(type, value) {
      if (type === "start") {
        startDateString.value = value;
        startDateValid.value = isValidDate(value);
      } else {
        endDateString.value = value;
        endDateValid.value = isValidDate(value);
      }
      if (!startDateValid.value || !endDateValid.value) return;
      scheduleDateReload();
    }

    function toggleAdvancedFilters() {
      showAdvancedFilters.value = !showAdvancedFilters.value;
      if (showAdvancedFilters.value) showSelectColumns.value = false;
    }

    function toggleAllFlowcells() {
      tableRef.value?.toggleAllGroups();
    }

    function toggleSelectColumns() {
      showSelectColumns.value = !showSelectColumns.value;
      if (showSelectColumns.value) showAdvancedFilters.value = false;
    }

    function resetAdvancedFilters() {
      Object.assign(filters, { sequencer: "", protocol: "", analysisType: "" });
    }

    function handleExportClick() {
      exportSelection.value = hasSelectedRows.value ? "selected" : "all";
      showExportPopup.value = true;
      showExportHelpTooltip.value = false;
      isDragOver.value = false;
      showAdvancedFilters.value = false;
      showSelectColumns.value = false;
      trackModalOpen("sequences-statistics-export");
    }

    function closeExportPopup() {
      showExportPopup.value = false;
      showExportHelpTooltip.value = false;
      isDragOver.value = false;
      selectedFile.value = DEFAULT_EXPORT_TEMPLATE_SELECTION;
    }

    async function fetchExportTemplates() {
      try {
        const response = await axiosRef.get(`${TEMPLATE_API_URL}/`);
        uploadedExportTemplates.value = response.data;
      } catch (error) {
        handleError(error);
      }
    }

    async function uploadExportTemplate(event) {
      const file = event.target.files?.[0];
      await uploadExportTemplateFile(file);
      event.target.value = "";
    }

    async function downloadExportTemplate(file) {
      if (!file?.id) return;
      try {
        const response = await axiosRef.get(
          `${TEMPLATE_API_URL}/${file.id}/download/`,
          {
            responseType: "blob"
          }
        );
        saveAs(
          response.data,
          buildExcelDownloadFilename(
            "SequenceStatistics",
            file.name,
            response.data?.type
          )
        );
      } catch {
        showNotification("File download failed.", "error");
      }
    }

    async function removeExportTemplate(index) {
      const file = uploadedExportTemplates.value[index];
      if (!file?.id) return;
      try {
        await axiosRef.delete(`${TEMPLATE_API_URL}/${file.id}/remove/`);
        uploadedExportTemplates.value.splice(index, 1);
        showNotification("File removed successfully.", "success");
      } catch {
        showNotification("File removal failed.", "error");
      } finally {
        selectedFile.value = DEFAULT_EXPORT_TEMPLATE_SELECTION;
      }
    }

    function handleDragOver(event) {
      event.preventDefault();
      isDragOver.value = true;
    }

    function handleDragEnter(event) {
      event.preventDefault();
      isDragOver.value = true;
    }

    function handleDragLeave(event) {
      if (!event.currentTarget.contains(event.relatedTarget)) {
        isDragOver.value = false;
      }
    }

    async function handleDrop(event) {
      event.preventDefault();
      isDragOver.value = false;
      const files = event.dataTransfer.files;
      if (files.length > 1) {
        showNotification("Upload only one XLSX or XLSM file.", "error");
        return;
      }
      await uploadExportTemplateFile(files[0]);
    }

    async function uploadExportTemplateFile(file) {
      if (!file) return;
      if (!isSupportedExcelTemplateFile(file)) {
        showNotification("Upload a valid XLSX or XLSM file.", "error");
        return;
      }
      const formData = new FormData();
      formData.append("file", file);
      try {
        await axiosRef.post(`${TEMPLATE_API_URL}/upload/`, formData, {
          headers: {
            "Content-Type": "multipart/form-data"
          }
        });
        showNotification("File uploaded successfully.", "success");
        await fetchExportTemplates();
      } catch {
        showNotification("File upload failed.", "error");
      } finally {
        selectedFile.value = DEFAULT_EXPORT_TEMPLATE_SELECTION;
      }
    }

    async function handleExport() {
      const allRows = getRowsForExport();
      if (!allRows.length) {
        showNotification(
          "No sequenced samples statistics available for export.",
          "warning"
        );
        return;
      }
      // RELACS libraries hold one value per demultiplexed sample for some
      // metrics, which the flat export columns cannot represent.
      const exportRows = allRows.filter((row) => !row.demuxed_samples);
      const skippedCount = allRows.length - exportRows.length;
      if (skippedCount) {
        showNotification(
          `${skippedCount} rows were skipped because RELACS hold multiple values for some metrics.`,
          "warning"
        );
      }
      if (!exportRows.length) {
        return;
      }
      try {
        const formattedDate = new Date().toISOString().split("T")[0];
        const selectedTemplate =
          selectedFile.value !== DEFAULT_EXPORT_TEMPLATE_SELECTION
            ? selectedFile.value
            : null;
        const filename =
          exportSelection.value === "selected"
            ? `${formattedDate}_selected_sequence_statistics`
            : `${formattedDate}_sequence_statistics`;
        const blob = await createExcelExportBlob({
          rows: exportRows,
          exportColumns: sequencesStatisticsExportColumns(),
          axiosInstance: axiosRef,
          templateDownloadUrl:
            selectedTemplate !== null
              ? `${TEMPLATE_API_URL}/${selectedTemplate.id}/download/`
              : null,
          templateFileName: selectedTemplate?.name || ""
        });
        saveAs(
          blob,
          buildExcelExportFilename(filename, selectedTemplate?.name || "")
        );
        trackModalSave(
          "sequences-statistics-export",
          "Sequences statistics file exported"
        );
      } catch (error) {
        showNotification(
          "Error during export. Please try again.\n" + error,
          "error"
        );
      } finally {
        closeExportPopup();
      }
    }

    function getRowsForExport() {
      return exportSelection.value === "selected"
        ? rows.value.filter((row) => row.selected)
        : filteredRows.value;
    }

    function toggleColumnVisibility(column) {
      tableRef.value?.getTable()?.toggleColumn(column.field);
    }

    async function resetColumnVisibility() {
      columnVisibility.value = {};
      setColumns();
      flashTableLoading();
      await nextTick();
    }

    async function resetColumnWidths() {
      columnWidths.value = {};
      setColumns();
      flashTableLoading();
      await nextTick();
    }

    function flashTableLoading(delay = 300) {
      fakeLoadingStart();
      setTimeout(fakeLoadingStop, delay);
    }

    function fakeLoadingStart() {
      fakeLoading.value = true;
    }

    function fakeLoadingStop() {
      setTimeout(() => {
        fakeLoading.value = false;
      }, 300);
    }

    function handleDocumentClick(event) {
      const advancedPopup = document.getElementById(
        "sequencesAdvancedFiltersPopup"
      );
      const advancedButton = document.getElementById(
        "toggleSequencesAdvancedFiltersButton"
      );
      const columnsPopup = document.getElementById(
        "sequencesSelectColumnsPopup"
      );
      const columnsButton = document.getElementById(
        "toggleSequencesSelectColumnsButton"
      );
      const exportPopup = document.querySelector(".statistics-export-popup");
      const exportButton = document.getElementById(
        "openSequencesStatisticsExportPopupButton"
      );
      if (
        showAdvancedFilters.value &&
        !advancedPopup?.contains(event.target) &&
        !advancedButton?.contains(event.target)
      ) {
        showAdvancedFilters.value = false;
      }
      if (
        showSelectColumns.value &&
        !columnsPopup?.contains(event.target) &&
        !columnsButton?.contains(event.target)
      ) {
        showSelectColumns.value = false;
      }
      if (
        showExportPopup.value &&
        !exportPopup?.contains(event.target) &&
        !exportButton?.contains(event.target)
      ) {
        closeExportPopup();
      }
    }

    function handleKeyDown(event) {
      if (event.key !== "Escape") return;
      showAdvancedFilters.value = false;
      showSelectColumns.value = false;
      closeExportPopup();
    }

    onMounted(() => {
      fetchRows();
      fetchExportTemplates();
      window.handleGroupButtonClick = handleGroupButtonClick;
    });

    useEventListener(document, "click", handleDocumentClick);
    onKeyStroke("Escape", handleKeyDown);

    onBeforeUnmount(() => {
      scheduleDateReload.cancel();
      window.handleGroupButtonClick = null;
    });

    setColumns();

    return {
      tableRef,
      loading,
      fakeLoading,
      columnsList,
      searchQuery,
      showExportPopup,
      showExportHelpTooltip,
      isDragOver,
      uploadedExportTemplates,
      selectedFile,
      defaultExportTemplateSelection: DEFAULT_EXPORT_TEMPLATE_SELECTION,
      exportSelection,
      hasSelectedRows,
      iconExportTemplateFile,
      iconExportTemplateFileLines,
      iconExportDownload,
      iconExportRemove,
      iconExportUpload,
      iconStatisticsHeader,
      startDateString,
      endDateString,
      startDateValid,
      endDateValid,
      showAdvancedFilters,
      showSelectColumns,
      filters,
      tableOptions,
      sequencerOptions,
      protocolOptions,
      analysisTypeOptions,
      filteredRows,
      toggleAdvancedFilters,
      allFlowcellsOpen,
      toggleAllFlowcells,
      toggleSelectColumns,
      resetAdvancedFilters,
      handleDateChange,
      handleExportClick,
      closeExportPopup,
      handleExport,
      uploadExportTemplate,
      downloadExportTemplate,
      removeExportTemplate,
      handleDragOver,
      handleDragEnter,
      handleDragLeave,
      handleDrop,
      toggleColumnVisibility,
      resetColumnVisibility,
      resetColumnWidths
    };
  }
};
</script>

<style scoped>
.parent-container {
  width: 100%;
  height: 100%;
  display: flex;
  flex-direction: column;
  padding: 10px;
}

.table-container {
  flex: 1;
  overflow-x: auto;
  overflow-y: auto;
  position: relative;
}

.table-container :deep(.tabulator),
.table-container :deep(.tabulator *),
.table-container :deep(.tabulator *::before),
.table-container :deep(.tabulator *::after) {
  box-sizing: border-box;
}

.tabulator-tooltip {
  max-width: 420px;
  white-space: normal;
  overflow-wrap: anywhere;
  word-break: break-word;
}
</style>
