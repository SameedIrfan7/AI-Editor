"""Local, explicit edit feedback and scoped retrieval."""

import json
from pathlib import Path
import sqlite3
from contextlib import contextmanager


@contextmanager
def database(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute('''CREATE TABLE IF NOT EXISTS corrections (
            id INTEGER PRIMARY KEY, project TEXT, standing INTEGER NOT NULL, decision TEXT NOT NULL,
            reason TEXT NOT NULL, context TEXT NOT NULL, cut TEXT, original TEXT, updated TEXT
        )''')
        yield connection


def relevant(path, project, brief):
    if not path.is_file():
        return []
    with database(path) as connection:
        rows = connection.execute(
            'SELECT * FROM corrections WHERE standing = 1 OR project = ? ORDER BY id DESC LIMIT 50',
            (project,)).fetchall()
    current = set(brief.lower().split())
    result = []
    for row in rows:
        context = json.loads(row['context'])
        previous = set(context.get('brief', '').lower().split())
        if row['project'] == project or not previous or current & previous:
            result.append({'id': row['id'], 'decision': row['decision'], 'reason': row['reason'],
                           'cut': json.loads(row['cut']) if row['cut'] else None})
    return result


def action(args, path):
    with database(path) as connection:
        if args.action == 'list':
            return [dict(row) for row in connection.execute('SELECT * FROM corrections ORDER BY id')]
        if args.action == 'delete':
            return {'deleted': connection.execute('DELETE FROM corrections WHERE id = ?', (args.id,)).rowcount}
        if args.action == 'edit':
            changed = connection.execute('UPDATE corrections SET reason = ?, decision = COALESCE(?, decision) WHERE id = ?',
                                         (args.reason, args.decision, args.id)).rowcount
            return {'updated': changed}
        if not (args.project or args.standing):
            raise ValueError('Specify --project or explicitly choose --standing.')
        original = json.loads(Path(args.plan).read_text())
        updated = json.loads(Path(args.updated).read_text()) if args.updated else None
        cut = None
        if args.cut is not None:
            if not 1 <= args.cut <= len(original['timeline']):
                raise ValueError('Cut index is outside the edit plan.')
            entry = original['timeline'][args.cut - 1]
            source = next(s for s in original['sources'] if s['id'] == entry['source_id'])
            cut = {**entry, 'sha256': source['sha256']}
        elif updated is None:
            raise ValueError('Specify --cut or attach an updated plan with --updated.')
        context = {key: original.get(key, '') for key in ('brief', 'theme')}
        inserted = connection.execute(
            'INSERT INTO corrections(project,standing,decision,reason,context,cut,original,updated) VALUES (?,?,?,?,?,?,?,?)',
            (args.project, int(args.standing), args.decision, args.reason, json.dumps(context),
             json.dumps(cut), json.dumps(original), json.dumps(updated)))
        return {'recorded': inserted.lastrowid}
