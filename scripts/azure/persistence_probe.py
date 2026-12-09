#!/usr/bin/env python3
"""Produce non-secret logical/database/artifact hashes for a restart/restore check."""
import hashlib
import json
import sqlite3
from pathlib import Path

root=Path('/srv/gradient')
with sqlite3.connect(root/'runs/media-studio/studio.sqlite3') as db:
    objects=db.execute('SELECT * FROM objects ORDER BY kind,id').fetchall()
    events=db.execute('SELECT * FROM events ORDER BY seq').fetchall()
    counts=dict(db.execute('SELECT kind,count(*) FROM objects GROUP BY kind'))
files={str(p.relative_to(root)):hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((root/'outbox').rglob('*')) if p.is_file()}
for p in sorted((root/'runs/media-studio/jobs').glob('*/results.json')):
    files[str(p.relative_to(root))]=hashlib.sha256(p.read_bytes()).hexdigest()
print(json.dumps({'objects':counts,'database_logical_sha256':hashlib.sha256(json.dumps([objects,events],sort_keys=True).encode()).hexdigest(),'artifact_sha256':hashlib.sha256(json.dumps(files,sort_keys=True).encode()).hexdigest(),'artifact_files':len(files)},sort_keys=True))
