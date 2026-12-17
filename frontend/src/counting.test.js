import { describe, expect, it } from "vitest";
import { TARGET_CLASSES, buildSummaryCsv, parseSummaryHeader, toggleClass } from "./counting";

const AT = new Date(2026, 11, 17, 19, 45, 5);
const BOM = "\uFEFF";

describe("TARGET_CLASSES", () => {
  it("lists the 6 people and vehicle classes in the backend's order", () => {
    expect(TARGET_CLASSES.map((c) => c.id)).toEqual([
      "person", "bicycle", "car", "motorcycle", "bus", "truck",
    ]);
  });
});

describe("toggleClass", () => {
  it("adds and removes a class, keeping the fixed order", () => {
    expect(toggleClass(["bus"], "person")).toEqual(["person", "bus"]);
    expect(toggleClass(["person", "bus"], "person")).toEqual(["bus"]);
  });

  it("never leaves the selection empty", () => {
    expect(toggleClass(["bus"], "bus")).toEqual(["bus"]);
  });
});

describe("buildSummaryCsv", () => {
  it("writes an image summary Excel can open, in Vietnamese", () => {
    const csv = buildSummaryCsv({
      mode: "image",
      fileName: "duong-pho.jpg",
      confidence: 0.25,
      createdAt: AT,
      counts: { person: 4, bus: 1 },
    });
    expect(csv.startsWith(BOM)).toBe(true);
    expect(csv.slice(1).split("\r\n")).toEqual([
      "Tệp,duong-pho.jpg",
      "Chế độ,Ảnh",
      "Thời điểm,2026-12-17 19:45:05",
      "Độ tin cậy,0.25",
      "",
      "Loại,Số lượng",
      "Người,4",
      "Xe buýt,1",
    ]);
  });

  it("writes the peak and average per frame for a video", () => {
    const csv = buildSummaryCsv({
      mode: "video",
      fileName: "clip.mp4",
      confidence: 0.4,
      createdAt: AT,
      summary: {
        classes: ["person", "car"],
        frames: 50,
        max_per_frame: { person: 3, car: 2 },
        avg_per_frame: { person: 1.5, car: 0.25 },
      },
    });
    expect(csv.slice(1).split("\r\n")).toEqual([
      "Tệp,clip.mp4",
      "Chế độ,Video",
      "Thời điểm,2026-12-17 19:45:05",
      "Độ tin cậy,0.4",
      "Số khung đã xử lý,50",
      "",
      "Loại,Nhiều nhất cùng lúc,Trung bình mỗi khung",
      "Người,3,1.5",
      "Ô tô,2,0.25",
    ]);
  });

  it("quotes file names with commas or quotes and defuses spreadsheet formulas", () => {
    const quoted = buildSummaryCsv({
      mode: "image", fileName: 'a,"b".jpg', confidence: 0.25, createdAt: AT, counts: {},
    });
    expect(quoted).toContain('Tệp,"a,""b"".jpg"');

    const formula = buildSummaryCsv({
      mode: "image", fileName: "=HYPERLINK(1).jpg", confidence: 0.25, createdAt: AT, counts: {},
    });
    expect(formula).toContain("Tệp,'=HYPERLINK(1).jpg");
  });
});

describe("parseSummaryHeader", () => {
  it("reads the backend's JSON summary", () => {
    const value = '{"classes":["bus"],"frames":3,"max_per_frame":{"bus":1},"avg_per_frame":{"bus":1.0}}';
    expect(parseSummaryHeader(value)).toEqual({
      classes: ["bus"], frames: 3, max_per_frame: { bus: 1 }, avg_per_frame: { bus: 1 },
    });
  });

  it("returns null when the header is missing or broken", () => {
    expect(parseSummaryHeader(undefined)).toBeNull();
    expect(parseSummaryHeader("not json")).toBeNull();
    expect(parseSummaryHeader('{"frames":3}')).toBeNull();
  });
});
