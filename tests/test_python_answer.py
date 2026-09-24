"""Test the manually reviewed model answer; never execute arbitrary future output."""
import json
from pathlib import Path
import re
import unittest

PROJECT = Path(__file__).resolve().parents[1]
EXPECTED = 'def average(values):\n    if not values:\n        return 0\n    return sum(values) / len(values)'


class PythonAnswerTest(unittest.TestCase):
    def test_reviewed_answer(self):
        report = json.loads(sorted((PROJECT / 'results').glob('*-quality-*.json'))[-1].read_text(encoding='utf-8'))
        output = next(r['output'] for r in report['tests'] if r['name'] == 'python_bugfix')
        code = re.sub(r'^```python\s*|\s*```$', '', output).strip()
        self.assertEqual(code, EXPECTED, 'Changed answer requires review before execution')
        namespace = {}
        exec(compile(code, '<reviewed-model-answer>', 'exec'), {'__builtins__': {'sum': sum, 'len': len}}, namespace)
        average = namespace['average']
        for values, expected in [([], 0), ([5], 5), ([1, 2, 3], 2), ([-4, 2], -1), ([0.5, 1.5], 1)]:
            with self.subTest(values=values):
                self.assertEqual(average(values), expected)


if __name__ == '__main__':
    unittest.main()
