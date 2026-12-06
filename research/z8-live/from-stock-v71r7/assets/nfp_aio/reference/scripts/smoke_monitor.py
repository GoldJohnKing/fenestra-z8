#!/usr/bin/env python3
#!/usr/bin/env python3
"""z8-qemu boot smoke monitor: poll /state, collect frames, clean /stop.

Runs beside tools/run_native.py.  Collects display frames (the boot banner
and the shooting-ready screen) as evidence artifacts, records the /state
timeline, and ends the session with /stop once shooting-ready is reached.
No button or contact input is ever sent, so the run stays inside the
range an agent may do on its own (the z8-qemu rules of the repository
notes).

Usage:

  python3 smoke_monitor.py <run directory> [<port>] [<ready timeout s>]

<run directory> is the --output directory of run_native.py; the port is
its --port (default 8790); the ready timeout defaults to 420 s of wall
clock.  The summary lands in <run directory>/smoke-monitor.json.

The script first ran from a session directory as task10_monitor.py with
the arguments read from sys.argv by position; fix wave 1 moved it here
(finding M-3), the behaviour unchanged.
"""
import argparse
import json
import time
import urllib.request
from pathlib import Path

parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
parser.add_argument('run', type=Path, help='the --output directory of run_native.py')
parser.add_argument('port', type=int, nargs='?', default=8790)
parser.add_argument('ready_timeout', type=float, nargs='?', default=420.0)
_args = parser.parse_args()
RUN = _args.run
PORT = _args.port
BASE = f'http://127.0.0.1:{PORT}'
READY_TIMEOUT = _args.ready_timeout

endpoint = RUN / 'control-endpoint.json'
deadline = time.monotonic() + 60.0
while not endpoint.is_file() and time.monotonic() < deadline:
    time.sleep(1.0)
if not endpoint.is_file():
    raise SystemExit('control endpoint never appeared')
info = json.loads(endpoint.read_text())
print('endpoint:', info['url'], flush=True)

with urllib.request.urlopen(BASE + '/control-session') as r:
    session = json.loads(r.read())
token = session['token']

timeline = []
frames = []
started = time.monotonic()
last_frame = -99.0
ready_seen = None
banner_saved = False


def state():
    with urllib.request.urlopen(BASE + '/state', timeout=10) as r:
        return json.loads(r.read())


def grab(tag):
    target = RUN / f'frame-{tag}.png'
    with urllib.request.urlopen(BASE + '/frame.png', timeout=10) as r:
        data = r.read()
    target.write_bytes(data)
    frames.append(dict(tag=tag, file=target.name, bytes=len(data),
                       wall_seconds=round(time.monotonic() - started, 1)))
    print(f'frame {tag}: {len(data)} B', flush=True)


while time.monotonic() - started < READY_TIMEOUT:
    try:
        s = state()
    except Exception as error:
        timeline.append(dict(wall=round(time.monotonic() - started, 1), error=str(error)))
        time.sleep(2.0)
        continue
    row = dict(wall=round(time.monotonic() - started, 1),
               ready=s.get('ready'), shooting_mode=s.get('shooting_mode'),
               submitted=s.get('submitted_inputs'),
               display_frames=(s.get('info') or {}).get('display_frames')
               if isinstance(s.get('info'), dict) else None)
    timeline.append(row)
    if s.get('ready') and ready_seen is None:
        ready_seen = row
    now = time.monotonic() - started
    if now - last_frame >= 12.0:
        grab(f't{int(now):03d}s')
        last_frame = now
        if not banner_saved and now > 12.0:
            banner_saved = True
    if s.get('ready'):
        grab('ready')
        break
    time.sleep(3.0)

if ready_seen is not None:
    # let the ready screen settle, then one more frame
    time.sleep(5.0)
    grab('ready-settled')

request = urllib.request.Request(BASE + '/stop', data=b'', method='POST',
                                 headers={'X-Control-Token': token})
with urllib.request.urlopen(request, timeout=10) as r:
    r.read()
print('/stop sent', flush=True)

out = RUN / 'smoke-monitor.json'
out.write_text(json.dumps(dict(port=PORT, session=session['session'],
                               timeline=timeline, frames=frames,
                               ready=ready_seen), indent=1))
print('monitor summary:', out)
