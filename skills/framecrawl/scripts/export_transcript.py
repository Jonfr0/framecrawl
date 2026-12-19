"""Save a Framecrawl REST response to a new text file without echoing its contents."""
import json
import math
import os
from pathlib import Path
import sys


def export(response, destination):
    if destination.suffix != ".txt" or not isinstance(response, dict):
        raise ValueError
    segments = response.get("segments")
    if not isinstance(segments, list):
        raise ValueError

    lines = []
    for segment in segments:
        if not isinstance(segment, dict):
            raise ValueError
        start, text = segment.get("start"), segment.get("text")
        if type(start) not in (int, float) or not math.isfinite(start) or start < 0:
            raise ValueError
        if not isinstance(text, str):
            raise ValueError
        if text.strip():
            lines.append(f"[{start:.3f}s] {text}\n")
    if not lines:
        raise ValueError

    payload = "".join(lines).encode("utf-8")
    with open(destination, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
        f.write(payload)
    summary = {"segment_count": len(lines)}
    if type(response.get("cached")) is bool:
        summary["cached"] = response["cached"]
    cost = response.get("cost_cents")
    if type(cost) is int and cost >= 0:
        summary["cost_cents"] = cost
    return summary


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Supply one new .txt output path.")
    try:
        print(json.dumps(export(json.load(sys.stdin.buffer), Path(sys.argv[1]))))
    except FileExistsError:
        sys.exit("Output already exists. Choose a new .txt path.")
    except (ValueError, OSError, OverflowError, RecursionError):
        sys.exit("Could not export. Check the response, timed segments and .txt destination.")
