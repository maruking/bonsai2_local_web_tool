"""Local-only benchmark, Python standard library, no generated code execution."""
import argparse
import csv
import ctypes
from ctypes import wintypes
import datetime as dt
import json
from pathlib import Path
import statistics
import subprocess
import threading
import time
import urllib.request

PROJECT = Path(__file__).resolve().parents[1]
BASE = 'http://127.0.0.1:8080'
FLAGS = subprocess.CREATE_NO_WINDOW


def post(path, body):
    req = urllib.request.Request(BASE + path, json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                 {'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=600) as response:
        return json.load(response)


class MemoryStatus(ctypes.Structure):
    _fields_ = [('length', wintypes.DWORD), ('load', wintypes.DWORD)] + [
        (s, ctypes.c_ulonglong) for s in ('total_phys', 'avail_phys', 'total_page', 'avail_page', 'total_virtual', 'avail_virtual', 'avail_extended')]


class ProcessMemory(ctypes.Structure):
    _fields_ = [('cb', wintypes.DWORD), ('faults', wintypes.DWORD)] + [
        (s, ctypes.c_size_t) for s in ('peak_ws', 'ws', 'peak_paged', 'paged', 'peak_nonpaged', 'nonpaged', 'pagefile', 'peak_pagefile', 'private')]


def memory(pid):
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [wintypes.HANDLE, ctypes.POINTER(ProcessMemory), wintypes.DWORD]
    status = MemoryStatus(length=ctypes.sizeof(MemoryStatus))
    kernel.GlobalMemoryStatusEx(ctypes.byref(status))
    handle = kernel.OpenProcess(0x410, False, pid)
    result = {'system_ram_used_mib': (status.total_phys - status.avail_phys) / 2**20}
    if handle:
        pm = ProcessMemory(cb=ctypes.sizeof(ProcessMemory))
        if psapi.GetProcessMemoryInfo(handle, ctypes.byref(pm), pm.cb):
            result.update(server_working_set_mib=pm.ws / 2**20, server_private_mib=pm.private / 2**20)
        kernel.CloseHandle(handle)
    return result


def sample(pid):
    raw = subprocess.check_output(['nvidia-smi', '--query-gpu=memory.used,utilization.gpu',
                                   '--format=csv,noheader,nounits', '-i', '0'], creationflags=FLAGS, text=True)
    vram, util = [float(x.strip()) for x in raw.strip().split(',')]
    return dict(time=time.time(), gpu_total_used_mib=vram, gpu_util_percent=util, **memory(pid))


class Monitor:
    def __init__(self, pid):
        self.pid = pid
        self.samples = []
        self.errors = []
        self.stop = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True)

    def run(self):
        while not self.stop.is_set():
            try:
                self.samples.append(sample(self.pid))
            except Exception as ex:
                self.errors.append(str(ex))
            self.stop.wait(0.25)

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self, *args):
        self.stop.set()
        self.thread.join()


def chat(name, messages, pid, **extra):
    body = dict(model='bonsai2-27b', messages=messages, max_tokens=384, temperature=0.7,
                top_p=0.8, top_k=20, min_p=0, presence_penalty=1.5, seed=42,
                stream=True, stream_options={'include_usage': True}, cache_prompt=False,
                chat_template_kwargs={'enable_thinking': False})
    body.update(extra)
    row = {'name': name, 'request': body, 'idle': sample(pid)}
    text, reasoning, tool_calls = '', '', {}
    usage, timings, finish, ttft, first_content = {}, {}, None, None, None
    events = []
    start = time.perf_counter()
    with Monitor(pid) as monitor:
        req = urllib.request.Request(BASE + '/v1/chat/completions', json.dumps(body, ensure_ascii=False).encode('utf-8'),
                                     {'Content-Type': 'application/json'})
        with urllib.request.urlopen(req, timeout=600) as response:
            for line in response:
                if not line.startswith(b'data: '):
                    continue
                if line.strip() == b'data: [DONE]':
                    break
                event = json.loads(line[6:])
                events.append(event)
                usage = event.get('usage') or usage
                timings = event.get('timings') or timings
                for choice in event.get('choices', []):
                    delta = choice.get('delta', {})
                    meaningful = delta.get('content') or delta.get('reasoning_content') or delta.get('tool_calls')
                    if meaningful and ttft is None:
                        ttft = time.perf_counter() - start
                    if delta.get('content') and first_content is None:
                        first_content = time.perf_counter() - start
                    text += delta.get('content') or ''
                    reasoning += delta.get('reasoning_content') or ''
                    for call in delta.get('tool_calls', []):
                        tc = tool_calls.setdefault(call['index'], {'id': '', 'type': 'function', 'function': {'name': '', 'arguments': ''}})
                        if call.get('id'):
                            tc['id'] = call['id']
                        for key in ('name', 'arguments'):
                            tc['function'][key] += call.get('function', {}).get(key) or ''
                    finish = choice.get('finish_reason') or finish
        latency = time.perf_counter() - start
    generated = usage.get('completion_tokens')
    row.update(output=text, reasoning=reasoning, tool_calls=list(tool_calls.values()), finish_reason=finish,
               usage=usage, timings=timings, ttft_seconds=ttft, first_content_seconds=first_content,
               total_latency_seconds=latency,
               decode_tokens_per_second=timings.get('predicted_per_second'),
               end_to_end_tokens_per_second=generated / latency if generated else None,
               samples=monitor.samples, monitor_errors=monitor.errors, events=events)
    for key in ('gpu_total_used_mib', 'server_working_set_mib', 'server_private_mib', 'system_ram_used_mib'):
        values = [s[key] for s in monitor.samples if key in s]
        row['peak_' + key] = max(values) if values else None
    print(f'{name}: {latency:.2f}s TTFT={ttft} tokens={generated} finish={finish}', flush=True)
    return row


def schema(tower=False):
    props = {'dialogue': {'type': 'string'}, 'emotion': {'type': 'string'},
             'confidence': {'type': 'number', 'minimum': 0, 'maximum': 1}}
    if tower:
        props['emotion']['enum'] = ['neutral', 'joy', 'rage', 'annoyed']
        props['truth_intent'] = {'type': 'string', 'enum': ['truth', 'lie', 'uncertainty']}
    return {'type': 'object', 'properties': props, 'required': list(props), 'additionalProperties': False}


def validate_json(row, expected):
    try:
        value = json.loads(row['output'])
        assert isinstance(value, dict) and set(value) == set(expected['required'])
        for key, spec in expected['properties'].items():
            v = value[key]
            assert isinstance(v, str) if spec['type'] == 'string' else type(v) in (int, float)
            if 'enum' in spec:
                assert v in spec['enum']
            if spec['type'] == 'number':
                assert 0 <= v <= 1
        row['schema_pass'] = True
    except (ValueError, AssertionError, TypeError):
        row['schema_pass'] = False
    return row


def long_prompt(target):
    # Unique numbered distractors; use runtime tokenizer to measure actual input length.
    lines = [f'Record {i:05d}: routine inspection complete; no special authorization.\n' for i in range(max(100, target // 10))]
    needle = 'SECRET RECORD: tower service key is AZURE-7319; maintenance floor is 37.\n'
    prefix = 'Read the records. At the end answer the two exact facts.\n'
    suffix = '\nWhat are the tower service key and maintenance floor? Answer only the key and floor.'
    def assemble():
        middle = len(lines) // 2
        return prefix + ''.join(lines[:middle]) + needle + ''.join(lines[middle:]) + suffix
    prompt = assemble()
    count = len(post('/tokenize', {'content': prompt})['tokens'])
    lines = lines[:max(1, int(len(lines) * target / count))]
    prompt = assemble()
    return prompt, len(post('/tokenize', {'content': prompt})['tokens'])


def save(report, path):
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    fields = ['name', 'prompt_tokens', 'generated_tokens', 'ttft_seconds', 'total_latency_seconds',
              'decode_tokens_per_second', 'end_to_end_tokens_per_second', 'peak_gpu_total_used_mib',
              'peak_server_working_set_mib', 'peak_server_private_mib', 'peak_system_ram_used_mib',
              'finish_reason', 'schema_pass', 'retrieval_pass']
    with path.with_suffix('.csv').open('w', encoding='utf-8-sig', newline='') as f:
        writer = csv.DictWriter(f, fields, extrasaction='ignore')
        writer.writeheader()
        for row in report['tests']:
            writer.writerow(dict(row, prompt_tokens=row.get('usage', {}).get('prompt_tokens'),
                                 generated_tokens=row.get('usage', {}).get('completion_tokens')))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--mode', choices=['quality', 'context', 'smoke'], default='quality')
    parser.add_argument('--target-tokens', type=int, default=5000)
    parser.add_argument('--repeats', type=int, default=10)
    opts = parser.parse_args()
    state = json.loads((PROJECT / 'results/server-state.json').read_text(encoding='utf-8-sig'))
    pid = state['pid']
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    path = PROJECT / 'results' / f'{stamp}-{opts.mode}-ctx{state["context"]}.json'
    report = {'date': dt.datetime.now(dt.timezone.utc).isoformat(), 'startup': state,
              'measurement': 'GPU total board memory includes desktop/other apps. Sample interval >=250ms; RAM is server working set/private plus system used. TTFT first nonempty SSE content/reasoning/tool delta. Decode TPS is server timings; cache_prompt=false. Non-thinking mode.',
              'tests': []}
    def run(name, prompt, system='You are a helpful assistant.', **kwargs):
        messages = [{'role': 'system', 'content': system}, {'role': 'user', 'content': prompt}]
        row = chat(name, messages, pid, **kwargs)
        report['tests'].append(row)
        save(report, path)
        return row
    try:
        if opts.mode in ('quality', 'smoke'):
            run('warmup', '日本語で短く挨拶してください。', max_tokens=128)
            for i in range(3):
                run(f'japanese_{i}', '仕事で疲れて帰ってきました。明日も頑張れるよう、押しつけがましくない自然な日本語で3文だけ声をかけてください。', max_tokens=256, seed=100+i)
        if opts.mode == 'quality':
            run('python_bugfix', '次のPython関数を修正。空リストは0、それ以外は算術平均を返すこと。コードだけ出力。\ndef average(values):\n    return sum(values) / (len(values) - 1)', max_tokens=256)
            run('gdscript', 'Godot 4 GDScriptでNodeを継承するTowerManagerを書いて。signal dialogue_ready(dialogue: String, emotion: String)を持ち、receive_reply(json_text: String)でJSONを検証しdialogueとemotionが文字列ならemitする。不正JSONや不正型は無視。コードだけ。', max_tokens=768)
            for i in range(opts.repeats):
                row = run(f'json_{i}', '短い日本語の挨拶をJSONのみで。schema: ' + json.dumps(schema(), ensure_ascii=False),
                          response_format={'type': 'json_schema', 'json_schema': {'name': 'dialogue', 'strict': True, 'schema': schema()}}, seed=200+i)
                validate_json(row, schema())
            tower_sys = 'Managerは塔の管理人。自信過剰で皮肉屋。Playerへ直接攻略情報を与えすぎない。日本語で応答。JSON以外を出力しない。schema: ' + json.dumps(schema(True), ensure_ascii=False)
            for constrained in (False, True):
                for i in range(opts.repeats):
                    extra = {'response_format': {'type': 'json_schema', 'json_schema': {'name': 'tower_manager', 'strict': True, 'schema': schema(True)}}} if constrained else {}
                    row = run(f'tower_{"schema" if constrained else "prompt"}_{i}', 'さっき右に行けって言っただろ！', tower_sys, seed=300+i, **extra)
                    validate_json(row, schema(True))
            tool = {'type': 'function', 'function': {'name': 'get_tower_status', 'description': 'Read the current tower floor status.',
                    'parameters': {'type': 'object', 'properties': {'floor': {'type': 'integer'}}, 'required': ['floor'], 'additionalProperties': False}}}
            prompt = 'Use get_tower_status to check floor 37. Do not guess the status.'
            row = run('tool_call', prompt, tools=[tool], tool_choice='auto')
            calls = row['tool_calls']
            valid = len(calls) == 1 and calls[0]['function']['name'] == 'get_tower_status' and json.loads(calls[0]['function']['arguments']) == {'floor': 37}
            row['tool_call_pass'] = valid
            if valid:
                messages = row['request']['messages'] + [{'role': 'assistant', 'content': row['output'] or None, 'tool_calls': calls},
                            {'role': 'tool', 'tool_call_id': calls[0]['id'], 'content': '{"floor":37,"status":"maintenance","access":"closed"}'}]
                follow = chat('tool_roundtrip', messages, pid, tools=[tool], tool_choice='none')
                follow['tool_roundtrip_pass'] = 'maintenance' in follow['output'].lower() and 'closed' in follow['output'].lower()
                report['tests'].append(follow)
        if opts.mode in ('quality', 'context'):
            prompt, token_count = long_prompt(opts.target_tokens)
            row = run('long_context_retrieval', prompt, max_tokens=128)
            row['raw_prompt_tokens'] = token_count
            row['retrieval_pass'] = 'AZURE-7319' in row['output'] and '37' in row['output']
        save(report, path)
    except Exception as ex:
        report['error'] = repr(ex)
        save(report, path)
        raise
    print(path, flush=True)


if __name__ == '__main__':
    main()
