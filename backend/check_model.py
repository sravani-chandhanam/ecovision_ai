from pathlib import Path
import sys

MODEL_PATH = Path(__file__).resolve().parent / "models" / "best.pt"

print("Model path:", MODEL_PATH)
print("Exists:", MODEL_PATH.exists())

if not MODEL_PATH.exists():
    sys.exit(2)

import traceback
try:
    from ultralytics import YOLO
    from ecovision_engine import CLASSES

    m = YOLO(str(MODEL_PATH))
    names = getattr(m, 'names', None)
    print('Loaded model object:', type(m))
    if names is None:
        print('Model has no names attribute')
    else:
        print('Class count:', len(names))
        if len(names) != len(CLASSES):
            print('Expected class count:', len(CLASSES))
            sys.exit(4)
        model_names = list(names.values()) if isinstance(names, dict) else list(names)
        print('Embedded model names:', model_names)
        print('Application class mapping:')
        for i, label in enumerate(CLASSES):
            print(i, label)
    sys.exit(0)
except Exception:
    print('Error loading model, full traceback:')
    traceback.print_exc()
    sys.exit(3)
