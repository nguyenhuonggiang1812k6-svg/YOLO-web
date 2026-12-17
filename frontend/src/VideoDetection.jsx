import React, { useState, useEffect } from "react";
import axios from "axios";
import { API_BASE, describeError } from "./api";
import { ClassPicker, CountTable } from "./CountPanel";
import { ALL_CLASS_IDS, parseSummaryHeader } from "./counting";

export default function VideoDetection() {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState(null);
  const [result, setResult] = useState(null);
  const [confidence, setConfidence] = useState(0.25);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [frames, setFrames] = useState(0);
  const [detections, setDetections] = useState(0);
  const [classes, setClasses] = useState(ALL_CLASS_IDS);
  const [summary, setSummary] = useState(null);
  // Giới hạn lấy từ backend (trên cloud nhỏ hơn ở máy); giá trị mặc định = chạy ở máy
  const [limits, setLimits] = useState({
    max_upload_mb: 20,
    max_video_seconds: 10,
    max_video_width: 1280,
    max_video_height: 720,
  });

  useEffect(() => {
    axios
      .get(`${API_BASE}/api/limits`)
      .then((res) => setLimits(res.data))
      .catch(() => {});
  }, []);

  useEffect(() => {
    return () => {
      if (preview) URL.revokeObjectURL(preview);
    };
  }, [preview]);

  useEffect(() => {
    return () => {
      if (result) URL.revokeObjectURL(result);
    };
  }, [result]);

  const handleFile = (e) => {
    const selected = e.target.files[0];

    setFile(null);
    setPreview(null);
    setResult(null);
    setError("");
    setFrames(0);
    setDetections(0);
    setSummary(null);

    if (!selected) return;

    if (selected.type !== "video/mp4") {
      setError("Chỉ hỗ trợ video MP4.");
      return;
    }

    if (selected.size > limits.max_upload_mb * 1024 * 1024) {
      setError(`Video không được vượt quá ${limits.max_upload_mb} MB.`);
      return;
    }

    setFile(selected);
    setPreview(URL.createObjectURL(selected));
  };

  const handleDetect = async () => {
    if (!file) {
      setError("Vui lòng chọn video.");
      return;
    }

    setLoading(true);
    setError("");
    setResult(null);
    setFrames(0);
    setDetections(0);
    setSummary(null);

    const formData = new FormData();
    formData.append("file", file);

    try {
      const response = await axios.post(
        `${API_BASE}/api/detect/video`,
        formData,
        {
          params: { confidence, classes: classes.join(",") },
          responseType: "blob"
        }
      );

      const videoBlob = new Blob(
        [response.data],
        { type: "video/mp4" }
      );

      setResult(URL.createObjectURL(videoBlob));

      setFrames(
        response.headers["x-processed-frames"] || 0
      );

      setDetections(
        response.headers["x-total-detections"] || 0
      );

      setSummary(parseSummaryHeader(response.headers["x-detection-summary"]));

    } catch (err) {
      console.error(err);
      setError(await describeError(err, "Không thể xử lý video."));

    } finally {
      setLoading(false);
    }
  };

  return (
    <div style={{
      maxWidth: 1100,
      margin: "30px auto",
      padding: 20,
      fontFamily: "Arial"
    }}>

      <h1>Đếm người và phương tiện trong video</h1>

      <p>
        MP4, tối đa {limits.max_video_seconds} giây, {limits.max_upload_mb} MB
        và {limits.max_video_width}×{limits.max_video_height}.
      </p>

      <input
        type="file"
        accept="video/mp4"
        onChange={handleFile}
        disabled={loading}
      />

      <div style={{ margin: "20px 0", maxWidth: 420 }}>
        <ClassPicker selected={classes} onChange={setClasses} disabled={loading} />
      </div>

      <div style={{ margin: "20px 0" }}>
        <p>Độ tin cậy: {confidence.toFixed(2)}</p>

        <input
          type="range"
          min="0.1"
          max="1"
          step="0.05"
          value={confidence}
          disabled={loading}
          onChange={(e) =>
            setConfidence(Number(e.target.value))
          }
        />
      </div>

      <button
        onClick={handleDetect}
        disabled={loading || !file}
        style={{
          background: "#0f766e",
          color: "white",
          padding: "12px 25px",
          border: 0,
          borderRadius: 8,
          cursor: "pointer"
        }}
      >
        {loading
          ? "Đang xử lý video..."
          : "Phát hiện vật thể"}
      </button>

      {error && (
        <p style={{ color: "red" }}>{error}</p>
      )}

      <div style={{
        display: "flex",
        gap: 20,
        flexWrap: "wrap",
        marginTop: 25
      }}>

        <div style={{ flex: "1 1 300px" }}>
          <h3>Video gốc</h3>

          {preview && (
            <video
              src={preview}
              controls
              width="100%"
            />
          )}
        </div>

        <div style={{ flex: "1 1 300px" }}>
          <h3>Kết quả YOLO</h3>

          {result && (
            <>
              <video
                src={result}
                controls
                width="100%"
              />

              <p>Số frame đã xử lý: {frames}</p>
              <p>Tổng lượt nhận diện: {detections}</p>

              <a
                href={result}
                download="detected_video.mp4"
              >
                Tải video kết quả
              </a>

              {summary && (
                <CountTable
                  mode="video"
                  summary={summary}
                  fileName={file?.name}
                  confidence={confidence}
                />
              )}
            </>
          )}
        </div>

      </div>
    </div>
  );
}
