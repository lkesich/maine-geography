"""Correctness, invariant, and fragility tests for `mainegeo.elections`.

Conventions
-----------
* Every test asserts the behaviour we *want*, not the behaviour we have.
* Known pre-existing bugs are marked ``xfail(strict=True)`` with a reason. When a fix
  lands the test XPASSes, which fails the run, so the marker gets removed.
* Regressions introduced by the uncommitted working-tree changes (relative to
  HEAD 66632e1) are deliberately *not* marked xfail, so they fail loudly.

Run ``pytest tests/test_elections_fragility.py -rxX`` to see the bug inventory.
"""
import csv
import math
import re
from collections import Counter
from functools import lru_cache
from pathlib import Path

import pytest

from mainegeo.elections import ReportingUnit, UnspecifiedGroup
from mainegeo.entities import TownType

SAMPLE = Path(__file__).parent / 'data' / 'sample_reporting_units.csv'
ORGANIZED = {TownType.TOWN, TownType.CITY, TownType.PLANTATION, TownType.RESERVATION}


@lru_cache(maxsize=None)
def parse(raw: str, county: str) -> ReportingUnit:
    return ReportingUnit.from_strings(raw, county)


def _sample_units():
    with open(SAMPLE) as f:
        return sorted({(r['reporting_unit'], r['county']) for r in csv.DictReader(f)})


SAMPLE_UNITS = _sample_units()


def _xfail_known(units, known: dict):
    """Parametrize over sample units, attaching strict xfail marks to known bugs."""
    return [
        pytest.param(raw, county, id=f'{county}|{raw}',
                     marks=pytest.mark.xfail(strict=True, reason=known[(raw, county)]))
        if (raw, county) in known
        else pytest.param(raw, county, id=f'{county}|{raw}')
        for raw, county in units
    ]


def _words(s: str) -> set:
    return {w for w in re.findall(r'[A-Z]+', (s or '').upper()) if len(w) >= 3}


# --------------------------------------------------------------------------------------
# 1. Invariants over every distinct unit in the 2014-2026 sample
# --------------------------------------------------------------------------------------

KNOWN_UNMATCHED = {
    ('Millinocket/PEN and PIS Twps', 'PEN'):
        'Multi-county "X and Y Twps": first county token becomes NamedTownship("PEN")',
    ('Greenville/PIS and SOM Twps', 'PIS'):
        'Multi-county "X and Y Twps": first county token becomes NamedTownship("PIS")',
    ('Stacyville/ARO and PEN Twps', 'PEN'):
        'Multi-county "X and Y Twps": first county token becomes NamedTownship("ARO")',
    # NOT xfail: 'TAUNTON & RAYNHAM ACADEMY GRANT' and 'Taunton and Raynham Academy Grant'
    # matched at HEAD; the new " AND " delimiter splits them (working-tree regression).
}

KNOWN_DUPLICATES = {
    ('GRINDSTONE TWP/ HERSEYTOWN TWP/ SOLDIERTOWN TWP/ T2 R7 WELS', 'PEN'):
        'Dedup is on raw token names, not matched geocode: Soldiertown listed twice',
    ('Penobscot Nation Voting District, PENOBSCOT NATION / ARGYLE TWP', 'PEN'):
        'Dedup is on raw token names, not matched geocode: Penobscot Nation listed twice',
    ('Springfield/Kingman/Prentiss, SPRINGFIELD/ KINGMAN TWP / PRENTISS TWP', 'PEN'):
        'Dedup is on raw token names, not matched geocode: Kingman and Prentiss listed twice',
}


@pytest.mark.parametrize('raw,county', _xfail_known(SAMPLE_UNITS, KNOWN_UNMATCHED))
def test_sample_unit_is_matched(raw, county):
    assert parse(raw, county).is_matched, parse(raw, county).formatted_string


@pytest.mark.parametrize('raw,county', _xfail_known(SAMPLE_UNITS, KNOWN_DUPLICATES))
def test_sample_unit_has_no_duplicate_towns(raw, county):
    unit = parse(raw, county)
    geocodes = [t.matched_geocode for t in unit.reporting_towns
                if not isinstance(t, UnspecifiedGroup) and t.is_matched]
    dupes = [g for g, n in Counter(geocodes).items() if n > 1]
    assert not dupes, unit.formatted_string


@pytest.mark.parametrize('raw,county', SAMPLE_UNITS, ids=[f'{c}|{r}' for r, c in SAMPLE_UNITS])
def test_sample_matched_tokens_are_fully_explained(raw, county):
    """Every word in a matched token must be accounted for by the town it matched.

    Guards against the code-only fallback in TownDatabase.match silently discarding
    the rest of a token (e.g. 'STEUBEN T7 SD' -> 'T7 SD BPP').
    """
    unit = parse(raw, county)
    for town in [*unit.reporting_towns, *unit.registration_towns]:
        if isinstance(town, UnspecifiedGroup) or not town.is_matched:
            continue
        known = _words(town.matched_town.name)
        for alias in town.matched_town.aliases:
            known |= _words(alias)
        assert not (_words(town.name) - known), f'{town.name!r} -> {town.consensus_name!r}'


@pytest.mark.parametrize('raw,county', SAMPLE_UNITS, ids=[f'{c}|{r}' for r, c in SAMPLE_UNITS])
def test_sample_registration_towns_are_organized(raw, county):
    """Unorganized townships have no clerk, so they can never be registration towns."""
    unit = parse(raw, county)
    for town in unit.registration_towns:
        if town.is_matched:
            assert town.matched_town.town_type in ORGANIZED, town.consensus_name


# --------------------------------------------------------------------------------------
# 2. Regressions introduced by the uncommitted working-tree changes (left failing)
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize('raw,county,expected', [
    ('King & Bartlett Twp', 'SOM', 'King & Bartlett Twp'),
    ('KING AND BARTLETT TWP', 'SOM', 'King & Bartlett Twp'),
    ('Jackman/King & Bartlett Twp', 'SOM', 'Jackman, King & Bartlett Twp'),
    ('Taunton and Raynham Academy Grant', 'SOM', 'Taunton & Raynham Academy Grant'),
    ('TA R8 AND R9 WELS', 'PEN', 'Long A Twp'),
])
def test_and_delimiter_does_not_split_canonical_names(raw, county, expected):
    """' AND ' was added to NONSTANDARD_DELIMITERS, but _sanitize first rewrites valid
    ampersands to 'AND', so canonical names containing '&' are now split in two."""
    assert parse(raw, county).formatted_string == expected


@pytest.mark.parametrize('raw', [
    'Millinocket PEN PIS Twps',
    'Millinocket Penobscot Piscataquis Twps',
])
def test_two_county_group_keeps_both_counties(raw):
    """MULTI_COUNTY_PATTERN now repeats the named group `cty` with {1,2}; Python keeps only
    the last repetition, so the first county is silently dropped (was unmatched at HEAD)."""
    unit = parse(raw, 'PEN')
    assert not unit.is_matched or unit.reporting_town_names == [
        'Unspecified Penobscot County Twps', 'Unspecified Piscataquis County Twps'
    ], unit.formatted_string


# --------------------------------------------------------------------------------------
# 3. Pre-existing fragility: plausible future inputs that are parsed wrongly
#
# `assert_not_silently_wrong` accepts either the correct answer OR a loud failure
# (an exception, or is_matched == False). It only fails on *silent* wrong answers.
# --------------------------------------------------------------------------------------

def assert_not_silently_wrong(raw, county, formatted, registration=None):
    try:
        unit = ReportingUnit.from_strings(raw, county)
        ok = unit.formatted_string == formatted and (
            registration is None or unit.registration_town_names == registration)
        if unit.is_matched and not ok:
            pytest.fail(f'silently wrong: {unit.formatted_string!r} '
                        f'(registration={unit.registration_town_names!r}); expected {formatted!r}')
    except (ValueError, LookupError):
        pass  # an explicit, descriptive failure is acceptable


def xfail(reason):
    return pytest.mark.xfail(strict=True, reason=reason)


@xfail('Code-only fallback in matching discards every non-code word in the token')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Steuben T7 SD', 'WAS', 'Steuben, T7 SD BPP'),
    ('Castle Hill T11 R4 WELS', 'ARO', 'Castle Hill, T11 R4 WELS'),
    ('Franklin T9 SD/T10 SD', 'HAN', 'Franklin, T9 SD BPP, T10 SD BPP'),
    ('Mount Chase T5 R7 Twp', 'PEN', 'T5 R7 WELS [Mount Chase]'),
])
def test_missing_delimiter_before_township_code(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('Only "--" marks a registration town; single hyphen / en / em dash are dropped or '
       'ignored, then the code-only fallback hides the leftover town name')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Mount Chase - T5 R7 Twp', 'PEN', 'T5 R7 WELS [Mount Chase]'),
    ('Mount Chase – T5 R7 Twp', 'PEN', 'T5 R7 WELS [Mount Chase]'),   # en dash
    ('Mount Chase — T5 R7 Twp', 'PEN', 'T5 R7 WELS [Mount Chase]'),   # em dash
    ('Ashland — T12/R13, T9/R8', 'ARO', 'T12 R13 WELS [Ashland], T9 R8 WELS [Ashland]'),
    ('T5 R7 Twp -- Mount Chase', 'PEN', 'T5 R7 WELS [Mount Chase]'),
])
def test_dash_variants_for_registration_town(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('Square brackets are dropped by _sanitize, so formatted_string output does not re-parse')
def test_formatted_output_reparses():
    assert_not_silently_wrong('T7 SD BPP [Steuben]', 'WAS', 'T7 SD BPP [Steuben]')


@xfail('Any parenthetical that is not a code or county abbreviation is assumed to be a '
       'registration town, even when it names an unorganized township')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Caribou (Connor Twp)', 'ARO', 'Caribou, Connor Twp'),
    ('Dennysville (Edmunds Twp)', 'WAS', 'Dennysville, Edmunds Twp'),
    ('Strong (+ Freeman Twp)', 'FRA', 'Strong, Freeman Twp'),
    ('Sherman (Benedicta & Silver Ridge Twp)', 'ARO', 'Sherman, Benedicta Twp, Silver Ridge Twp'),
])
def test_parenthetical_township_is_not_a_registration_town(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('Named alias in parentheses after a code is treated as a registration town')
@pytest.mark.parametrize('raw,county,formatted', [
    ('T7 R3 NBPP (Prentiss Twp)', 'PEN', 'Prentiss Twp T7 R3 NBPP'),
    ('T17 R5 (Cross Lake Twp)', 'ARO', 'Cross Lake Twp'),
])
def test_parenthetical_named_alias(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted, registration=[])


@xfail('A lone token containing TWPS is always treated as an unspecified group, so a '
       'pluralised named township becomes "Unspecified Twps [<that township>]"')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Molunkus Twps', 'PEN', 'Molunkus Twp'),
    ('Wyman Twps', 'FRA', 'Wyman Twp'),
    ('Prentiss Twps', 'PEN', 'Prentiss Twp T7 R3 NBPP'),
])
def test_plural_named_township_is_not_a_group(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('Only three-letter county codes are recognised; 10 of 16 county names are also '
       'town names, so "(Hancock)" becomes a registration town')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Burlington/T3 ND (Hancock)', 'PEN', 'Burlington, T3 ND BPP'),
    ('Steuben/T7 SD/T10 SD (Hancock)', 'WAS', 'Steuben, T7 SD BPP, T10 SD BPP'),
])
def test_spelled_out_county_is_not_a_registration_town(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('strip_county_code discards the (CTY) hint; matching then uses the unit county, '
       'and bare codes like T2 R9 / T3 R9 exist in both PEN and PIS')
@pytest.mark.parametrize('raw,county,formatted', [
    ('Millinocket/T2 R9 (PIS)', 'PEN', 'Millinocket, T2 R9 WELS'),
    ('Medway/T3 R9 (PIS)', 'PEN', 'Medway, Mount Katahdin Twp'),
])
def test_county_hint_is_used_for_matching(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('"&" inside a combined-range code splits it, and both halves match the same township')
def test_combined_range_township_not_duplicated():
    assert_not_silently_wrong('T20 R11 & R12 WELS', 'ARO', 'Big Twenty Twp')


@xfail('Unbalanced parenthesis: registration towns become reporting towns and the first '
       'one is swallowed by the code-only fallback')
def test_unbalanced_parenthesis():
    assert_not_silently_wrong('T10 SD Twp (Cherryfield, Franklin & Milbridge', 'WAS',
                              'T10 SD BPP [Cherryfield, Franklin, Milbridge]')


@xfail('A parenthetical containing a township code is discarded wholesale, so a registration '
       'town that shares the parenthetical becomes a reporting town')
def test_alias_and_registration_town_in_same_parenthetical():
    assert_not_silently_wrong('Ebeemee Twp (T5 R9 NWP, Brownville)', 'PIS',
                              'Ebeemee Twp [Brownville]')


@xfail('Unknown/lowercase county code yields County(name=None) -> "Unspecified None County Twps"')
@pytest.mark.parametrize('county', ['', 'pen', 'Penobscot'])
def test_invalid_county_code_is_rejected(county):
    assert_not_silently_wrong('Millinocket/Twps', county,
                              'Millinocket, Unspecified Penobscot County Twps [Millinocket]')


# --------------------------------------------------------------------------------------
# 4. Pre-existing loud failures (wrong, but at least visible)
# --------------------------------------------------------------------------------------

@xfail('Registration substring is reused as an unescaped regex: "(VAN BUREN)" is a capture '
       'group that deletes every VAN BUREN in the string, leaving "COVE TWP"')
def test_registration_town_that_prefixes_reporting_town():
    assert parse('Van Buren Cove Twp (Van Buren)', 'ARO').formatted_string == \
        'Van Buren Cove Twp [Van Buren]'


@xfail('NOT_REPORTING lookahead (?!AND|&) has no word boundary, so "(ANDOVER)" is ignored')
def test_registration_town_starting_with_and():
    assert parse('Andover North Surplus Twp (Andover)', 'OXF').formatted_string == \
        'Andover North Surplus Twp [Andover]'


@xfail('PRECEDES_DASH ^[^-]+-- cannot cross the hyphen in a hyphenated registration town')
def test_hyphenated_registration_town_with_double_dash():
    assert parse('Dover-Foxcroft -- Orneville Twp', 'PIS').formatted_string == \
        'Orneville Twp [Dover-Foxcroft]'


@xfail('has_unspecified_group only fires when there are 1-2 tokens, so "/Twps" after two '
       'specified towns becomes NamedTownship("TWP")')
def test_group_alongside_two_specified_towns():
    assert parse('Medway/Molunkus Twp/Twps', 'PEN').formatted_string == \
        'Medway, Molunkus Twp, Unspecified Twps [Medway]'


@xfail('"Twps" alone yields "UNSPECIFIED TWPS", FORMATTED_GROUP_PATTERN does not match, and '
       'UnspecifiedGroup dereferences None (AttributeError)')
@pytest.mark.parametrize('raw', ['TWPS', 'Townships'])
def test_bare_group_does_not_crash_internally(raw):
    try:
        parse(raw, 'PEN').to_dict()
    except (ValueError, LookupError):
        pass


@xfail('clean_codes uses matched substrings as regex patterns; "T5 R9 (NWP" is unbalanced')
def test_parenthesised_region_does_not_crash():
    try:
        ReportingUnit.from_strings('T5 R9 (NWP)', 'PIS').formatted_string
    except (ValueError, LookupError):
        pass


@xfail('ResultString.exists calls len() on NaN, which is what pandas yields for blank cells')
def test_nan_input_does_not_crash():
    unit = ReportingUnit.from_strings(math.nan, 'PEN')
    assert unit.formatted_string in ('', None)


@xfail('has_unspecified_group does not guard on result_string.exists')
def test_empty_input_has_no_group():
    assert ReportingUnit.from_strings('', 'PEN').has_unspecified_group is False
