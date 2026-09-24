"""Existing Windows process/GPU adapter; no process starts at import."""
import json
import os
import subprocess
import tempfile
import urllib.request
from backend.core.config import PROJECT
PS = ['powershell.exe', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File']
FLAGS = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0

def gpu():
    raw = subprocess.check_output(
        ['nvidia-smi', '--query-gpu=name,memory.used,memory.free,memory.total',
         '--format=csv,noheader,nounits', '-i', '0'],
        text=True, timeout=8, creationflags=FLAGS).strip()
    parts = [s.strip() for s in raw.split(',')]
    return dict(name=parts[0], used_mib=int(parts[1]), free_mib=int(parts[2]), total_mib=int(parts[3]))

def ps(script, *arguments):
    # A long-lived llama-server child can inherit a stdout pipe. File-backed
    # redirection lets subprocess.run finish when PowerShell itself exits.
    with tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as stdout, tempfile.TemporaryFile(mode='w+t', encoding='utf-8') as stderr:
        run = subprocess.run(PS + [str(PROJECT / 'scripts' / script)] + list(arguments), stdout=stdout,
                             stderr=stderr, timeout=270, creationflags=FLAGS)
        stdout.seek(0)
        stderr.seek(0)
        out, err = stdout.read(), stderr.read()
    if run.returncode:
        raise RuntimeError((err or out).strip()[-1200:])
    return out.strip()

def owned_status():
    return json.loads(ps('status_bonsai2.ps1'))

def metrics():
    try:
        with urllib.request.urlopen('http://127.0.0.1:8080/metrics', timeout=2) as response:
            lines = response.read().decode().splitlines()
        wanted = ('llamacpp:prompt_tokens_total', 'llamacpp:tokens_predicted_total',
                  'llamacpp:requests_processing', 'llamacpp:requests_deferred')
        found = {}
        for line in lines:
            pair = line.split(' ')
            if len(pair) == 2 and pair[0] in wanted:
                found[pair[0].split(':')[1]] = float(pair[1])
        return found
    except (OSError, ValueError):
        return {}
