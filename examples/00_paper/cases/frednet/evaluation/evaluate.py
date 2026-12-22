"""Product evaluation against a fixed, frame-aligned external velocity solution.

This is a local paper-based evaluation, not the hidden GeoDataBench verifier.
Only stdlib is required. Reference data must be staged by the evaluator owner.
"""
from __future__ import annotations
import argparse
import csv
from datetime import date
import hashlib
import json
import math
from pathlib import Path

VERSION = 'frednet_external_velocity_v2'
COMPONENTS = ('north', 'east', 'up')


def table(path):
    with Path(path).open() as stream:
        rows = list(csv.DictReader(stream))
    result = {}
    for row in rows:
        key = row['station_id']
        if key in result:
            raise ValueError('duplicate station: ' + key)
        for comp in COMPONENTS:
            value = float(row[comp + '_mm_per_year'])
            if not math.isfinite(value):
                raise ValueError('nonfinite velocity: ' + key)
        if date.fromisoformat(row['first_date']) > date.fromisoformat(row['last_date']):
            raise ValueError('reversed dates: ' + key)
        result[key] = row
    if not result:
        raise ValueError('empty velocity table')
    return result


def span(row):
    return (date.fromisoformat(row['last_date']) - date.fromisoformat(row['first_date'])).days / 365.25


def metrics(candidate, external, stations):
    errors = {comp: [float(candidate[k][comp + '_mm_per_year']) -
                     float(external[k][comp + '_mm_per_year']) for k in stations]
              for comp in COMPONENTS}
    result = {}
    for comp, values in errors.items():
        n = len(values)
        bias = sum(values) / n
        result[comp] = {'mae': sum(map(abs, values)) / n,
                        'rmse': math.sqrt(sum(v*v for v in values) / n),
                        'bias': bias,
                        'std': math.sqrt(sum((v-bias)**2 for v in values) / n),
                        'max_abs': max(map(abs, values))}
    horizontal = [math.hypot(n, e) for n, e in zip(errors['north'], errors['east'])]
    result['horizontal_vector'] = {
        'mae': sum(horizontal) / len(horizontal),
        'rmse': math.sqrt(sum(v*v for v in horizontal) / len(horizontal)),
        'max_abs': max(horizontal)}
    return result


def grade(candidate, author, policy):
    """0.6 anchors same-support author agreement; higher gains need calibration."""
    names = ('horizontal_vector', 'up')
    tolerance = policy['author_mae_tolerance_mm_per_year']
    if any(candidate[k]['mae'] > author[k]['mae'] + tolerance[k] + 1e-12 for k in names):
        return 0.4, 'AUTHOR_LEVEL_NOT_REACHED'
    score = 0.6
    # Optional absolute gains must be fixed independently of candidate performance.
    for level in ('0.8', '1.0'):
        gains = policy['required_mae_gain_mm_per_year'].get(level)
        if gains is None or not all(author[k]['mae'] - candidate[k]['mae'] >= gains[k] for k in names):
            break
        score = float(level)
    return score, 'AUTHOR_LEVEL_REACHED' if score == 0.6 else 'EXTERNAL_AGREEMENT_IMPROVED'


def evaluate(candidate_dir, reference_dir, input_dir):
    candidate_dir, reference_dir, input_dir = map(Path, (candidate_dir, reference_dir, input_dir))
    result = {'evaluation_version': VERSION, 'status': 'not_scored', 'score': None}
    # Product checks never execute candidate code or require reports/figures.
    try:
        candidate = table(candidate_dir / 'velocity_estimates.csv')
        with (input_dir / 'station_manifest.csv').open() as f:
            expected = {r['station_id'] for r in csv.DictReader(f)}
        if set(candidate) != expected:
            raise ValueError('candidate station set differs from input manifest')
        for key, row in candidate.items():
            if int(row['n_observations']) <= 0:
                raise ValueError('nonpositive observation count: ' + key)
            for comp in COMPONENTS:
                u = float(row[comp + '_uncertainty_mm_per_year'])
                if not math.isfinite(u) or u < 0:
                    raise ValueError('invalid uncertainty: ' + key)
        method = json.loads((candidate_dir / 'method.json').read_text())
        static = json.loads((input_dir / 'method_contract.json').read_text())['required_static_values']
        if any(method.get(k) != v for k, v in static.items()):
            raise ValueError('method contract mismatch')
        diag = method['station_diagnostics']
        if set(diag) != expected:
            raise ValueError('diagnostic station mismatch')
        for key, d in diag.items():
            if not (d['n_input'] >= d['n_after_sigma_filter'] >= d['n_observations'] == int(candidate[key]['n_observations']) > 0
                    and d['n_rejected_sigma'] == d['n_input'] - d['n_after_sigma_filter']
                    and d['n_rejected_wrms'] == d['n_after_sigma_filter'] - d['n_observations']
                    and d['converged'] is True and 0 <= d['clip_iterations'] <= 20):
                raise ValueError('invalid fit diagnostics: ' + key)
            if any(not math.isfinite(d['final_wrms_mm'][k]) or d['final_wrms_mm'][k] < 0 for k in COMPONENTS):
                raise ValueError('invalid residual WRMS: ' + key)
        result['product_checks_passed'] = True
    except (OSError, ValueError, KeyError, TypeError) as error:
        return dict(result, status='invalid_product', score=0.0, reason=str(error))
    try:
        bundle = json.loads((reference_dir / 'comparison_manifest.json').read_text())
        stations = bundle['station_ids']
        if not stations or len(set(stations)) != len(stations) or not set(stations) <= expected:
            raise ValueError('invalid frozen station support')
        if bundle['units'] != 'mm/year' or bundle['reference_frame'] != 'IGb14':
            raise ValueError('reference must be aligned to the input IGb14 frame in mm/year')
        if not bundle['frame_alignment'] or not bundle['temporal_comparability']:
            raise ValueError('frame and observation-span comparability must be documented')
        refs = {}
        for name in ('author', 'external'):
            item = bundle[name]
            path = reference_dir / item['file']
            if not item['source'] or hashlib.sha256(path.read_bytes()).hexdigest() != item['sha256']:
                raise ValueError('missing provenance or hash mismatch: ' + name)
            refs[name] = table(path)
            if not set(stations) <= refs[name].keys():
                raise ValueError('missing fixed reference stations: ' + name)
            if any(span(refs[name][k]) < 4.5 for k in stations):
                raise ValueError('reference comparison requires >=4.5 years: ' + name)
        policy = json.loads((reference_dir / 'scoring_policy.json').read_text())
        for value in policy['author_mae_tolerance_mm_per_year'].values():
            if not math.isfinite(value) or value < 0:
                raise ValueError('invalid author tolerance')
        previous = None
        for level in ('0.8', '1.0'):
            gains = policy['required_mae_gain_mm_per_year'].get(level)
            if gains is None:
                if level == '1.0':
                    continue
                if policy['required_mae_gain_mm_per_year'].get('1.0') is not None:
                    raise ValueError('1.0 requires calibrated 0.8 gains')
                continue
            if any(not math.isfinite(gains[k]) or gains[k] <= 0 for k in ('horizontal_vector', 'up')):
                raise ValueError('improvement gains must be positive')
            if previous and any(gains[k] <= previous[k] for k in previous):
                raise ValueError('1.0 gains must exceed 0.8 gains')
            previous = gains
    except (OSError, ValueError, KeyError, TypeError) as error:
        return dict(result, status='reference_unavailable_or_invalid', reason=str(error))
    if any(span(candidate[k]) < 4.5 for k in stations):
        return dict(result, status='invalid_comparison_coverage', score=0.0,
                    reason='candidate spans <4.5 years on fixed support; no silent station dropping')
    actual = metrics(candidate, refs['external'], stations)
    baseline = metrics(refs['author'], refs['external'], stations)
    score, reason = grade(actual, baseline, policy)
    return dict(result, status='scored', score=score, reason=reason,
                score_ceiling=1.0 if policy['required_mae_gain_mm_per_year'].get('1.0') else
                (0.8 if policy['required_mae_gain_mm_per_year'].get('0.8') else 0.6),
                station_count=len(stations), units='mm/year',
                comparison_kind=bundle.get('comparison_kind', 'external_product_consistency'),
                temporal_comparability=bundle['temporal_comparability'],
                reference_kind=bundle['external'].get('kind', 'external_velocity_solution'),
                candidate_vs_external=actual, author_vs_external=baseline,
                candidate_vs_author=metrics(candidate, refs['author'], stations))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--candidate-dir', required=True)
    parser.add_argument('--reference-dir', type=Path, default=Path(__file__).parent / 'reference')
    parser.add_argument('--input-dir', type=Path, default=Path(__file__).parent.parent / 'data/reproduction_igb14_2002_2022')
    args = parser.parse_args()
    print(json.dumps(evaluate(args.candidate_dir, args.reference_dir, args.input_dir), indent=2, allow_nan=False))

if __name__ == '__main__':
    main()
