"""Local NCEI county hail counts for the supplied seasonal regression; no retrieval."""
from bisect import bisect_right
from collections import Counter
import csv
from datetime import datetime
import hashlib
import math
from pathlib import Path
import re

METADATA = 'https://www.ncei.noaa.gov/pub/data/swdi/stormevents/csvfiles/Storm-Data-Bulk-csv-Format.pdf'
BINS = ['lt_0_5_in', '0_5_to_lt_1_in', '1_to_lt_1_5_in', '1_5_to_lt_2_in', 'ge_2_in']


def diameter_bin(value):
    size = float(value)
    if not math.isfinite(size) or size <= 0:
        raise ValueError('Missing or invalid positive hail diameter')
    return BINS[bisect_right([.5, 1., 1.5, 2.], size)]


def parse_date(value):
    for fmt in ('%m/%d/%Y %H:%M', '%m/%d/%Y %H:%M:%S'):
        try:
            return datetime.strptime(value, fmt)
        except ValueError:
            pass
    raise ValueError('Invalid NCEI local event date')


def prepare(files, geoid, year):
    """One EVENT_ID per county; CZ_TYPE=C and concatenated state/county FIPS.

    Coverage means the annual *reported-record* inventory, never complete detection
    of physical hail. Missing sizes/IDs/dates or conflicting versions withhold loss.
    """
    counts = dict.fromkeys(BINS, 0)
    issues, audit, manifests, identities = [], [], [], {}
    months = set()
    required = {'EVENT_TYPE', 'EVENT_ID', 'STATE_FIPS', 'CZ_TYPE', 'CZ_FIPS', 'YEAR',
                'BEGIN_YEARMONTH', 'BEGIN_DATE_TIME', 'MAGNITUDE'}
    if not re.fullmatch(r'\d{5}', str(geoid)):
        issues.append('A five-digit county GEOID is required')
    for evidence in files:
        path = Path(evidence['path'])
        manifest = {'path': str(path), 'sha256': None, 'selected_county_records': 0}
        manifests.append(manifest)
        try:
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            manifest['sha256'] = digest
            if not evidence.get('sha256') or digest != evidence['sha256']:
                raise ValueError('Local report hash does not match Agent 1 evidence')
            if not re.search(rf'StormEvents_details.*_d{year}_', path.name):
                raise ValueError('Require an explicit annual NCEI details file for the crop year')
            with path.open(encoding='utf-8-sig', newline='') as stream:
                reader = csv.DictReader(stream)
                if not required.issubset(reader.fieldnames or []):
                    raise ValueError('NCEI event details fields are missing')
                for line, record in enumerate(reader, 2):
                    if record['YEAR'] != str(year):
                        continue
                    ym = record['BEGIN_YEARMONTH']
                    if re.fullmatch(rf'{year}\d{{2}}', ym):
                        months.add(int(ym[-2:]))
                    if record['EVENT_TYPE'].strip().upper() != 'HAIL':
                        continue
                    county = record['STATE_FIPS'].zfill(2) + record['CZ_FIPS'].zfill(3)
                    if county != str(geoid):
                        continue
                    if record['CZ_TYPE'] != 'C':
                        issues.append(f'{path.name}:{line}: hail county assignment is not CZ_TYPE=C')
                        continue
                    manifest['selected_county_records'] += 1
                    row = {'source': str(path), 'csv_row': line, 'event_id': record['EVENT_ID'],
                           'county_geoid': geoid, 'local_begin_date_time': record['BEGIN_DATE_TIME'],
                           'diameter_in': record['MAGNITUDE'], 'category': '', 'included': False,
                           'reason': ''}
                    audit.append(row)
                    try:
                        dt = parse_date(record['BEGIN_DATE_TIME'])
                        if dt.year != year:
                            raise ValueError('Event date conflicts with YEAR field')
                        if not 4 <= dt.month <= 9:
                            row['reason'] = 'outside_April_September_model_window'
                            continue
                        if ym != dt.strftime('%Y%m'):
                            raise ValueError('Event date conflicts with BEGIN_YEARMONTH')
                        if not record['EVENT_ID'].strip():
                            raise ValueError('EVENT_ID missing; cannot count independent reported events')
                        category = diameter_bin(record['MAGNITUDE'])
                        identity = (str(geoid), record['EVENT_ID'])
                        signature = (dt.isoformat(), float(record['MAGNITUDE']))
                        if identity in identities:
                            if identities[identity] != signature:
                                raise ValueError('Conflicting records for the same county EVENT_ID')
                            row.update(category=category, reason='duplicate_EVENT_ID_not_counted_twice')
                            continue
                        identities[identity] = signature
                        counts[category] += 1
                        row.update(category=category, included=True, reason='counted_reported_event')
                    except (ValueError, TypeError) as exc:
                        row['reason'] = str(exc)
                        issues.append(f'{path.name}:{line}: {exc}')
        except (OSError, ValueError, csv.Error) as exc:
            issues.append(str(exc))
    absent_months = sorted(set(range(4, 10)) - months)
    if not files:
        issues.append('No explicit local report files in Agent 1 handoff')
    if absent_months:
        issues.append('Annual report inventory lacks month evidence for: ' + ','.join(map(str, absent_months)))
    return {'status': 'ready_reported_event_inventory' if not issues else 'incomplete_report_inputs',
            'county_geoid': geoid, 'crop_year': year, 'counts': counts,
            'total_included_events': sum(counts.values()), 'audit_rows': audit, 'files': manifests,
            'issues': issues, 'inventory_months': sorted(months), 'metadata_url': METADATA,
            'diameter_units_evidence': 'NCEI bulk format: MAGNITUDE for hail is inches to the hundredth; MAGNITUDE_TYPE wind codes are not hail units.',
            'count_rule': 'Unique EVENT_ID within official county assignment; not episode count, event-day count, MESH pixels or crop acres.',
            'county_rule': 'CZ_TYPE=C; STATE_FIPS padded to 2 + CZ_FIPS padded to 3. Distinct from point-in-AOI screening used to select MESH clips.',
            'coverage_basis': 'Parsed annual NCEI reported-record inventory with all April-September months evidenced nationally. Counts describe reported hail; they do not establish absence of unreported physical hail.'}
