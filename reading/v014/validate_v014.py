#!/usr/bin/env python3
"""Validate only canonical 0.1.4 records; old validators and contracts are untouched."""
import argparse
import json
import math
from decimal import Decimal
from pathlib import Path
from jsonschema import Draft202012Validator
from contract_v014 import FULL, POLICY, read_json, facts, pointer, arithmetic, candidates, chosen, normalizations
from evidence_v014 import compact_piece, resolve_piece, raw_evidence
from structure_v014 import check_structure


def evidence_nodes(value, path=()):
    if isinstance(value, dict):
        if set(value) == {'quote', 'requested_occurrence', 'resolution', 'candidates', 'span'}:
            yield path, value
        else:
            for key, child in value.items():
                yield from evidence_nodes(child, path + (key,))
    elif isinstance(value, list):
        for i, child in enumerate(value):
            yield from evidence_nodes(child, path + (i,))


def fact_kind(parts):
    schema = FULL['$defs']['study']
    for key in parts:
        while '$ref' in schema:
            schema = FULL['$defs'][schema['$ref'].split('/')[-1]]
        if 'oneOf' in schema:
            schema = next(s for s in schema['oneOf'] if s.get('type') != 'null')
            while '$ref' in schema:
                schema = FULL['$defs'][schema['$ref'].split('/')[-1]]
        schema = schema['items'] if isinstance(key, int) else schema['properties'][key]
    while '$ref' in schema:
        schema = FULL['$defs'][schema['$ref'].split('/')[-1]]
    kind = schema['oneOf'][0]['properties']['value'].get('type')
    return kind


def validate(document):
    report = {'schema_version': '0.1.4', 'valid': False, 'canonical_pass': False,
              'evidence_resolved': False, 'values_resolved': False, 'review_required': False,
              'training_eligible': False, 'human_review_required': True,
              'errors': [], 'review': [], 'evidence_spans': [], 'structural_checks_complete': False}
    def error(code, path, message):
        report['errors'].append({'code': code, 'path': path, 'message': message})
    def review(code, path, message):
        report['review'].append({'code': code, 'path': path, 'message': message})
    for issue in Draft202012Validator(FULL).iter_errors(document):
        error('schema', pointer(issue.absolute_path), issue.message)
    if report['errors']:
        return report  # Every shape error is listed; unsafe shapes cannot be walked as a study.
    text = document['source']['text']
    report['evidence_resolved'] = True
    for path, piece in evidence_nodes(document):
        expected = resolve_piece(compact_piece(piece), text)
        location = pointer(path)
        if piece != expected:
            error('evidence_provenance', location, 'Evidence candidates, resolution and selected span must exactly match recomputation.')
        if expected['resolution'] != 'resolved':
            report['evidence_resolved'] = False
        if expected['resolution'] == 'absent':
            error('evidence_not_found', location, 'No exact quote at eligible lexical/numeric boundaries. No spelling/case repair is allowed.')
        elif expected['resolution'] == 'invalid_occurrence':
            error('evidence_occurrence', location, 'Requested occurrence does not exist among eligible matches.')
        elif expected['resolution'] == 'ambiguous':
            review('evidence_ambiguous', location, 'All candidate spans retained; human resolution required before training or downstream use.')
        else:
            report['evidence_spans'].append({'path': location, 'quote': piece['quote'], **expected['span']})
    report['values_resolved'] = True
    for i, reading in enumerate(document['readings']):
        study = reading['study']
        for parts, fact in facts(study):
            path = pointer(('readings', i, 'study') + parts)
            value, status = fact['value'], fact['status']
            if status == 'not_stated':
                continue
            if status == 'implied':
                review('interpretation', path, 'Supported interpretation still requires semantic review.')
            numeric = (isinstance(value, (int, float)) and not isinstance(value, bool)) or (value is None and fact_kind(parts) in ('integer', 'number'))
            if numeric and all(e['resolution'] == 'resolved' for e in fact['evidence']) and not arithmetic.is_proportion(study, parts):
                ev = raw_evidence(text, fact['evidence'])
                if not candidates(document, study, parts, fact) and any('percent_to_proportion' in c['operations'] for c in arithmetic.candidates(text, ev, proportion=True)):
                    error('number_not_supported', path, 'Percentage evidence cannot supply a count or other non-proportion quantity.')
            if value is None:
                report['values_resolved'] = False
                # Only numeric/boolean fact shapes allow a pending value. Booleans
                # require a value; numeric inference may legitimately be pending.
                kind = fact_kind(parts)
                if kind == 'boolean':
                    error('value_required', path, 'Boolean facts require v; evidence does not mechanically imply a boolean.')
                elif all(e['resolution'] == 'resolved' for e in fact['evidence']) and chosen(document, study, parts, fact):
                    error('number_unnecessarily_unresolved', path, 'Unique resolved arithmetic must be expanded deterministically.')
                else:
                    review('value_unresolved', path, 'Numeric value has not been derived; do not insert a default or train on this record.')
                continue
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            if not math.isfinite(value):
                error('nonfinite_number', path, 'Number must be finite.')
                continue
            resolved = all(e['resolution'] == 'resolved' for e in fact['evidence'])
            options = candidates(document, study, parts, fact, all_candidates=not resolved)
            matches = [c for c in options if c['value'] == Decimal(str(value))]
            if options and not matches:
                error('number_not_supported', path, 'Value contradicts every supported arithmetic candidate in its own evidence.')
            elif resolved and not options:
                evidence = raw_evidence(text, fact['evidence'])
                if status == 'explicit' and not arithmetic.has_numeric_expression(text, evidence):
                    error('number_without_evidence', path, 'Explicit numbers need numeric expressions in their own evidence.')
                else:
                    review('number_not_verified', path, 'Unsupported arithmetic or implied quantity requires review; arithmetic v2 is unchanged.')
            elif resolved and len(matches) > 1:
                review('number_ambiguous', path, 'More than one numeric expression supports this value; cite the intended expression.')
    # Evidence errors never prevent independent relationship/missing diagnostics.
    check_structure(document, error, review)
    report['structural_checks_complete'] = True
    if sorted(document['normalizations'], key=lambda n: n['path']) != sorted(normalizations(document), key=lambda n: n['path']):
        error('normalization_provenance', '/normalizations', 'Normalization ledger must exactly match resolved evidence and arithmetic v2; unresolved evidence cannot produce a record.')
    report['valid'] = not report['errors']
    report['review_required'] = bool(report['review'])
    report['canonical_pass'] = report['valid'] and report['evidence_resolved'] and report['values_resolved']
    # This program has no human sign-off input and cannot certify semantic truth.
    report['training_eligible'] = False
    return report


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('files', nargs='+', type=Path)
    p.add_argument('--strict', action='store_true')
    a = p.parse_args(argv)
    code = 0
    for path in a.files:
        try:
            report = validate(read_json(path))
        except (OSError, ValueError) as exc:
            report = {'valid': False, 'canonical_pass': False, 'errors': [{'code': 'input', 'message': str(exc)}]}
        print(json.dumps({'file': str(path), **report}, ensure_ascii=False, allow_nan=False))
        if not report['valid']:
            code = 2
        elif code != 2 and (not report['canonical_pass'] or (a.strict and report['review_required'])):
            code = 3
    return code


if __name__ == '__main__':
    raise SystemExit(main())
