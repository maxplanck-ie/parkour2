// Tabulator shows a column's headerTooltip instead of any name, so on a
// filterable column the hover text is only the filter help. Wrap that help
// in a tooltip that leads with the column name in bold.
function titleOf(column) {
  const el = column.getElement?.().querySelector(".tabulator-col-title");
  return (el?.textContent ?? "").replace(/\s+/g, " ").trim();
}

function withBoldTitle(help) {
  return (e, column) => {
    const text = typeof help === "function" ? help(e, column) : help;
    if (text instanceof HTMLElement) return text;
    const name = titleOf(column);
    const box = document.createElement("div");
    box.style.whiteSpace = "pre-wrap";
    const strong = document.createElement("strong");
    strong.textContent = name;
    // css_base.css resets font-weight on every element, so set it here.
    strong.style.fontWeight = "700";
    // Help that only repeats the column name adds nothing: show the name alone.
    if (String(text).trim() === name) box.append(strong);
    else box.append(strong, "\n", String(text));
    return box;
  };
}

// Recursively wrap string headerTooltips of columns that have a header filter.
export function withFilterTooltipTitles(columns) {
  return columns?.map((col) => {
    const out = { ...col };
    if (col.columns) out.columns = withFilterTooltipTitles(col.columns);
    if (col.headerFilter && typeof col.headerTooltip === "string")
      out.headerTooltip = withBoldTitle(col.headerTooltip);
    return out;
  });
}
