"""Feature extraction shared by the offline trainer and camera."""
import cv2
import numpy as np

def features(image):
    gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    gray = cv2.resize(gray,(64,64),interpolation=cv2.INTER_LINEAR)
    dy,dx = np.gradient(gray.astype(np.float32))
    bins = ((np.arctan2(dy,dx) % np.pi)*9/np.pi).astype(int) % 9
    y,x = np.indices(gray.shape)
    index = ((y//8)*8 + x//8)*9 + bins
    hist = np.bincount(index.ravel(),np.hypot(dx,dy).ravel(),minlength=576).reshape(-1,9)
    hist /= np.sqrt((hist**2).sum(axis=1,keepdims=True)+100)
    return hist.ravel().astype(np.float32)
