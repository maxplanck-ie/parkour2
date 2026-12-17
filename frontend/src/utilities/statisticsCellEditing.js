const MILLION = 1000000;

// Editor for counts that are stored as units but shown in millions.
function millionsEditor(cell, onRendered, success, cancel) {
  const input = document.createElement("input");
  input.type = "number";
  input.step = "any";
  input.className = "form-control form-control-sm";
  const stored = cell.getValue();
  input.value =
    stored === null || stored === undefined || stored === ""
      ? ""
      : Number(stored) / MILLION;

  let finished = false;
  const finish = (commit) => {
    if (finished) return;
    finished = true;
    const number = Number(input.value);
    if (!commit || (input.value !== "" && !Number.isFinite(number))) {
      cancel();
    } else {
      success(input.value === "" ? "" : Math.round(number * MILLION));
    }
  };
  input.addEventListener("blur", () => finish(true));
  input.addEventListener("keydown", (event) => {
    if (event.key === "Enter") finish(true);
    if (event.key === "Escape") finish(false);
  });
  onRendered(() => {
    input.focus();
    input.select();
  });
  return input;
}

// editorTypes: { field: "number" | "input" | "textarea" | "millions" }.
// Marks those columns editable and calls onCellEdited(cell) after each change.
export function withCellEditing(columns, editorTypes, onCellEdited) {
  return columns.map((column) => {
    const type = editorTypes[column.field];
    if (!type) return column;
    return {
      ...column,
      editor: type === "millions" ? millionsEditor : type,
      ...(type === "number" ? { editorParams: { step: "any" } } : {}),
      ...(type === "textarea"
        ? { editorParams: { enterSubmit: true, shiftEnterNewLine: true } }
        : {}),
      cellEdited: onCellEdited
    };
  });
}

// Send one edited cell to the server; on failure the cell goes back to its old value.
// Returns true when saved.
export async function saveEditedCell({
  axios,
  url,
  key,
  cell,
  onError,
  onSaved
}) {
  const field = cell.getField();
  const raw = cell.getValue();
  const value = raw === "" || raw === undefined ? null : raw;
  try {
    await axios.patch(url, { key, field, value });
  } catch (error) {
    cell.restoreOldValue();
    onError(error);
    return false;
  }
  onSaved(field, value);
  return true;
}
