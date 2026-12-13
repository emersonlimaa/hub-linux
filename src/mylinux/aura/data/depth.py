import sys

import torch
from PIL import Image
from transformers import pipeline

MODEL = "depth-anything/Depth-Anything-V2-Small-hf"
DOWNLOAD_FLAG = "--download"

estimate = pipeline("depth-estimation", model=MODEL, device=0 if torch.cuda.is_available() else -1)
if sys.argv[1:] != [DOWNLOAD_FLAG]:
    source, target = sys.argv[1], sys.argv[2]
    estimate(Image.open(source).convert("RGB"))["depth"].save(target)
