#!/usr/bin/env python3
"""Make the smoke-test shutter WAV per the fork's custom-shutter-sound rules.

RIFF WAV, uncompressed 16-bit LE PCM, 48 kHz stereo, 0.5 s (under the 1.5 s
and 288,000-PCM-byte limits), ASCII filename with the .wav extension.  The
card script (make_smoke_card.py) puts it under CUSTOM_SOUND/.

Usage:

  python3 make_smoke_wav.py <output.wav>

The generator first ran from a session directory (/tmp/opencode); fix
wave 1 moved it here unchanged (finding M-3).
"""
import math
import struct
import sys

out = sys.argv[1] if len(sys.argv) > 1 else 'test.wav'
rate, seconds, freq = 48000, 0.5, 440
frames = int(rate * seconds)
pcm = bytearray()
for n in range(frames):
    # left 440 Hz, right 660 Hz, 1/8 full scale, 10 ms fade-in and fade-out
    env = min(1.0, n / (rate * 0.01), (frames - 1 - n) / (rate * 0.01))
    left = int(0.125 * 32767 * env * math.sin(2 * math.pi * freq * n / rate))
    right = int(0.125 * 32767 * env * math.sin(2 * math.pi * 660 * n / rate))
    pcm += struct.pack('<hh', left, right)

data = bytes(pcm)
header = b'RIFF' + struct.pack('<I', 36 + len(data)) + b'WAVE'
header += b'fmt ' + struct.pack('<IHHIIHH', 16, 1, 2, rate,
                                rate * 4, 4, 16)
header += b'data' + struct.pack('<I', len(data))
with open(out, 'wb') as stream:
    stream.write(header + data)
print(f'{out}: {len(header) + len(data)} bytes, {frames} frames, '
      f'{len(data)} PCM bytes')
