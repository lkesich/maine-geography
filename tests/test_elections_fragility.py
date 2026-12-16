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
    # NOT xfail: 'TAUNTON & RAYNHAM ACADEMY GRANT' and 'Taunton and Raynham Academy Grant'
    # matched at HEAD; the new " AND " delimiter splits them (working-tree regression).
}

@pytest.mark.parametrize('raw,county', _xfail_known(SAMPLE_UNITS, KNOWN_UNMATCHED))
def test_sample_unit_is_matched(raw, county):
    assert parse(raw, county).is_matched, parse(raw, county).formatted_string


@pytest.mark.parametrize('raw,county', SAMPLE_UNITS, ids=[f'{c}|{r}' for r, c in SAMPLE_UNITS])
def test_sample_unit_has_no_duplicate_towns(raw, county):
    """Fragments that match the same town must be listed once (e.g. 'SOLDIERTOWN TWP' and
    'T2 R7 WELS' are the same township)."""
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


@pytest.mark.parametrize('raw,county,formatted', [
    ('Caribou (Connor Twp)', 'ARO', 'Caribou, Connor Twp'),
    ('Dennysville (Edmunds Twp)', 'WAS', 'Dennysville, Edmunds Twp'),
    ('Strong (+ Freeman Twp)', 'FRA', 'Strong, Freeman Twp'),
    ('Sherman (Benedicta & Silver Ridge Twp)', 'ARO', 'Sherman, Benedicta Twp, Silver Ridge Twp'),
])
def test_parenthetical_township_is_not_a_registration_town(raw, county, formatted):
    """Any parenthetical that is not a code or county abbreviation is assumed to be a
    registration town. When it names an unorganized township, the unit must not be
    silently matched (currently unmatched, via the organized-registration-town guard)."""
    assert_not_silently_wrong(raw, county, formatted)


@pytest.mark.parametrize('raw,county,formatted', [
    ('T7 R3 NBPP (Prentiss Twp)', 'PEN', 'Prentiss Twp T7 R3 NBPP'),
    ('T17 R5 (Cross Lake Twp)', 'ARO', 'Cross Lake Twp'),
])
def test_parenthetical_named_alias(raw, county, formatted):
    """A named alias in parentheses after a code is read as a registration town; the unit
    must not be silently matched (currently unmatched, via the organized-registration-town
    guard)."""
    assert_not_silently_wrong(raw, county, formatted, registration=[])


@pytest.mark.parametrize('raw,county,formatted', [
    ('Molunkus Twps', 'PEN', 'Molunkus Twp'),
    ('Wyman Twps', 'FRA', 'Wyman Twp'),
    ('Prentiss Twps', 'PEN', 'Prentiss Twp T7 R3 NBPP'),
])
def test_plural_named_township_is_not_a_group(raw, county, formatted):
    """A lone token containing TWPS is treated as an unspecified group hosted by that
    township; the unit must not be silently matched (currently unmatched, via the
    organized-registration-town guard)."""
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


def test_combined_range_township_not_duplicated():
    """An "&" inside a combined-range code splits it, and both halves match the same
    township; the township must be listed once."""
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

def test_registration_town_that_prefixes_reporting_town():
    """The registration substring must be removed literally: as an unescaped regex,
    "(VAN BUREN)" was a capture group that deleted every VAN BUREN, leaving "COVE TWP"."""
    assert parse('Van Buren Cove Twp (Van Buren)', 'ARO').formatted_string == \
        'Van Buren Cove Twp [Van Buren]'


def test_registration_town_starting_with_and():
    """NOT_REPORTING must only skip a parenthetical starting with the word AND, not a town
    such as ANDOVER."""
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


# --------------------------------------------------------------------------------------
# 5. Unspecified groups: multi-county, mixed and two-town units
#
# These run the full pipeline, so they exercise has_unspecified_group as well as
# _name_unspecified_group (doctests that call _name_unspecified_group directly skip it).
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize('raw,county,formatted', [
    ('GREENVILLE, PIS AND SOM TWPS', 'PIS',
     'Greenville, Unspecified Piscataquis County Twps [Greenville], '
     'Unspecified Somerset County Twps [Greenville]'),
    ('GREENVILLE -- PIS AND SOM TWPS', 'PIS',
     'Unspecified Piscataquis County Twps [Greenville], '
     'Unspecified Somerset County Twps [Greenville]'),
    ('GREENVILLE PIS AND SOM TWPS', 'PIS',
     'Unspecified Piscataquis County Twps [Greenville], '
     'Unspecified Somerset County Twps [Greenville]'),
    ('GREENVILLE PISCATAQUIS/SOM TWPS', 'PIS',
     'Unspecified Piscataquis County Twps [Greenville], '
     'Unspecified Somerset County Twps [Greenville]'),
    ('PIS TWPS/SOM TWPS (GREENVILLE)', 'PIS',
     'Unspecified Piscataquis County Twps [Greenville], '
     'Unspecified Somerset County Twps [Greenville]'),
    ('MILLINOCKET PEN TWPS/PIS TWPS', 'PEN',
     'Unspecified Penobscot County Twps [Millinocket], '
     'Unspecified Piscataquis County Twps [Millinocket]'),
    ('MILLINOCKET PENOBSCOT TWPS/PISCATAQUIS TWPS', 'PEN',
     'Unspecified Penobscot County Twps [Millinocket], '
     'Unspecified Piscataquis County Twps [Millinocket]'),
])
def test_multi_county_group_written_once(raw, county, formatted):
    """The registration town and group flag may be written once for several counties,
    with codes or full county names."""
    unit = parse(raw, county)
    assert unit.formatted_string == formatted
    assert unit.is_matched


@pytest.mark.parametrize('raw,county,formatted', [
    ('GREENVILLE/Sapling Twp/PIS TWPS', 'PIS',
     'Greenville, Sapling Twp [Greenville], Unspecified Piscataquis County Twps [Greenville]'),
    ('GREENVILLE/PIS TWPS/Sapling Twp', 'PIS',
     'Greenville, Unspecified Piscataquis County Twps [Greenville], Sapling Twp [Greenville]'),
    ('GREENVILLE/Sapling Twp/Tomhegan Twp/PIS TWPS', 'PIS',
     'Greenville, Sapling Twp [Greenville], Tomhegan Twp [Greenville], '
     'Unspecified Piscataquis County Twps [Greenville]'),
    ('MILLINOCKET/T1 R8 WELS/PEN TWPS', 'PEN',
     'Millinocket, T1 R8 WELS [Millinocket], Unspecified Penobscot County Twps [Millinocket]'),
    ('SAPLING TWP/GREENVILLE PIS TWPS', 'PIS',
     'Sapling Twp [Greenville], Unspecified Piscataquis County Twps [Greenville]'),
])
def test_group_mixed_with_specified_towns(raw, county, formatted):
    """Specified townships can appear before or after a multi-county group."""
    unit = parse(raw, county)
    assert unit.formatted_string == formatted
    assert unit.is_matched


@pytest.mark.parametrize('raw,county,formatted', [
    ('GREENVILLE/Beaver Cove/PIS TWPS', 'PIS',
     'Greenville, Beaver Cove, Unspecified Piscataquis County Twps [Greenville]'),
    ('LOUDS ISLAND TWP (BRISTOL)', 'LIN', 'Lincoln County Island [Bristol]'),
    ('BRISTOL -- LOUDS ISLAND TWP', 'LIN', 'Lincoln County Island [Bristol]'),
])
def test_registration_bracket_only_on_unorganized_towns(raw, county, formatted):
    """Organized towns have their own clerk, so formatted_string must not show them
    registering elsewhere. Unorganized townships and islands keep the bracket."""
    assert parse(raw, county).formatted_string == formatted


@pytest.mark.parametrize('raw,county,formatted', [
    ('MEDWAY TWPS/WOODVILLE TWPS', 'PEN',
     'Unspecified Twps [Medway], Unspecified Twps [Woodville]'),
    ('MILLINOCKET PEN TWPS/MEDWAY TWPS', 'PEN',
     'Unspecified Penobscot County Twps [Millinocket], Unspecified Twps [Medway]'),
])
def test_groups_from_two_registration_towns(raw, county, formatted):
    """A group token that names its own registration town keeps it, instead of taking
    the first town in the unit."""
    unit = parse(raw, county)
    assert unit.formatted_string == formatted
    assert unit.is_matched


@pytest.mark.parametrize('raw,county,formatted', [
    # Registration town is not listed first
    ('Sapling Twp/GREENVILLE/PIS TWPS', 'PIS',
     'Sapling Twp [Greenville], Greenville, Unspecified Piscataquis County Twps [Greenville]'),
    # Lone county code without a multi-county registration town
    ('BLAINE/PEN/SOM TWPS', 'ARO',
     'Blaine, Unspecified Penobscot County Twps [Blaine], Unspecified Somerset County Twps [Blaine]'),
])
def test_unrecognised_group_forms_are_not_guessed(raw, county, formatted):
    assert_not_silently_wrong(raw, county, formatted)


@xfail('Nothing checks that a specified town belongs to the unit county or a group county, '
       'so FRANKLIN (Hancock) is matched in a Piscataquis unit beside a Greenville group')
def test_specified_town_outside_unit_counties_is_not_matched():
    unit = parse('GREENVILLE, FRANKLIN, SOM TWPS', 'PIS')
    assert not unit.is_matched, unit.formatted_string
