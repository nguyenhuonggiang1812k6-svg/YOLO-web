// Bài toán tuần 7: đếm người và phương tiện. Cùng thứ tự với TARGET_CLASSES ở backend.
export const TARGET_CLASSES = [
  { id: "person", label: "Người" },
  { id: "bicycle", label: "Xe đạp" },
  { id: "car", label: "Ô tô" },
  { id: "motorcycle", label: "Xe máy" },
  { id: "bus", label: "Xe buýt" },
  { id: "truck", label: "Xe tải" },
];

export const ALL_CLASS_IDS = TARGET_CLASSES.map((c) => c.id);

export function classLabel(id) {
  return TARGET_CLASSES.find((c) => c.id === id)?.label ?? id;
}

// Bật/tắt một loại. Luôn giữ ít nhất 1 loại và đúng thứ tự cố định.
export function toggleClass(selected, id) {
  const next = selected.includes(id)
    ? selected.filter((c) => c !== id)
    : [...selected, id];
  if (next.length === 0) return selected;
  return ALL_CLASS_IDS.filter((c) => next.includes(c));
}

// Header X-Detection-Summary của video. Thiếu hoặc hỏng thì trả null.
export function parseSummaryHeader(value) {
  if (!value) return null;
  try {
    const data = JSON.parse(value);
    if (!Array.isArray(data?.classes) || !data.max_per_frame || !data.avg_per_frame) {
      return null;
    }
    return data;
  } catch {
    return null;
  }
}

function pad(n) {
  return String(n).padStart(2, "0");
}

function formatTime(d) {
  return (
    `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ` +
    `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`
  );
}

function cell(value) {
  let text = String(value);
  // Chặn Excel coi tên file là công thức (=, +, -, @).
  if (/^[=+\-@]/.test(text)) text = `'${text}`;
  if (/[",\r\n]/.test(text)) text = `"${text.replace(/"/g, '""')}"`;
  return text;
}

// File CSV tóm tắt kết quả. Có BOM để Excel hiện đúng tiếng Việt.
export function buildSummaryCsv({ mode, fileName, confidence, createdAt, counts, summary }) {
  const rows = [
    ["Tệp", fileName],
    ["Chế độ", mode === "video" ? "Video" : "Ảnh"],
    ["Thời điểm", formatTime(createdAt)],
    ["Độ tin cậy", confidence],
  ];

  if (mode === "video") {
    rows.push(["Số khung đã xử lý", summary.frames]);
    rows.push([]);
    rows.push(["Loại", "Nhiều nhất cùng lúc", "Trung bình mỗi khung"]);
    for (const id of summary.classes) {
      rows.push([classLabel(id), summary.max_per_frame[id] ?? 0, summary.avg_per_frame[id] ?? 0]);
    }
  } else {
    rows.push([]);
    rows.push(["Loại", "Số lượng"]);
    for (const id of ALL_CLASS_IDS) {
      if (id in counts) rows.push([classLabel(id), counts[id]]);
    }
  }

  return "\uFEFF" + rows.map((row) => row.map(cell).join(",")).join("\r\n");
}

// Tải chuỗi CSV về máy người dùng.
export function downloadCsv(text, fileName) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = fileName;
  link.click();
  URL.revokeObjectURL(url);
}
