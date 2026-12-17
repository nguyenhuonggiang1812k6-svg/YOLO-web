import { describe, expect, it } from "vitest";
import { describeError } from "./api";

const FALLBACK = "Không thể xử lý ảnh.";

describe("describeError", () => {
  it("shows the backend message with its request id", async () => {
    const err = {
      response: {
        status: 413,
        data: { detail: "File must be under 10 MB.", request_id: "abc123def456" },
        headers: {},
      },
    };
    expect(await describeError(err, FALLBACK)).toBe(
      "File must be under 10 MB. (mã: abc123def456)"
    );
  });

  it("reads the JSON error inside a Blob (video requests)", async () => {
    const body = { detail: "Maximum video duration is 5 seconds.", request_id: "vid000000001" };
    const err = {
      response: {
        status: 400,
        data: new Blob([JSON.stringify(body)], { type: "application/json" }),
        headers: {},
      },
    };
    expect(await describeError(err, FALLBACK)).toBe(
      "Maximum video duration is 5 seconds. (mã: vid000000001)"
    );
  });

  it("falls back to the X-Request-ID header and HTTP status", async () => {
    const err = {
      response: { status: 502, data: "<html>Bad gateway</html>", headers: { "x-request-id": "hdr000000001" } },
    };
    expect(await describeError(err, FALLBACK)).toBe(
      "Không thể xử lý ảnh. (lỗi HTTP 502) (mã: hdr000000001)"
    );
  });

  it("explains a network failure without a request id", async () => {
    const message = await describeError({ message: "Network Error" }, FALLBACK);
    expect(message).toContain("Không kết nối được backend");
    expect(message).not.toContain("mã:");
  });
});
