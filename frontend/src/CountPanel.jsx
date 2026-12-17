import React from "react";
import { TARGET_CLASSES, buildSummaryCsv, classLabel, downloadCsv, toggleClass } from "./counting";

const box = { display: "flex", flexWrap: "wrap", gap: "6px 14px" };
const label = { display: "flex", alignItems: "center", gap: 6, fontSize: 14, cursor: "pointer" };
const table = { width: "100%", borderCollapse: "collapse", fontSize: 14, marginTop: 8 };
const th = { textAlign: "left", padding: "6px 8px", borderBottom: "1px solid #d7ded9", fontWeight: 600 };
const td = { textAlign: "left", padding: "6px 8px", borderBottom: "1px solid #eef1ee", fontVariantNumeric: "tabular-nums" };
const button = {
  marginTop: 12, padding: "8px 14px", fontSize: 13, fontWeight: 600, borderRadius: 8,
  border: "1px solid #0f766e", background: "transparent", color: "#0f766e", cursor: "pointer",
};

// Ô tick chọn loại cần đếm. Luôn còn ít nhất 1 loại.
export function ClassPicker({ selected, onChange, disabled }) {
  return (
    <fieldset style={{ border: 0, padding: 0, margin: 0, textAlign: "left" }} disabled={disabled}>
      <legend style={{ fontSize: 14, fontWeight: 600, marginBottom: 8, padding: 0 }}>
        Loại cần đếm
      </legend>
      <div style={box}>
        {TARGET_CLASSES.map((c) => (
          <label key={c.id} style={label}>
            <input
              type="checkbox"
              checked={selected.includes(c.id)}
              onChange={() => onChange(toggleClass(selected, c.id))}
            />
            {c.label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

// Bảng đếm + nút tải CSV. Ảnh: truyền counts. Video: truyền summary.
export function CountTable({ mode, counts, summary, fileName, confidence }) {
  const isVideo = mode === "video";
  const ids = isVideo ? summary.classes : TARGET_CLASSES.map((c) => c.id).filter((id) => id in counts);
  const total = isVideo ? null : ids.reduce((sum, id) => sum + counts[id], 0);

  const handleDownload = () => {
    const csv = buildSummaryCsv({ mode, fileName, confidence, createdAt: new Date(), counts, summary });
    const base = (fileName || "ket-qua").replace(/\.[^.]+$/, "");
    downloadCsv(csv, `tom-tat-${base}.csv`);
  };

  return (
    <div style={{ marginTop: 16, textAlign: "left" }}>
      <h3 style={{ margin: "0 0 4px", fontSize: 14, fontWeight: 600 }}>
        {isVideo ? `Số lượng (${summary.frames} khung đã xử lý)` : `Số lượng (tổng ${total})`}
      </h3>
      <table style={table}>
        <thead>
          <tr>
            <th style={th}>Loại</th>
            {isVideo ? (
              <>
                <th style={th}>Nhiều nhất cùng lúc</th>
                <th style={th}>Trung bình mỗi khung</th>
              </>
            ) : (
              <th style={th}>Số lượng</th>
            )}
          </tr>
        </thead>
        <tbody>
          {ids.map((id) => (
            <tr key={id}>
              <td style={td}>{classLabel(id)}</td>
              {isVideo ? (
                <>
                  <td style={td}>{summary.max_per_frame[id] ?? 0}</td>
                  <td style={td}>{summary.avg_per_frame[id] ?? 0}</td>
                </>
              ) : (
                <td style={td}>{counts[id]}</td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
      {isVideo && (
        <p style={{ fontSize: 12, color: "#5d6b64", margin: "8px 0 0" }}>
          Video được đếm theo số nhiều nhất xuất hiện cùng lúc trong một khung hình, không phải
          số người/xe khác nhau đi qua.
        </p>
      )}
      <button type="button" style={button} onClick={handleDownload}>
        Tải tóm tắt (CSV)
      </button>
    </div>
  );
}
