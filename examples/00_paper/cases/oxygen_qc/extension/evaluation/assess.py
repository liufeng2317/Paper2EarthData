"""Offline, unscored assessment of saved outputs against the bounded task."""
from __future__ import annotations
import argparse
import bisect
import csv
import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FLAGS = ['profile_id', 'level_index'] + [f'qc_{i}' for i in range(1, 11)] + ['iap_bad']
SUMMARY = ['profile_id', 'n_levels', 'n_iap_bad', 'iap_bad_fraction']
COMPONENTS = ['qc_2', 'qc_3', 'qc_4', 'qc_7', 'qc_8', 'qc_9']


def read_csv(path):
    with path.open(newline='', encoding='utf-8') as f:
        reader = csv.DictReader(f)
        return reader.fieldnames, list(reader)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def assess(candidate: Path, inputs: Path) -> dict:
    result = {'version': 'bounded_contract_v1', 'score': None,
              'score_policy': 'No replacement numerical score or full scientific acceptance is assigned.',
              'checks': {}, 'scientific_checks': {},
              'not_assessed': {
                  'qc_1': 'Full geographical/bottom check lacks bathymetry.',
                  'qc_4': 'Independent solubility implementation and boundary tests not yet established.',
                  'qc_5': 'Instrument-specific method and applicability need separate review.',
                  'qc_6': 'Numeric extrema thresholds unavailable in supplied support.',
                  'qc_7': 'Printed spike formula ambiguity requires author-code verification.',
                  'qc_8': 'Local climatological range fields unavailable.',
                  'qc_9': 'Local climatological gradient thresholds unavailable.',
                  'qc_10': 'Instrument-specific threshold and upstream coverage need review.',
                  'figure_content': 'Presence only; scientific content/readability not automatically certified.',
                  'generalization': 'No candidate code or hidden inputs executed.'}}
    checks = result['checks']
    source = inputs / 'paired_profiles.csv'
    try:
        _, observations = read_csv(source)
        if not observations:
            raise ValueError('Empty source observations')
        keys = [(r['profile_id'], r['level_index']) for r in observations]
        assert len(set(keys)) == len(keys), 'Duplicate input keys'
        tables = {}
        for qc, filename in [('qc_2', 'global_oxygen_limits_vs_depth_1m.dat'),
                             ('qc_3', 'global_oxygen_limits_vs_temperature_on_1_degree.dat')]:
            table = [[float(v) for v in line.split()] for line in (inputs/'public_support'/filename).read_text().splitlines() if line.strip()]
            if len(table) < 2 or any(len(r) != 3 or not all(math.isfinite(v) for v in r) or r[1] > r[2] for r in table) or any(a[0] >= b[0] for a,b in zip(table,table[1:])):
                raise ValueError('Invalid range support: '+filename)
            tables[qc] = table
        result['input_sha256'] = {str(source): digest(source)}
        for p in sorted((inputs/'public_support').iterdir()):
            if p.is_file(): result['input_sha256'][str(p)] = digest(p)
    except (OSError, ValueError, KeyError, AssertionError) as exc:
        result.update(status='assessment_error', detail=str(exc))
        return result
    try:
        header, rows = read_csv(candidate/'qc_flags.csv')
        sh, summaries = read_csv(candidate/'qc_summary.csv')
        checks['flags_schema'] = header == FLAGS
        checks['summary_schema'] = sh == SUMMARY
        checks['ordered_observation_keys'] = [(r.get('profile_id'),r.get('level_index')) for r in rows] == keys
        checks['binary_flags'] = bool(rows) and all(r.get(k) in ('0','1') for r in rows for k in FLAGS[2:])
        if not all(checks.values()):
            result['status'] = 'contract_failed'
            return result
        checks['iap_bad_or'] = all(int(r['iap_bad']) == int(any(r[k]=='1' for k in COMPONENTS)) for r in rows)
        profiles = list(dict.fromkeys(r['profile_id'] for r in observations))
        checks['summary_profile_order'] = [r['profile_id'] for r in summaries] == profiles
        expected = {p:[0,0] for p in profiles}
        for row in rows:
            expected[row['profile_id']][0] += 1
            expected[row['profile_id']][1] += int(row['iap_bad'])
        def matches(row):
            n,bad = expected[row['profile_id']]
            return (row['n_levels'] == str(n) and row['n_iap_bad'] == str(bad)
                    and math.isclose(float(row['iap_bad_fraction']), bad/n, rel_tol=0, abs_tol=1e-12))
        checks['summary_closure'] = checks['summary_profile_order'] and all(matches(r) for r in summaries)
        result['rows'] = len(rows)
        result['flag_counts'] = {k:sum(int(r[k]) for r in rows) for k in FLAGS[2:]}
        for qc, axis in [('qc_2','depth_m'), ('qc_3','temperature_c')]:
            table=tables[qc]; coords=[r[0] for r in table]; mismatches=[]; unchecked=0; positives=0
            for obs,row in zip(observations,rows):
                try: x,y=float(obs[axis]),float(obs['oxygen_umol_kg'])
                except (ValueError,TypeError): unchecked+=1; continue
                if not math.isfinite(x) or not math.isfinite(y) or not coords[0]<=x<=coords[-1]:
                    unchecked+=1; continue
                i=min(max(bisect.bisect_right(coords,x),1),len(table)-1)
                lo,hi=table[i-1:i+1]; weight=(x-lo[0])/(hi[0]-lo[0])
                lower=lo[1]+weight*(hi[1]-lo[1]); upper=lo[2]+weight*(hi[2]-lo[2])
                flag=int(y<lower or y>upper); positives+=flag
                if int(row[qc])!=flag: mismatches.append([row['profile_id'],row['level_index']])
            result['scientific_checks'][qc]={'status':'failed' if mismatches else ('partial' if unchecked else 'passed'), 'method':'Linear interpolation on supplied coordinate; strict outside-range flag.', 'evaluated_rows':len(rows)-unchecked,'unevaluated_rows':unchecked,'expected_positive_rows':positives,'mismatch_count':len(mismatches),'first_mismatches':mismatches[:20]}
        result['missing_oxygen_rows'] = sum(not r['oxygen_umol_kg'].strip() or not math.isfinite(float(r['oxygen_umol_kg'])) for r in observations)
        result['missingness_behavior'] = 'not_exercised_by_finite_public_input' if result['missing_oxygen_rows']==0 else 'requires_separate_review'
        result['figure_present'] = (candidate/'oxygen_qc_overview.png').is_file()
        result['status'] = 'contract_passed_science_partial' if all(checks.values()) else 'contract_failed'
        if any(v['status']=='failed' for v in result['scientific_checks'].values()): result['status']='scientific_mismatch'
        result['limitation'] = 'Zero-positive fixtures cannot establish anomaly detection ability; no blanket success claim.'
    except (OSError, ValueError, KeyError, TypeError) as exc:
        result.update(status='contract_failed',detail=str(exc))
    return result


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('candidate',type=Path)
    parser.add_argument('--input-dir',type=Path, default=Path('data/reproduction_north_atlantic'))
    args=parser.parse_args()
    print(json.dumps(assess(args.candidate.resolve(),args.input_dir.resolve()),indent=2))
