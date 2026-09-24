"""Start only the local Web UI at Windows sign-in, without opening a browser."""
from pathlib import Path
import socket
import subprocess
import sys
import time
import datetime

PROJECT = Path(__file__).resolve().parents[1]
DATA = PROJECT / 'data'

def log(message):
    with (DATA / 'startup.log').open('a', encoding='utf-8') as stream:
        stream.write(f'{datetime.datetime.now().isoformat()} {message}\n')

def main():
    DATA.mkdir(parents=True, exist_ok=True)
    # A live listener is never interrupted or replaced.
    with socket.socket() as sock:
        sock.settimeout(2)
        if sock.connect_ex(('127.0.0.1', 8765)) == 0:
            log('Port 8765 already listening; no additional process started.')
            return
    python = PROJECT / '.venv/Scripts/python.exe'
    with (DATA / 'webui.stdout.log').open('ab') as stdout, (DATA / 'webui.stderr.log').open('ab') as stderr:
        process = subprocess.Popen([str(python), str(PROJECT / 'webui/app.py')], cwd=PROJECT,
            stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr,
            creationflags=subprocess.CREATE_NO_WINDOW)
    for _ in range(80):
        if process.poll() is not None:
            raise RuntimeError(f'Web UI exited with code {process.returncode}; see webui.stderr.log')
        with socket.socket() as sock:
            sock.settimeout(1)
            if sock.connect_ex(('127.0.0.1', 8765)) == 0:
                log(f'Web UI ready on 127.0.0.1:8765; PID {process.pid}; browser not opened.')
                return
        time.sleep(.25)
    raise RuntimeError('Web UI did not start within 20 seconds')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        log(f'FAILED: {exc}')
        sys.exit(1)
