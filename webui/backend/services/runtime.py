"""Existing Bonsai lifecycle; Stage 5 scheduling is intentionally deferred."""
import json
import threading
import time
from backend.core.config import RESULTS, VERSION
from backend.adapters.platform import gpu, ps, metrics, owned_status

class Manager:
    def __init__(self, settings, projector, watch=True):
        self.settings = settings
        self.projector = projector
        self.lock = threading.RLock()
        self.last_activity = time.monotonic()
        self.last_counters = None
        self.busy = 0
        self.last_start = None
        self.last_release = None
        self.last_error = None
        self.done = threading.Event()
        if watch:
            threading.Thread(target=self.watch_idle, daemon=True).start()

    def active(self):
        return owned_status()['bonsai_status'] == 'ACTIVE'

    def start(self, vision=False):
        with self.lock:
            projector = self.projector()
            if vision and not projector.is_file():
                raise ValueError('Vision projector is missing: ' + str(projector))
            if self.active() and vision:
                state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
                if not state.get('projector'):
                    current = metrics()
                    if not current or current.get('requests_processing', 0) or current.get('requests_deferred', 0):
                        raise ValueError('API is busy. Retry Vision after the current request completes.')
                    self.stop()
            if self.active():
                self.last_activity = time.monotonic()
                self.last_counters = metrics()
                return {'already_active': True, 'startup': None}
            before = gpu()
            started = time.perf_counter()
            ps('start_bonsai2.ps1', *(['-Projector', str(projector)] if vision else []))
            elapsed = time.perf_counter() - started
            if not self.active():
                raise RuntimeError('Startup returned but owned inference process is not active')
            state = json.loads((RESULTS / 'server-state.json').read_text(encoding='utf-8-sig'))
            after = gpu()
            self.last_activity = time.monotonic()
            self.last_counters = metrics()
            self.last_start = dict(before=before, after=after, launch_seconds=elapsed,
                                   health_seconds=state['launch_to_health_seconds'], pid=state['pid'],
                                   at=time.time())
            (RESULTS / 'last-webui-start.json').write_text(json.dumps(self.last_start, indent=2), encoding='utf-8')
            return {'already_active': False, 'startup': self.last_start}

    def stop(self):
        with self.lock:
            if not self.active():
                return {'already_off': True, 'release': None}
            result = json.loads(ps('release_vram.ps1'))
            if self.active():
                raise RuntimeError('Inference process still active after stop')
            self.last_release = result
            self.last_counters = None
            return {'already_off': False, 'release': result}

    def status(self):
        with self.lock:
            own = owned_status()
            remain = max(0, int(self.settings()['idle_timeout_minutes'] * 60 - (time.monotonic() - self.last_activity))) if own['bonsai_status'] == 'ACTIVE' else None
            return dict(version=VERSION, bonsai=own['bonsai_status'], gpu={'name': own['gpu_name'],
                        'used_mib': own['vram_used_mib'], 'free_mib': own['vram_free_mib'],
                        'total_mib': own['vram_total_mib']}, server_pid=own['server_pid'],
                        busy=self.busy > 0, idle_seconds_remaining=remain,
                        auto_unload=self.settings()['auto_unload'], idle_timeout_minutes=self.settings()['idle_timeout_minutes'],
                        last_start=self.last_start, last_release=self.last_release, last_error=self.last_error)

    def watch_idle(self):
        while not self.done.wait(self.settings()['status_poll_seconds']):
            try:
                with self.lock:
                    if not self.settings()['auto_unload'] or not self.active():
                        self.last_counters = None
                        continue
                    current = metrics()
                    if not current:
                        continue  # Metrics unavailable: do not stop an uncertain workload.
                    counters = (current.get('prompt_tokens_total', 0), current.get('tokens_predicted_total', 0))
                    if self.last_counters is None:
                        self.last_counters = current
                        self.last_activity = time.monotonic()
                        continue
                    previous = (self.last_counters.get('prompt_tokens_total', 0),
                                self.last_counters.get('tokens_predicted_total', 0))
                    if counters != previous:
                        self.last_activity = time.monotonic()
                    self.last_counters = current
                    if self.busy or current.get('requests_processing', 0) or current.get('requests_deferred', 0):
                        continue
                    if time.monotonic() - self.last_activity >= self.settings()['idle_timeout_minutes'] * 60:
                        self.stop()
            except Exception as exc:
                self.last_error = str(exc)
