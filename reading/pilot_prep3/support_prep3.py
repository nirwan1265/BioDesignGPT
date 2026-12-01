"""Prep3 only: six fixed dev questions, two teaching examples, frozen reading contract."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'pilot_v013'))
import pilot_support_v013 as previous
from pilot_support_v013 import (SCHEMA, TOKENIZER_MANIFEST, TEACHER, sha, digest, dumps,
    write_json, offline, versions, fixtures, count, chat_counts, p95,
    fingerprint_tokenizer, tokenizer_candidates, load_tokenizer, read_json)
from decoder_profile_r2 import DECODER, PROFILE, ordered
from codec import expand

VERSION = '0.1.3'
PREP = 'prep3'
PROMPT = HERE / 'PROMPT.v0.1.3.prep3.txt'
SELECTION = HERE / 'dev_questions.v0.1.3.prep3.json'
MANIFEST = HERE / 'INPUTS.v0.1.3.prep3.json'
SHOTS = ('tank_allocation', 'material_assays')
EXPECTED = {'main': ('pq_0113', 'pq_0358', 'pq_0733', 'pq_0809'),
            'regression': ('pq_0066', 'pq_1486')}


def run_tag(run_id):
    # Reuse ID validation only; previous naming stays frozen.
    previous.run_tag(run_id)
    return f'v{VERSION}_{PREP}_{run_id}'


def run_directory(out_root, run_id):
    return Path(out_root) / ('reading_prep_' + run_tag(run_id))


def artifact(directory, kind, run_id, suffix='json'):
    previous.artifact(directory, kind, run_id, suffix)
    return Path(directory) / f'{kind}_{run_tag(run_id)}.{suffix}'


def questions():
    selected = read_json(SELECTION)
    if selected['source_path'] != 'training/paper_questions/splits/dev.jsonl':
        raise ValueError('Only the recorded dev source is permitted')
    rows = selected['questions']
    expected = [(identifier, group) for group, ids in EXPECTED.items() for identifier in ids]
    if [(r['id'], r['evaluation_group']) for r in rows] != expected:
        raise ValueError('Prep3 requires exactly four main and two regression cases in the frozen order')
    if len({r['paper'] for r in rows}) != 6:
        raise ValueError('Questions must come from six different source papers')
    for r in rows:
        if r['split'] != 'dev' or digest(r['prompt']) != r['prompt_sha256']:
            raise ValueError('Invalid dev selection or prompt hash')
    return rows


def verify_dev_source(repo):
    """Explicit dev file only; no globbing, labels, methods or split discovery."""
    path = Path(repo) / 'training/paper_questions/splits/dev.jsonl'
    selected = read_json(SELECTION)
    if sha(path) != selected['source_sha256']:
        raise ValueError('Dev source hash changed; do not silently reselect')
    import json
    wanted = {q['id']: q for q in questions()}
    seen = set()
    for number, line in enumerate(path.read_bytes().splitlines(keepends=True), 1):
        row = json.loads(line)
        if row['id'] not in wanted:
            continue
        q = wanted[row['id']]
        if (row['id'] in seen or row['prompt'] != q['prompt'] or row['paper'] != q['paper']
                or number != q['source_line'] or digest(line.decode('utf-8')) != q['source_line_sha256']):
            raise ValueError('Selected dev record differs from source')
        seen.add(row['id'])
    if seen != set(wanted):
        raise ValueError('Selected dev questions missing from source')
    return {'verified': True, 'source_sha256': sha(path), 'questions': len(seen)}


def teaching_examples():
    result = []
    for name in SHOTS:
        paths = {form: HERE / 'examples' / f'{name}.v0.1.3.prep3.{form}.json'
                 for form in ('source', 'compact', 'full')}
        src, c, full = [read_json(paths[k]) for k in ('source', 'compact', 'full')]
        if expand(c, src) != full:
            raise ValueError('Teaching example expansion mismatch: ' + name)
        result.append({'name': name, 'source': src, 'compact': ordered(c, read_json(SCHEMA)),
                       'full': full, 'files': {str(p.relative_to(ROOT)): sha(p) for p in paths.values()}})
    return result


def messages(question, shots=False):
    result = [{'role': 'system', 'content': PROMPT.read_text(encoding='utf-8')}]
    if shots:
        for f in teaching_examples():
            result.extend([{'role': 'user', 'content': f['source']['text']},
                           {'role': 'assistant', 'content': dumps(f['compact'])}])
    result.append({'role': 'user', 'content': question})
    return result


def input_hashes():
    # Verifies all older frozen contracts, schemas, decoder policy and fixtures.
    result = previous.input_hashes()
    manifest = read_json(MANIFEST)
    expected_files = {p.relative_to(ROOT).as_posix() for p in HERE.rglob('*')
                      if p.is_file() and (p.suffix == '.py' or p.name in (PROMPT.name, SELECTION.name, 'prepare.slurm')
                                         or p.parent.name == 'examples')}
    if set(manifest['sha256']) != expected_files:
        raise ValueError('Prep3 input manifest file set differs')
    for name, expected in manifest['sha256'].items():
        path = ROOT / name
        if sha(path) != expected:
            raise ValueError('Prep3 frozen input hash mismatch: ' + name)
        result[name] = expected
    result[str(MANIFEST.relative_to(ROOT))] = sha(MANIFEST)
    questions()
    teaching_examples()
    return result
