"""One local ONNX inference per process; no model downloading, no GPU session."""
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time

import numpy as np
import onnxruntime as ort
from PIL import Image


def gpu():
    return float(subprocess.check_output(['nvidia-smi', '-i', '0', '--query-gpu=memory.used',
        '--format=csv,noheader,nounits'], creationflags=subprocess.CREATE_NO_WINDOW, text=True).strip())


def main():
    image_path, model_dir = map(Path, sys.argv[1:3])
    before = gpu()
    options = ort.SessionOptions()
    options.intra_op_num_threads = 8
    options.inter_op_num_threads = 1
    start = time.perf_counter()
    session = ort.InferenceSession(str(model_dir / 'model.onnx'), sess_options=options,
                                   providers=['CPUExecutionProvider'])
    load = time.perf_counter() - start
    active = gpu()
    inp = session.get_inputs()[0]
    size = int(inp.shape[1])
    with Image.open(image_path) as original:
        rgba = original.convert('RGBA')
        canvas = Image.new('RGBA', rgba.size, (255, 255, 255, 255))
        canvas.alpha_composite(rgba)
        rgb = canvas.convert('RGB')
    side = max(rgb.size)
    square = Image.new('RGB', (side, side), 'white')
    square.paste(rgb, ((side-rgb.width)//2, (side-rgb.height)//2))
    square = square.resize((size, size), Image.Resampling.BICUBIC)
    pixels = np.asarray(square, dtype=np.float32)[:, :, ::-1][None, ...]
    started = time.perf_counter()
    probabilities = session.run(None, {inp.name: pixels})[0][0]
    inference = time.perf_counter() - started
    with (model_dir / 'selected_tags.csv').open(encoding='utf-8') as stream:
        labels = list(csv.DictReader(stream))
    if len(labels) != len(probabilities):
        raise RuntimeError('ONNX output and selected_tags.csv do not match')
    rows = [dict(tag=row['name'], category=int(row['category']), confidence=float(p))
            for row, p in zip(labels, probabilities)]
    result = dict(scores=rows, provider=session.get_providers(), worker_pid=os.getpid(),
        load_seconds=load, inference_seconds=inference, gpu_before_mib=before,
        gpu_loaded_mib=active, gpu_inference_mib=gpu(), input_size=size)
    print(json.dumps(result))


if __name__ == '__main__':
    main()
