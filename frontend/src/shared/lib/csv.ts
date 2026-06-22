const FORMULA_PREFIX_PATTERN = /^[=+\-@\t\r]/;

export type CsvCell = string | number | null | undefined;

export function escapeCsvCell(cell: CsvCell) {
  const raw = String(cell ?? "");
  const safe = FORMULA_PREFIX_PATTERN.test(raw) ? `'${raw}` : raw;
  return `"${safe.replace(/"/g, '""')}"`;
}

export function buildCsv(rows: CsvCell[][]) {
  return rows.map((row) => row.map(escapeCsvCell).join(",")).join("\n");
}

export function downloadCsvFile(filename: string, rows: CsvCell[][]) {
  const blob = new Blob([`\uFEFF${buildCsv(rows)}`], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
