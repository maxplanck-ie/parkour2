import { withCellEditing } from "../utilities/statisticsCellEditing";
import iconSelectAll from "../assets/icons/action_select_all.svg";
import iconDeselectAll from "../assets/icons/action_deselect_all.svg";
import {
  numericFilterConfig,
  numericFilterExamples
} from "../utilities/numericHeaderFilter";
import { textFilterConfig } from "../utilities/textHeaderFilter";

function fixedNumber(value, digits = 2) {
  if (value === null || value === undefined || value === "") return "";
  const number = Number(value);
  return Number.isFinite(number) ? number.toFixed(digits) : value;
}

function escapeHtml(value) {
  return String(value ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function ellipsisContainer(value, align = "left", nativeTitle = true) {
  const finalValue =
    value === null || value === undefined || value === "" ? "-" : value;
  const escapedValue = escapeHtml(finalValue);
  const justifyContent = align === "right" ? "flex-end" : "flex-start";
  const titleAttr = nativeTitle ? ` title="${escapedValue}"` : "";
  return `
    <div style="padding: 4px 8px; display: flex; align-items: center; justify-content: ${justifyContent};">
      <span${titleAttr} style="padding: 8px 0px; overflow: hidden; white-space: nowrap; text-overflow: ellipsis;">${escapedValue}</span>
    </div>
  `;
}

function textFormatter(align = "left", nativeTitle = true) {
  return (cell) => ellipsisContainer(cell.getValue(), align, nativeTitle);
}

function fixedFormatter(digits = 2) {
  return (cell) =>
    ellipsisContainer(fixedNumber(cell.getValue(), digits), "right");
}

function withSequencesStatisticsColumnDefaults(columns) {
  return columns.map((column) => {
    if (!column.field || column.field === "selected") return column;
    const align = column.hozAlign === "right" ? "right" : "left";
    return {
      cssClass: column.frozen ? "right-border" : "regular-column",
      formatter: textFormatter(align),
      ...column
    };
  });
}

// Cells stored with the uploaded sequences; the others come from libraries and pools.
const SEQUENCES_STATISTICS_EDITORS = {
  reads_pf_sequenced: "millions",
  confident_reads: "number",
  optical_duplicates: "number",
  dupped_reads: "number",
  mapped_reads: "number",
  insert_size: "number",
  fragment_p10: "number",
  fragment_q1: "number",
  fragment_median: "number",
  fragment_q3: "number",
  fragment_p90: "number",
  fragments_total: "number",
  peak_count: "number",
  frip: "number",
  peak_genome_coverage: "number",
  uniq_mapped: "number",
  facility_comment: "textarea"
};

export function sequencesStatisticsColumnDefs(
  onSelectionChanged,
  onCellEdited
) {
  const columns = withSequencesStatisticsColumnDefaults([
    {
      field: "selected",
      title: "",
      width: 30,
      minWidth: 30,
      frozen: true,
      visible: true,
      headerVertical: false,
      headerSort: false,
      resizable: false,
      hozAlign: "center",
      cssClass: "checkbox-column right-border",
      clipboardCopyValue: () => "",
      formatter: (cell) =>
        `<input type="checkbox" title="Select" style="top:-4px" ${
          cell.getValue() ? "checked" : ""
        } />`,
      cellClick: (event, cell) => {
        const checkbox = event.target.closest('input[type="checkbox"]');
        if (!checkbox) return;
        const row = cell.getRow();
        row.update({ selected: checkbox.checked });
        onSelectionChanged?.(row.getData().row_id, checkbox.checked);
      }
    },
    {
      title: "Request",
      field: "request",
      minWidth: 75,
      visible: true,
      frozen: true,
      ...textFilterConfig()
    },
    {
      title: "Barcode",
      field: "barcode",
      minWidth: 70,
      visible: true,
      frozen: true,
      ...textFilterConfig()
    },
    {
      title: "Name",
      field: "name",
      minWidth: 80,
      visible: true,
      ...textFilterConfig(),
      formatter: textFormatter("left", false),
      tooltip: (event, cell) => cell.getValue() || ""
    },
    {
      title: "Lane",
      field: "lane_display",
      minWidth: 45,
      visible: true,
      ...textFilterConfig()
    },
    {
      title: "Pool",
      field: "pool",
      minWidth: 65,
      visible: true,
      ...textFilterConfig()
    },
    {
      title: "Protocol",
      field: "library_protocol",
      minWidth: 80,
      visible: true,
      ...textFilterConfig("Library Protocol")
    },
    {
      title: "Analysis",
      field: "analysis_type",
      minWidth: 70,
      visible: true,
      ...textFilterConfig("Analysis Type")
    },
    {
      title: "Requested Reads (M)",
      field: "reads_pf_requested",
      minWidth: 95,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(50, 10, 10, 30)
      ),
      hozAlign: "right"
    },
    {
      title: "Seq. Reads (M)",
      field: "reads_pf_sequenced",
      minWidth: 85,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v) / 1000000,
        numericFilterExamples(30, 10, 10, 50)
      ),
      formatter: (cell) => {
        const value = cell.getValue();
        if (value === null || value === undefined || value === "") {
          return ellipsisContainer("", "right");
        }
        return ellipsisContainer(fixedNumber(Number(value) / 1000000), "right");
      },
      hozAlign: "right"
    },
    {
      title: "Reads (%)",
      field: "reads_percent",
      minWidth: 55,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(100, 50, 80, 120)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Conf. Off-species",
      field: "confident_reads",
      minWidth: 95,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(5, 1, 0, 2)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Opt. Dup. (%)",
      field: "optical_duplicates",
      minWidth: 80,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(10, 1, 1, 5)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Dup. Reads (%)",
      field: "dupped_reads",
      minWidth: 75,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(30, 10, 10, 30)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Mapped (%)",
      field: "mapped_reads",
      minWidth: 75,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(90, 50, 70, 95)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Insert",
      field: "insert_size",
      minWidth: 55,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(400, 100, 150, 350)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragment P10",
      field: "fragment_p10",
      minWidth: 75,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(100, 50, 50, 150)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragment Q1",
      field: "fragment_q1",
      minWidth: 70,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(150, 100, 100, 200)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragment Median",
      field: "fragment_median",
      minWidth: 90,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(200, 100, 150, 300)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragment Q3",
      field: "fragment_q3",
      minWidth: 70,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(300, 150, 200, 400)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragment P90",
      field: "fragment_p90",
      minWidth: 75,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(500, 300, 300, 700)
      ),
      hozAlign: "right"
    },
    {
      title: "Fragments Counted",
      field: "fragments_total",
      minWidth: 100,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(1000000, 1000, 10000, 1000000)
      ),
      hozAlign: "right"
    },
    {
      title: "Peaks",
      field: "peak_count",
      minWidth: 65,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(10000, 1000, 1000, 50000)
      ),
      hozAlign: "right"
    },
    {
      title: "FRiP",
      field: "frip",
      minWidth: 60,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(0.2, 0.1, 0.1, 0.3)
      ),
      formatter: fixedFormatter(3),
      hozAlign: "right"
    },
    {
      title: "Peak Genome Coverage",
      field: "peak_genome_coverage",
      minWidth: 100,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(0.01, 0.005, 0.005, 0.02)
      ),
      formatter: fixedFormatter(4),
      hozAlign: "right"
    },
    {
      title: "Unique Pairs (%)",
      field: "uniq_mapped",
      minWidth: 90,
      visible: true,
      ...numericFilterConfig(
        (v) => Number(v),
        numericFilterExamples(50, 30, 40, 70)
      ),
      formatter: fixedFormatter(),
      hozAlign: "right"
    },
    {
      title: "Facility Comment",
      field: "facility_comment",
      minWidth: 160,
      visible: true,
      ...textFilterConfig("Facility Comment")
    }
  ]);
  return withCellEditing(columns, SEQUENCES_STATISTICS_EDITORS, onCellEdited);
}

export function sequencesStatisticsGroupHeader(value, count, data) {
  const row = data?.[0] || {};
  const title = row.flowcell_id || value;
  const metadata = [
    `Date: ${row.create_time_display || "-"}`,
    `Sequencer: ${row.sequencer || "-"}`
  ].join(", ");

  return `
    <div style="display: flex; justify-content: flex-start; align-items: center; min-width: 0;">
      <div style="display: flex; align-items: center; min-width: 0;">
        <span style="font-weight: bold; font-size: 12px; color: #333;">${title}</span><span style="display: inline-block; font-weight: normal; font-size: 12px; margin-left: 6px; color: black;">(${metadata})</span>
        <div class="group-action-buttons-container" style="position: sticky; gap: 5px;">
          <div title="Select All" class="group-action-button" onclick="handleGroupButtonClick(event, '${value}', 'selectAll')">
            <img src="${iconSelectAll}" alt="Select All" width="24" height="24" />
          </div>
          <div title="Deselect All" class="group-action-button" onclick="handleGroupButtonClick(event, '${value}', 'deselectAll')">
            <img src="${iconDeselectAll}" alt="Deselect All" width="24" height="24" />
          </div>
        </div>
      </div>
    </div>
  `;
}

export function formatSequencesStatisticsDate(value) {
  if (!value) return "";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return String(value);
  return new Intl.DateTimeFormat("de-DE").format(date);
}

export function uniqueSequencesStatisticsValues(rows, field) {
  return [
    ...new Set(
      rows
        .map((row) => row[field])
        .filter(
          (value) => value !== null && value !== undefined && value !== ""
        )
        .map(String)
    )
  ].sort((a, b) => a.localeCompare(b, undefined, { sensitivity: "base" }));
}

export function sequencesStatisticsRowMatchesSearch(row, query) {
  const normalizedQuery = String(query || "")
    .trim()
    .toLowerCase();
  if (!normalizedQuery) return true;
  return Object.values(row).some((value) =>
    (Array.isArray(value) ? value.join(", ") : String(value ?? ""))
      .toLowerCase()
      .includes(normalizedQuery)
  );
}

export function sequencesStatisticsExportColumns() {
  return [
    { header: "Flowcell ID", key: "flowcell_id", width: 18, excelType: "text" },
    {
      header: "Date",
      key: "create_time_display",
      width: 14,
      excelType: "text"
    },
    { header: "Sequencer", key: "sequencer", width: 22, excelType: "text" },
    { header: "Request", key: "request", width: 28, excelType: "text" },
    { header: "Barcode", key: "barcode", width: 16, excelType: "text" },
    { header: "Name", key: "name", width: 24, excelType: "text" },
    { header: "Lane", key: "lane_display", width: 14, excelType: "text" },
    { header: "Pool", key: "pool", width: 18, excelType: "text" },
    {
      header: "Library Protocol",
      key: "library_protocol",
      width: 24,
      excelType: "text"
    },
    {
      header: "Analysis Type",
      key: "analysis_type",
      width: 20,
      excelType: "text"
    },
    {
      header: "Requested Reads (M)",
      key: "reads_pf_requested",
      width: 22,
      excelType: "number"
    },
    {
      header: "Sequenced Reads PF (M)",
      key: "reads_pf_sequenced_m",
      width: 22,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Reads (%)",
      key: "reads_percent",
      width: 14,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Confident Off-species Reads",
      key: "confident_reads",
      width: 26,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Optical Duplicates (%)",
      key: "optical_duplicates",
      width: 22,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Duplicated Reads (%)",
      key: "dupped_reads",
      width: 20,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Mapped Reads (%)",
      key: "mapped_reads",
      width: 18,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Insert Size",
      key: "insert_size",
      width: 16,
      excelType: "number"
    },
    {
      header: "Fragment P10",
      key: "fragment_p10",
      width: 14,
      excelType: "number"
    },
    {
      header: "Fragment Q1",
      key: "fragment_q1",
      width: 14,
      excelType: "number"
    },
    {
      header: "Fragment Median",
      key: "fragment_median",
      width: 18,
      excelType: "number"
    },
    {
      header: "Fragment Q3",
      key: "fragment_q3",
      width: 14,
      excelType: "number"
    },
    {
      header: "Fragment P90",
      key: "fragment_p90",
      width: 14,
      excelType: "number"
    },
    {
      header: "Fragments Counted",
      key: "fragments_total",
      width: 20,
      excelType: "number"
    },
    { header: "Peaks", key: "peak_count", width: 12, excelType: "number" },
    {
      header: "FRiP",
      key: "frip",
      width: 10,
      excelType: "number",
      decimalPlaces: 3
    },
    {
      header: "Peak Genome Coverage",
      key: "peak_genome_coverage",
      width: 24,
      excelType: "number",
      decimalPlaces: 4
    },
    {
      header: "Unique Pairs (%)",
      key: "uniq_mapped",
      width: 18,
      excelType: "number",
      decimalPlaces: 2
    },
    {
      header: "Facility Comment",
      key: "facility_comment",
      width: 40,
      excelType: "text"
    }
  ];
}
