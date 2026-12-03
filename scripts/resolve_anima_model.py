"""Resolve only an explicitly approved launch profile for the normal launcher."""
import json
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'webui'))
from backend.services.anima_models import resolve

if __name__ == '__main__':
    row = resolve(sys.argv[1], verify=True)
    print(json.dumps({key: str(value) if isinstance(value, Path) else value
                      for key, value in row.items()}))
