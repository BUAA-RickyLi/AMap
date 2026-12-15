"""Offline 2D vector-map evaluation for MapTR and MapTracker exports."""
import argparse
import json
import pickle
from collections import defaultdict
from pathlib import Path

import numpy as np
from scipy.spatial.distance import cdist
from shapely import line_interpolate_point, get_coordinates
from shapely.geometry import LineString, MultiLineString, box
from shapely.ops import linemerge


def load_records(path, key):
    with path.open("rb") as stream:
        if path.suffix.lower() in (".pkl", ".pickle"):
            payload = pickle.load(stream)
        else:
            payload = json.load(stream)
    records = payload.get(key, payload) if isinstance(payload, dict) else payload
    if isinstance(records, dict):
        return records
    indexed = {}
    for record in records:
        token = record.get("sample_token", record.get("token"))
        if not token or token in indexed:
            raise ValueError(f"Missing or duplicate token in {path}: {token}")
        indexed[token] = record
    return indexed


def vectors(record, prediction, roi, normalized, classes, maptr):
    if "pts_3d" in record:
        if not prediction:
            raise ValueError("Expected ground truth in metres")
        rows = zip(record["labels_3d"], record["pts_3d"], record["scores_3d"], strict=True)
    elif "labels" in record:
        scores = record["scores"] if prediction else [None] * len(record["labels"])
        rows = zip(record["labels"], record["vectors"], scores, strict=True)
    elif "vectors" in record:
        rows = ((v["type"], v["pts"], v["confidence_level"] if prediction else None)
                for v in record["vectors"])
    elif not prediction:
        rows = ((int(label), points, None) for label, lines in record.items() for points in lines)
    else:
        raise ValueError("Unrecognized prediction record")
    result = defaultdict(list)
    for label, points, score in rows:
        if label not in range(len(classes)):
            if maptr:  # MapTR evaluates only class IDs listed in map_classes.
                continue
            raise ValueError(f"Unknown class ID {label}")
        points = np.asarray(points, dtype=float)
        if len(points) < 2:
            continue
        if points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all():
            raise ValueError("Expected finite (N, 2) coordinates")
        if prediction and not np.isfinite(score):
            raise ValueError("Expected a finite confidence score")
        if normalized and prediction:
            points = points * (roi + 1e-5) - roi / 2
        result[label].append((points, score))
    return result


def patches(roi, axis):
    lower, upper = -roi / 2, roi / 2
    front_min, rear_max = lower.copy(), upper.copy()
    front_min[axis] = rear_max[axis] = 0
    return {"full": None, "ahead": box(*front_min, *upper), "rear": box(*lower, *rear_max)}


def prepare(rows, patch, count, buffered):
    lines = []
    for points, score in rows:
        if patch is not None:
            clipped = LineString(points.astype(np.float32)).intersection(patch)
            if isinstance(clipped, MultiLineString):
                clipped = linemerge(clipped)
                if isinstance(clipped, MultiLineString):
                    clipped = max(clipped.geoms, key=lambda part: part.length)
            if clipped.is_empty or not isinstance(clipped, LineString):
                continue
            points = np.asarray(clipped.coords, dtype=np.float32)
        line = LineString(points)
        if count:
            points = get_coordinates(line_interpolate_point(line, np.linspace(0, line.length, count)))
        region = LineString(points).buffer(2, cap_style="flat", join_style="mitre") if buffered else None
        lines.append((points, points.min(axis=0), points.max(axis=0), region, score))
    return lines


def match(predictions, targets, thresholds):
    scores = np.array([line[-1] for line in predictions])
    hits = np.zeros((len(scores), len(thresholds)), dtype=bool)
    covered = np.zeros((len(targets), len(thresholds)), dtype=bool)
    for i in np.argsort(-scores):
        points, low, high, region, _ = predictions[i]
        best, index = np.inf, None
        for j, (gt, gt_low, gt_high, gt_region, _) in enumerate(targets):
            # Axis-aligned separation bounds every pairwise Euclidean distance.
            if np.any(low - gt_high > thresholds.max()) or np.any(gt_low - high > thresholds.max()):
                continue
            if region is not None and not region.intersects(gt_region):
                continue
            distances = cdist(points, gt)
            distance = (distances.min(0).mean() + distances.min(1).mean()) / 2
            if distance < best:
                best, index = distance, j
        if index is not None:
            hits[i] = (best <= thresholds) & ~covered[index]
            covered[index] |= hits[i]
    return scores, hits


def summarize(batches, num_gt, thresholds):
    scores = np.concatenate([s for s, _ in batches])
    hits = np.concatenate([h for _, h in batches])[np.argsort(-scores)]
    tp = hits.cumsum(axis=0)
    precision = tp / np.arange(1, len(tp) + 1)[:, None]
    envelope = np.maximum.accumulate(precision[::-1], axis=0)[::-1]
    ap = (hits * envelope).sum(axis=0) / max(1, num_gt)
    return {"predictions": len(scores), "ground_truth": num_gt,
            "AP_by_threshold": dict(zip(map(str, thresholds), ap)), "AP": float(ap.mean())}


def evaluate(pred, gt, profile, roi, axis, thresholds, classes, normalized=False, raw_pred=False):
    if not gt or pred.keys() - gt.keys():
        raise ValueError("Empty GT or prediction tokens absent from GT. Check the validation split.")
    regions = patches(roi, axis)
    batches, counts = defaultdict(list), defaultdict(int)
    maptr = profile == "maptr"
    count = 100 if maptr else 200
    for token, record in gt.items():
        try:
            pred_rows = vectors(pred.get(token, {"vectors": []}), True, roi, normalized, classes, maptr)
            gt_rows = vectors(record, False, roi, False, classes, maptr)
            for region, patch in regions.items():
                for label in range(len(classes)):
                    p = prepare(pred_rows[label], patch, 0 if raw_pred else count, maptr)
                    g = prepare(gt_rows[label], patch, count, maptr)
                    key = region, label
                    batches[key].append(match(p, g, thresholds))
                    counts[key] += len(g)
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Sample {token}: {error}") from error
    results = {}
    for region in regions:
        per_class = {name: summarize(batches[region, i], counts[region, i], thresholds)
                     for i, name in enumerate(classes)}
        results[region] = {"mAP": float(np.mean([c["AP"] for c in per_class.values()])),
                           "classes": per_class}
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pred", required=True, type=Path)
    parser.add_argument("--gt", required=True, type=Path)
    parser.add_argument("--profile", required=True, choices=["maptr", "maptracker"])
    parser.add_argument("--roi", nargs=2, type=float, metavar=("X_METRES", "Y_METRES"))
    parser.add_argument("--axis", choices=["x", "y"])
    parser.add_argument("--thresholds", nargs="+", type=float)
    parser.add_argument("--classes", nargs="+", help="Class names in numeric ID order")
    parser.add_argument("--normalized-pred", action="store_true", help="Decode [0,1] predictions")
    parser.add_argument("--raw-pred-points", action="store_true", help="MapTR: keep prediction vertices")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    maptr = args.profile == "maptr"
    roi = np.array(args.roi or ([30, 60] if maptr else [60, 30]), dtype=float)
    axis = args.axis or ("y" if maptr else "x")
    classes = args.classes or (["divider", "ped_crossing", "boundary"] if maptr else
                               ["ped_crossing", "divider", "boundary"])
    thresholds = np.array(args.thresholds or ([1, 1.5, 2] if not maptr and tuple(roi) == (100, 50)
                                               else [0.5, 1, 1.5]), dtype=float)
    if not all(np.isfinite(a).all() and (a > 0).all() for a in (roi, thresholds)):
        parser.error("ROI dimensions and thresholds must be positive and finite")
    if len(set(classes)) != len(classes) or len(set(thresholds)) != len(thresholds):
        parser.error("Duplicate classes or thresholds")
    if args.raw_pred_points and not maptr:
        parser.error("--raw-pred-points requires --profile maptr")
    pred, gt = load_records(args.pred, "results"), load_records(args.gt, "GTs")
    result = evaluate(pred, gt, args.profile, roi, "xy".index(axis), thresholds, classes,
                      args.normalized_pred, args.raw_pred_points)
    report = {"profile": args.profile, "axis": axis, "roi_xy_m": roi.tolist(),
              "thresholds_m": thresholds.tolist(), "normalized_pred": args.normalized_pred,
              "raw_pred_points": args.raw_pred_points, "samples": len(gt),
              "missing_predictions": len(gt.keys() - pred.keys()), "regions": result}
    if args.output:
        if args.output.resolve() in (args.pred.resolve(), args.gt.resolve()):
            parser.error("Output would overwrite an input file")
        args.output.write_text(json.dumps(report, indent=2) + "\n")
    for key, name in zip(result, ["mAP", "A-mAP", "R-mAP"]):
        print(f"{name:6s} {result[key]['mAP'] * 100:.2f}")


if __name__ == "__main__":
    main()
