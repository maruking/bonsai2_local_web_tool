"""CPU-only existing OpenCV Haar detector. No model retrieval or GPU calls."""
import json,sys
from pathlib import Path
import cv2
import numpy as np
cv2.setNumThreads(1)
path=Path(cv2.data.haarcascades)/'haarcascade_frontalface_default.xml'
if not path.is_file():raise RuntimeError('Existing Haar cascade missing')
if sys.argv[1]=='--check':
 print(json.dumps(dict(available=True,backend='OpenCV Haar CPU',version=cv2.__version__)));sys.exit()
image=cv2.imread(sys.argv[1],cv2.IMREAD_UNCHANGED)
if image is None:raise ValueError('Preview unavailable')
if image.ndim==3 and image.shape[2]==4:
 alpha=image[:,:,3:4].astype(np.float32)/255;image=(image[:,:,:3]*alpha+255*(1-alpha)).astype(np.uint8)
if image.ndim==2:image=cv2.cvtColor(image,cv2.COLOR_GRAY2BGR)
h,w=image.shape[:2];gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
detector=cv2.CascadeClassifier(str(path));boxes,levels,weights=detector.detectMultiScale3(gray,scaleFactor=1.1,minNeighbors=5,minSize=(24,24),outputRejectLevels=True)
faces=[dict(bbox=[int(x),int(y),int(bw),int(bh)],normalized_bbox=[float(x/w),float(y/h),float(bw/w),float(bh/h)],confidence=None,raw_detector_weight=float(weight),source='OPENCV_HAAR',size_fraction=float(bw*bh/(w*h))) for (x,y,bw,bh),weight in zip(boxes,weights)]
print(json.dumps(dict(faces=faces,face_count=len(faces),detection_size=[w,h],face_detection='AVAILABLE',face_backend='OpenCV Haar CPU '+cv2.__version__,confidence_note='Haar weight is uncalibrated; confidence=null. Detection candidates, not ground truth. Anime/occluded faces may be missed.')))
