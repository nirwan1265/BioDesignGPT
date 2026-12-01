#!/usr/bin/env python3
"""Version-isolated 0.1.4 expansion, full-error preflight and compaction."""
import argparse
import copy
import json
from decimal import Decimal
from pathlib import Path
from jsonschema import Draft202012Validator
from contract_v014 import FULL, COMPACT, POLICY, read_json, is_fact, chosen, normalizations
from evidence_v014 import resolve_evidence, compact_piece
from validate_v014 import validate
from codec import empty, dereference, fact_schema


class ReadingError(ValueError):
    def __init__(self, report):
        self.report = report
        super().__init__(json.dumps(report['errors'], ensure_ascii=False))


def preflight(document, source):
    """Collect every independent mechanical error on a processable compact record.

    No modifications to inputs, source text, model claims or reference targets.
    A returned diagnostic reading with errors is NOT an accepted answer.
    """
    shape = []
    for schema, value, base in ((COMPACT, document, ''), (FULL['properties']['source'], source, '/source')):
        for e in Draft202012Validator(schema).iter_errors(value):
            path = base + '/' + '/'.join(str(x) for x in e.absolute_path)
            shape.append({'code': 'schema', 'path': path, 'message': e.message})
    if shape:
        return {'reading': None, 'valid': False, 'canonical_pass': False, 'training_eligible': False,
                'human_review_required': True, 'errors': shape, 'review': [], 'structural_checks_complete': False}
    text = source['text']
    numeric = []
    def node(value, schema, path):
        schema = dereference(schema, FULL)
        if fact_schema(schema, FULL):
            evidence = resolve_evidence(value['e'], text)
            kind = schema['oneOf'][0]['properties']['value'].get('type')
            is_number = kind in ('number', 'integer')
            if 'v' in value:
                v, status = value['v'], value.get('s', 'explicit')
            elif is_number or kind == 'boolean':
                v, status = None, value.get('s', 'explicit')
            else:
                v, status = ' '.join(e['quote'] for e in evidence), value.get('s', 'explicit')
            fact = {'value': v, 'status': status, 'evidence': evidence}
            if is_number:
                numeric.append((path, fact, value.get('s', 'explicit')))
            return fact
        if 'oneOf' in schema:
            return None if value is None else node(value, schema['oneOf'][1], path)
        if schema.get('type') == 'array':
            return [node(v, schema['items'], path + (i,)) for i, v in enumerate(value)]
        if schema.get('type') == 'object':
            result = {}
            for key, child in schema['properties'].items():
                if key == 'evidence' and 'alternatives' in schema['properties']:
                    result[key] = resolve_evidence(value[key], text)
                elif key in value:
                    result[key] = node(value[key], child, path + (key,))
                elif key == 'label':
                    result[key] = 'Reading ' + value['id']
                else:
                    result[key] = empty(child, FULL)
            return result
        return copy.deepcopy(value)
    full = {'schema_version': '0.1.4', 'evidence_policy': POLICY, 'source': copy.deepcopy(source),
            'readings': node(document['r'], FULL['properties']['readings'], ('readings',)),
            'ambiguities': node(document.get('a', []), FULL['properties']['ambiguities'], ('ambiguities',)),
            'normalizations': []}
    for path, fact, status in numeric:
        if fact['value'] is None:
            study = full['readings'][path[1]]['study']
            candidate = chosen(full, study, path[3:], fact)
            if candidate:
                value = candidate['value']
                fact.update(value=int(value) if value == value.to_integral_value() else float(value), status=status)
    full['normalizations'] = normalizations(full)
    return {'reading': full, **validate(full)}


def expand(document, source):
    result = preflight(document, source)
    if not result['valid']:
        raise ReadingError({k: v for k, v in result.items() if k != 'reading'})
    return result['reading']


def compact(document):
    report = validate(document)
    if not report['valid']:
        raise ReadingError(report)
    def evidence(pieces):
        values = [compact_piece(e) for e in pieces]
        return values[0] if len(values) == 1 else values
    def node(value, path):
        if is_fact(value):
            if value['status'] == 'not_stated':
                return None
            result = {'e': evidence(value['evidence'])}
            if value['value'] is not None:
                result['v'] = value['value']
            if value['status'] == 'implied':
                result['s'] = 'implied'
            if isinstance(value['value'], str) and value['value'] == ' '.join(e['quote'] for e in value['evidence']):
                result.pop('v', None)
            if isinstance(value['value'], (int, float)) and not isinstance(value['value'], bool):
                study = document['readings'][path[1]]['study']
                candidate = chosen(document, study, path[3:], value)
                if candidate and candidate['value'] == Decimal(str(value['value'])):
                    result.pop('v', None)
            return result
        if isinstance(value, dict):
            result = {}
            for key, child in value.items():
                out = evidence(child) if key == 'evidence' and 'alternatives' in value else node(child, path + (key,))
                if out not in (None, [], {}) or key == 'study':
                    result[key] = out
            return result
        if isinstance(value, list):
            return [node(v, path + (i,)) for i, v in enumerate(value)]
        return value
    result = {'v': '0.1.4', 'r': node(document['readings'], ('readings',))}
    if document['ambiguities']:
        result['a'] = node(document['ambiguities'], ('ambiguities',))
    Draft202012Validator(COMPACT).validate(result)
    return result


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('action', choices=('preflight', 'expand', 'compact'))
    p.add_argument('file', type=Path)
    p.add_argument('--source', type=Path)
    a = p.parse_args(argv)
    try:
        document = read_json(a.file)
        if a.action == 'compact':
            if a.source:
                p.error('compact takes source from the canonical record')
            result = compact(document)
            report = validate(document)
        else:
            if not a.source:
                p.error('an explicit source file is required')
            source = read_json(a.source)
            report = preflight(document, source.get('source', source) if isinstance(source, dict) else source)
            result = report if a.action == 'preflight' or not report['valid'] else report['reading']
        print(json.dumps(result, ensure_ascii=False, separators=(',', ':'), allow_nan=False))
        return 2 if not report['valid'] else (0 if report['canonical_pass'] else 3)
    except (OSError, ValueError) as exc:
        print(json.dumps({'valid': False, 'canonical_pass': False, 'error': str(exc)}, ensure_ascii=False))
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
