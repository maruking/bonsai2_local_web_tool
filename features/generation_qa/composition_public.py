"""Read-only CPU detector/metric contract; never creates or updates a QA run."""
import tempfile
from pathlib import Path
from backend.services import uploads
from .metrics import measure

def measure_image(service,raw,policy):
    metrics=measure(raw,policy,512)
    # Existing Haar worker consumes an EXIF-oriented preview; coordinates stay normalized.
    with tempfile.TemporaryDirectory(prefix='maru-crop-face-') as directory:
        path=Path(directory)/'preview.png';path.write_bytes(uploads.preview(raw,policy,1024))
        try:metrics.update(service.backends.faces(path))
        except (ValueError,RuntimeError,OSError) as exc:metrics.update(face_detection='ERROR',face_error=str(exc)[:500])
    return metrics

def snapshot(service,ident):return service.repository.get(ident)
