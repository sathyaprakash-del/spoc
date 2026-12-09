# Reproducing the focused scorer probes

These are local audit probes, not an end-to-end test suite. They execute only the AST-extracted `check_schedule` function from `research/eval.py`; no runner imports, model calls, paid-provider calls, or generated datasets are involved.

The recorded source commit and SHA-256 are in [the results](SCORER_EDGE_PROBE_RESULTS.json). If the source hash changes, rerunning evaluates the new implementation, not necessarily the recorded baseline. Run the following from the repository root with Python 3.11+:

```python
from pathlib import Path
import ast
import hashlib
import math
from collections import defaultdict
from datetime import date, datetime, timedelta

source = Path('research/eval.py').read_text(encoding='utf-8')
print('scorer SHA256:', hashlib.sha256(Path('research/eval.py').read_bytes()).hexdigest())
tree = ast.parse(source)
fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef)
          and n.name == 'check_schedule')
ns = dict(Any=object, date=date, datetime=datetime, timedelta=timedelta,
          math=math, defaultdict=defaultdict)
exec(compile(ast.Module(body=[fn], type_ignores=[]), 'research/eval.py', 'exec'), ns)
check = ns['check_schedule']
start = datetime(2026, 12, 15)
end = start + timedelta(days=7)
window = (start.date(), (end - timedelta(days=1)).date())
fmt = '%Y-%m-%dT%H:%M'

# P01: valid one-hour slots, followed by a zero-length final slot.
titles, rows, cleared = {}, [], set()
for i in range(168):
    tid = f'T{i:03}'
    titles[tid] = dict(duration_min='60', series_id='', episode_no='')
    cleared.add((tid, 'IN'))
    rows.append(dict(channel_id='CH1', title_id=tid,
                     start_ts=(start + timedelta(hours=i)).strftime(fmt),
                     end_ts=(start + timedelta(hours=i + 1)).strftime(fmt)))
titles['ZERO'] = dict(duration_min='60', series_id='', episode_no='')
cleared.add(('ZERO', 'IN'))
rows.append(dict(channel_id='CH1', title_id='ZERO',
                 start_ts=end.strftime(fmt), end_ts=end.strftime(fmt)))
print('P01 issues:', check(rows, dict(territory='IN'), window, titles, 0, cleared))

# P02: episode 1 exists, but the cycle repeats 2,3,2,3... .
titles = {f'E{n}': dict(duration_min='720', series_id='S1', episode_no=str(n))
          for n in (1, 2, 3)}
rows = [dict(channel_id='CH1', title_id=f'E{2 + i % 2}',
             start_ts=(start + timedelta(hours=12*i)).strftime(fmt),
             end_ts=(start + timedelta(hours=12*(i+1))).strftime(fmt))
        for i in range(14)]
print('P02 issues:', check(rows, dict(territory='IN'), window, titles, 0,
                           {('E2', 'IN'), ('E3', 'IN')}))

# P03/P04 are arithmetic counterexamples, not full block runs.
exact = 60 + 0.5 * math.ceil(60 / 60)
print('P03 exact vs rounded:', exact, int(round(exact)))
print('P04 full vs top-80 cycle minutes:', 200 * 10, 80 * 10)
```

Observed at the recorded baseline: P01 `[]`, P02 `[]`, P03 `60.5` versus `60`, P04 `2000` versus `800`. Required interpretation is in the [audit report](../MEDIA_ARCHITECTURE_AUDIT.md). Empty scorer issues for P01/P02 expose missing local validation; they are not acceptance passes.
