"""Tiny-file fault injection for the existing PowerShell hash checkpoint flow."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

PROJECT = Path(__file__).resolve().parents[1]


class HashRecoveryTests(unittest.TestCase):
    def test_read_failure_preserves_completed_hashes_and_previous_report(self):
        settings = json.loads((PROJECT / 'config/storage/model_registry.json').read_text(encoding='utf-8'))
        original = Path(settings['maintenance_root']) / 'scripts'
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scripts = root / 'scripts'
            scripts.mkdir()
            for name in ('scan_duplicates.ps1', '_common.ps1'):
                shutil.copy2(original / name, scripts / name)
            data = root / 'data'
            data.mkdir()
            cfg = root / 'config.json'
            cfg.write_text(json.dumps(dict(data_dir=str(data), logs_dir=str(root / 'logs'),
                                           reports_dir=str(root / 'reports'),
                                           hash_candidate_group_by_size=True,
                                           metadata_only_storage_codes=[])), encoding='utf-8')
            payload = b'tiny recovery fixture'
            files = [root / 'first.safetensors', root / 'second.safetensors']
            for file in files:
                file.write_bytes(payload)
            with (data / 'model_files.csv').open('w', encoding='utf-8-sig', newline='') as stream:
                writer = csv.DictWriter(stream, fieldnames=['CurrentPath', 'FileName', 'SizeBytes', 'StorageCode', 'StorageTier'])
                writer.writeheader()
                for file in files:
                    writer.writerow(dict(CurrentPath=str(file), FileName=file.name, SizeBytes=len(payload), StorageCode='R4', StorageTier='ACTIVE'))
            report = data / 'duplicate_report.csv'
            report.write_bytes(b'previous completed report\n')
            entry = scripts / 'scan_duplicates.ps1'
            source = entry.read_text(encoding='utf-8-sig')
            # Simulate ComputeHash raising halfway through a remote-file read.
            target = str(files[1]).replace("'", "''")
            injected = source.replace('            $sha = ([BitConverter]',
                                      "            if ($path -eq '" + target + "') { throw [System.IO.IOException]::new('Simulated network path was not found') }\n            $sha = ([BitConverter]", 1)
            self.assertNotEqual(source, injected)
            entry.write_text(injected, encoding='utf-8-sig')
            command = [settings['powershell'], '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'Bypass',
                       '-File', str(entry), '-ConfigPath', str(cfg), '-IgnoreComfyGuard']
            def run():
                return subprocess.run(command, capture_output=True, encoding='utf-8', errors='replace', timeout=20)
            failed = run()
            self.assertNotEqual(failed.returncode, 0)
            self.assertIn('Completed hashes are saved', failed.stderr)
            self.assertEqual(report.read_bytes(), b'previous completed report\n')
            def cache():
                with (data / 'hash_cache.csv').open(encoding='utf-8-sig', newline='') as stream:
                    return list(csv.DictReader(stream))
            rows = cache()
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]['Path'], str(files[0]))
            self.assertEqual(rows[0]['SHA256'].lower(), hashlib.sha256(payload).hexdigest())
            entry.write_text(source, encoding='utf-8-sig')
            recovered = run()
            self.assertEqual(recovered.returncode, 0, recovered.stderr)
            self.assertNotIn('HASH candidate: ' + str(files[0]), recovered.stdout)
            self.assertIn('HASH candidate: ' + str(files[1]), recovered.stdout)
            self.assertEqual(len(cache()), 2)
            with report.open(encoding='utf-8-sig', newline='') as stream:
                self.assertEqual(len(list(csv.DictReader(stream))), 1)
            self.assertTrue(all(file.read_bytes() == payload for file in files))


if __name__ == '__main__':
    unittest.main()
