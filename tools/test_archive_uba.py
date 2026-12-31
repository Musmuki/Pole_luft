# offline: broken answers must not lose anything
import sys, tempfile, pathlib; sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import archive_uba as a
from datetime import date
a.time.sleep = lambda s: None; a.OUT = pathlib.Path(tempfile.mkdtemp()); today = date(2027,1,1); calls = []
(a.OUT/'stations.csv').write_text('good')
def fake(path, tries=4, timeout=180):
    calls.append(path)
    if path.startswith('stations'): return MODE['st']
    day, comp = path.split('date_from=')[1][:10], path.split('component=')[1].split('&')[0]
    if MODE.get('down'): raise OSError('down')
    if comp == '9' and day == '2026-12-31': raise ValueError('html')
    if comp == '1' and day == '2026-12-30' and calls.count(path) < 3: return {'data': []}
    n = 24 if path.split('scope=')[1][0] in '24' else 1
    return {'data': {str(i): {f'{day} {h:02d}:00:00': [0,0,10+h] for h in range(n)} for i in range(1,61)}}
a.get = fake
for st in ({'data': []}, {'data': {}, 'indices': []}, {'indices': ['station id'], 'data': {'1': ['1']}}):
    MODE = {'st': st}; a.write_stations(); assert (a.OUT/'stations.csv').read_text() == 'good'
MODE = {'st': {'data': []}, 'down': True}; assert a.main.__call__ and a.daily(today) == 1; assert not list(a.OUT.glob('2026/*'))
MODE = {'st': {'data': []}}; assert a.daily(today) == 0
left = a.completeness(date(2026,12,18), date(2026,12,31)); assert dict(left) == {'pm25': ['2026-12-31']}, dict(left)
calls.clear(); a.daily(today); assert calls and all('2026-12-31' in c and 'component=9' in c for c in calls), calls
print('offline tests ok')
