"""YOLOv8 object detection with ONNX Runtime (no PyTorch needed at run time).

The model file is YOLOv8n exported to ONNX. Running it with ONNX Runtime keeps
the backend small enough for a 512 MB cloud instance.
"""

import ast
from typing import NamedTuple

import cv2
import numpy as np
import onnxruntime as ort


class Detection(NamedTuple):
    class_id: int
    class_name: str
    confidence: float
    box: tuple[float, float, float, float]  # x1, y1, x2, y2 in image pixels


class Detector:
    def __init__(self, model_path: str, iou: float = 0.45):
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        self.session = ort.InferenceSession(
            model_path, options, providers=["CPUExecutionProvider"]
        )
        self.input_name = self.session.get_inputs()[0].name
        self.size = int(self.session.get_inputs()[0].shape[2])
        meta = self.session.get_modelmeta().custom_metadata_map
        self.names: dict[int, str] = ast.literal_eval(meta["names"])
        self.iou = iou

    def _letterbox(self, img: np.ndarray):
        """Resize keeping aspect ratio and pad to a square, like YOLO training."""
        h, w = img.shape[:2]
        ratio = min(self.size / h, self.size / w)
        new_w, new_h = round(w * ratio), round(h * ratio)
        pad_x, pad_y = (self.size - new_w) / 2, (self.size - new_h) / 2
        resized = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_LINEAR)
        top, left = round(pad_y - 0.1), round(pad_x - 0.1)
        canvas = np.full((self.size, self.size, 3), 114, dtype=np.uint8)
        canvas[top:top + new_h, left:left + new_w] = resized
        return canvas, ratio, left, top

    def detect(self, img: np.ndarray, conf: float) -> list[Detection]:
        canvas, ratio, left, top = self._letterbox(img)
        blob = cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB).transpose(2, 0, 1)
        blob = np.ascontiguousarray(blob[None], dtype=np.float32) / 255.0

        # Output shape (1, 4 + classes, anchors): cx, cy, w, h, then class scores.
        preds = self.session.run(None, {self.input_name: blob})[0][0].T
        scores = preds[:, 4:]
        class_ids = scores.argmax(axis=1)
        confidences = scores[np.arange(len(scores)), class_ids]
        keep = confidences >= conf
        if not keep.any():
            return []

        boxes, class_ids, confidences = preds[keep, :4], class_ids[keep], confidences[keep]
        xywh = np.empty_like(boxes)
        xywh[:, 0] = boxes[:, 0] - boxes[:, 2] / 2
        xywh[:, 1] = boxes[:, 1] - boxes[:, 3] / 2
        xywh[:, 2:] = boxes[:, 2:]

        # Shift boxes by class so NMS never merges boxes of different classes.
        offset = class_ids[:, None].astype(np.float32) * (self.size * 2)
        shifted = xywh.copy()
        shifted[:, :2] += offset
        kept = cv2.dnn.NMSBoxes(shifted.tolist(), confidences.tolist(), conf, self.iou)

        h, w = img.shape[:2]
        detections = []
        for i in np.array(kept).flatten():
            x, y, bw, bh = xywh[i]
            x1 = float(np.clip((x - left) / ratio, 0, w))
            y1 = float(np.clip((y - top) / ratio, 0, h))
            x2 = float(np.clip((x + bw - left) / ratio, 0, w))
            y2 = float(np.clip((y + bh - top) / ratio, 0, h))
            cid = int(class_ids[i])
            detections.append(
                Detection(cid, self.names[cid], float(confidences[i]), (x1, y1, x2, y2))
            )
        detections.sort(key=lambda d: d.confidence, reverse=True)
        return detections

    @staticmethod
    def _color(class_id: int) -> tuple[int, int, int]:
        rng = np.random.default_rng(class_id)
        return tuple(int(c) for c in rng.integers(0, 200, size=3))

    def annotate(self, img: np.ndarray, detections: list[Detection]) -> np.ndarray:
        out = img.copy()
        thickness = max(1, round(sum(img.shape[:2]) / 600))
        for d in detections:
            x1, y1, x2, y2 = (int(v) for v in d.box)
            color = self._color(d.class_id)
            cv2.rectangle(out, (x1, y1), (x2, y2), color, thickness)
            label = f"{d.class_name} {d.confidence:.2f}"
            scale = thickness / 3
            (tw, th), _ = cv2.getTextSize(label, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
            ty = max(y1, th + 4)
            tx = max(0, min(x1, out.shape[1] - tw - 2))
            cv2.rectangle(out, (tx, ty - th - 4), (tx + tw + 2, ty), color, -1)
            cv2.putText(out, label, (tx + 1, ty - 3), cv2.FONT_HERSHEY_SIMPLEX,
                        scale, (255, 255, 255), 1, cv2.LINE_AA)
        return out
