"""Prep4: six pinned fresh dev questions; no split discovery or label access."""
from pathlib import Path
import copy
import sys
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'pilot_v013'))
sys.path.insert(0, str(ROOT / 'pilot_prep3'))
sys.path.insert(0, str(ROOT / 'v014'))
import pilot_support_v013 as previous
import support_prep3 as prep3
from pilot_support_v013 import (TOKENIZER_MANIFEST, TEACHER, sha, digest, dumps,
    write_json, offline, versions, count, chat_counts, p95, fingerprint_tokenizer,
    tokenizer_candidates, load_tokenizer, read_json)
from decoder_profile_v014 import CANONICAL as SCHEMA, DECODER, PROFILE, derive, ordered
from codec_v014 import preflight
VERSION = '0.1.4'
PREP = 'prep4'
PROMPT = HERE / 'PROMPT.v0.1.4.prep4.txt'
SELECTION = HERE / 'dev_questions.v0.1.4.prep4.json'
MANIFEST = HERE / 'INPUTS.v0.1.4.prep4.json'
SHOTS = ('tank_allocation', 'material_assays', 'typed_relationships')
EXPECTED = {'main': ('pq_0849', 'pq_1047', 'pq_1086', 'pq_1089', 'pq_1096', 'pq_1142')}


def run_tag(run_id):
    previous.run_tag(run_id)
    return f'v{VERSION}_{PREP}_{run_id}'


def run_directory(out_root, run_id):
    return Path(out_root) / ('reading_prep_' + run_tag(run_id))


def artifact(directory, kind, run_id, suffix='json'):
    previous.artifact(directory, kind, run_id, suffix)
    return Path(directory) / f'{kind}_{run_tag(run_id)}.{suffix}'


def questions():
    selection = read_json(SELECTION)
    if selection['source_path'] != 'training/paper_questions/splits/dev.jsonl':
        raise ValueError('Only the explicit dev file is authorized')
    rows = selection['questions']
    if [(q['id'], q['evaluation_group']) for q in rows] != [(i, 'main') for i in EXPECTED['main']]:
        raise ValueError('Exactly six pinned main questions required; no replacements')
    prior = prep3.questions()
    if selection['excluded_prior'] != [{k: q[k] for k in ('id', 'paper', 'prompt_sha256')} for q in prior]:
        raise ValueError('Prior-case exclusion record differs')
    old_ids, old_papers, old_text = ({q[key] for q in prior} for key in ('id', 'paper', 'prompt'))
    teaching = {f['source']['text'] for f in teaching_examples()}
    if len({q['paper'] for q in rows}) != 6:
        raise ValueError('Six different source papers required')
    for q in rows:
        if (q['split'] != 'dev' or digest(q['prompt']) != q['prompt_sha256']
            or q['id'] in old_ids or q['paper'] in old_papers or q['prompt'] in old_text | teaching):
            raise ValueError('Changed/non-dev/previously used selection')
    return rows


def verify_dev_source(repo):
    import json
    path = Path(repo) / 'training/paper_questions/splits/dev.jsonl'
    selection = read_json(SELECTION)
    if sha(path) != selection['source_sha256']:
        raise ValueError('Dev file changed; never silently reselect')
    wanted = {q['id']: q for q in questions()}
    seen = set()
    for n, line in enumerate(path.read_bytes().splitlines(keepends=True), 1):
        q = json.loads(line)
        if q['id'] not in wanted:
            continue
        expected = wanted[q['id']]
        if (q['id'] in seen or q['paper'] != expected['paper'] or q['prompt'] != expected['prompt']
            or n != expected['source_line'] or digest(line.decode()) != expected['source_line_sha256']):
            raise ValueError('Selected source record changed')
        seen.add(q['id'])
    if seen != set(wanted):
        raise ValueError('Missing selected dev records')
    return {'verified': True, 'source_sha256': sha(path), 'questions': len(seen)}


def projected_fixture(f):
    # Synthetic fixtures only, never historical generated answers. Revalidate
    # every projected fact; do not change occurrences or repair any evidence.
    c = copy.deepcopy(f['compact'])
    c['v'] = VERSION
    result = preflight(c, f['source'])
    if not result['canonical_pass']:
        raise ValueError('Synthetic fixture requires reviewed reannotation: ' + f['name'])
    return {**f, 'compact': ordered(c, read_json(SCHEMA)), 'full': result['reading']}


def new_fixtures():
    rows = []
    for name in ('numeric_boundary', 'unresolved_number', 'selected_occurrence', 'typed_relationships', 'multiple_errors'):
        base = ROOT / 'examples/v0.1.4'
        source = read_json(base / f'{name}.source.json')
        compact = read_json(base / f'{name}.compact.json')
        result = preflight(compact, source)
        rows.append({'name': name, 'source': source, 'compact': ordered(compact, read_json(SCHEMA)),
                     'full': result['reading'], 'canonical_pass': result['canonical_pass'],
                     'purpose': 'synthetic contract diagnostic, not a training label'})
    return rows


def fixtures():
    return [projected_fixture(f) for f in previous.fixtures()] + new_fixtures()


def teaching_examples():
    return [projected_fixture(f) for f in prep3.teaching_examples()] + [next(f for f in new_fixtures() if f['name'] == 'typed_relationships')]


def messages(question, shots=False):
    result = [{'role': 'system', 'content': PROMPT.read_text(encoding='utf-8')}]
    if shots:
        for f in teaching_examples():
            result.extend([{'role': 'user', 'content': f['source']['text']},
                           {'role': 'assistant', 'content': dumps(f['compact'])}])
    result.append({'role': 'user', 'content': question})
    return result


def input_hashes():
    result = prep3.input_hashes()  # includes preserved contracts, old helpers/examples
    for name, expected in read_json(ROOT / 'CONTRACT.v0.1.4.json')['sha256'].items():
        if sha(ROOT / name) != expected:
            raise ValueError('0.1.4 contract hash mismatch: ' + name)
        result[name] = expected
    result['CONTRACT.v0.1.4.json'] = sha(ROOT / 'CONTRACT.v0.1.4.json')
    decoder, policy = derive(read_json(SCHEMA))
    profile = read_json(PROFILE)
    if decoder != read_json(DECODER) or profile != {'canonical_sha256': sha(SCHEMA), 'decoder_sha256': sha(DECODER), 'policy': policy}:
        raise ValueError('0.1.4 decoder/profile projection mismatch')
    manifest = read_json(MANIFEST)
    expected_files = {p.relative_to(ROOT).as_posix() for p in HERE.iterdir()
                      if p.is_file() and (p.suffix == '.py' or p.name in (PROMPT.name, SELECTION.name, 'prepare.slurm'))}
    expected_files |= {str(p.relative_to(ROOT)) for p in (DECODER, PROFILE)}
    if set(manifest['sha256']) != expected_files:
        raise ValueError('Prep4 manifest file set differs')
    for name, expected in manifest['sha256'].items():
        if sha(ROOT / name) != expected:
            raise ValueError('Prep4 input hash mismatch: ' + name)
        result[name] = expected
    result[str(MANIFEST.relative_to(ROOT))] = sha(MANIFEST)
    questions()
    return result
