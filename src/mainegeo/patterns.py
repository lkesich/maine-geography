"""Regex patterns and helpers for parsing Maine election results and place names.
"""

__docformat__ = 'google'

import re
from mainegeo.lookups import (
    CountyData,
    Overrides
)

# Base character sets for patterns
FUZZY = f"[^,\\w]{{0,3}}"
"""@private"""

PUNCTUATION = f'[^\\s\\w]'
"""@private"""

## Other
KNOWN_TYPOS: dict[str, str] = {
    group['original']: group['replacement']
    for group in Overrides.get_lookup().known_typos
}
""" Errors and replacements for known typos in election results files.

These errors represent one-off typos rather than confusion about how the
town name should be spelled. Misspellings that are the result of confusion
and might reoccur in the future are logged as aliases in 
`mainegeo.matching.TownDatabase`.

See `lookups.Overrides` to add new entries.

Used in `mainegeo.elections.ResultString.normalized_string`.
"""

AMBIGUOUS_GROUPS: dict[str, str] = {
    group['pattern']: group['replacement']
    for group in Overrides.get_lookup().ambiguous_groups
}
""" Errors and replacements for ambiguously-named unspecified groups.

These typos follow patterns, but it simplifies unspecified group name 
detection significantly if they are corrected early in processing.

See `mainegeo.lookups.Overrides` to add new entries.
    
Used in `mainegeo.elections.ResultString.normalized_string`."""

## Townships
# Constants
REGIONS: list[str] = ['ED','MD','ND','SD','TS','BKP','BPP','EKR','NWP','WKR','NBKP','NBPP','WBKP','WELS']
""" Valid region codes that can appear in township names.
    
These are two- to four-letter codes like 'WELS' (West of the
Easterly Line of the State) or 'BPP' (Bingham's Penobscot Purchase).

Township names can contain zero, one, or two regions."""

# Building blocks
REGION: str = f"(?:(?<![a-z])(?:{'|'.join(REGIONS)})(?![a-z]))"
""" Uncompiled regex building block representing a region designator."""

RANGE: str = f"(?:R.?[\\d]{{1,2}})"
""" Uncompiled regex building block representing a range designator.

Ranges are counted from the easterly line toward the west,
numbered 1-19 (e.g., R1, R19)."""

RANGE_CONJUNCTION: str = "(?:\\s*&\\s*|\\s+AND\\s+)"
""" Uncompiled regex building block for the '&' or 'AND' that joins the two ranges
of a multi-range township, e.g. 'T20 R11 & R12 WELS' or 'TA R8 AND R9 WELS'."""

SECOND_RANGE: str = f"(?:(?:{FUZZY}|{RANGE_CONJUNCTION}){RANGE}|{RANGE_CONJUNCTION}\\d{{1,2}}(?!\\d))"
""" Uncompiled regex building block for the second range of a multi-range township.

The 'R' may be left off the second range when the two are joined by a conjunction,
e.g. 'T20 R11 & 12 WELS'."""

TOWNSHIP_STANDARD: str = "(?:T.?\\d{1,2})"
TOWNSHIP_ALTERNATE: str = f"(?<!\\w)T[ABCDX](?![a-z])"
TOWNSHIP: str = f"(?:{TOWNSHIP_STANDARD}|{TOWNSHIP_ALTERNATE})"
""" Uncompiled regex building block representing a township designator.

Townships are designated by:
    - Numbers 1-19 from south to north (e.g., T1, T19)
    - Occasional letter designations (TA, TB, TC, TD, TX)"""

UNNAMED: str = f"((?:{TOWNSHIP})(?:{FUZZY}{RANGE}{SECOND_RANGE}?)?(?:{FUZZY}{REGION}){{0,2}})"
UNNAMED_ELEMENTS: str = f"(?:{'|'.join([TOWNSHIP, RANGE, REGION])})"

# Patterns
UNNAMED_PATTERN: re.Pattern = re.compile(UNNAMED, re.I)
""" Compiled regex matching a full unnamed township name, with tolerance for formatting variation.

Used in `mainegeo.townships.is_unnamed_township` and `mainegeo.townships.clean_codes`."""

UNNAMED_ELEMENTS_PATTERN: re.Pattern = re.compile(UNNAMED_ELEMENTS, re.I)
""" Compiled regex matching any unnamed township name element.

Used in `mainegeo.townships.clean_code`."""

BARE_RANGE_PATTERN: re.Pattern = re.compile(
    f"(?P<range>{RANGE}){RANGE_CONJUNCTION}(?P<number>\\d{{1,2}})(?!\\d)", re.I
    )
""" Compiled regex matching a pair of ranges whose second range has no 'R', e.g. 'R11 & 12'.

Capture groups:
    * range
    * number

Used in `mainegeo.townships.clean_code`."""

BARE_RANGE_FORMAT: str = r"\g<range> R\g<number>"
""" Replacement for `BARE_RANGE_PATTERN` that restores the second range's 'R'."""

LAST_REGION_PATTERN: re.Pattern = re.compile(f" {REGION}$", re.I)
""" Compiled regex matching the last region code in an unnamed township name.

Used in `mainegeo.townships.strip_region`."""

## Result parsing
# Building blocks
LEADING_ZERO: str = '(?<=[^\\d])0(?=\\d)'
NOT_REPORTING: str = f'(?!AND\\b|&)'
PARENTHETICAL: str = f'\\({NOT_REPORTING}[^\\(]+\\)'
PRECEDES_DASH: str = f'^[^-]+--'

STANDARD_DELIMITER: str = ", "
""" Preferred delimiter character; all other delimiters will be replaced by this."""

NONSTANDARD_DELIMITERS: str = ["&", "/", " AND ", "(AND ", "(INC "]
""" Substrings that are sometimes used by the SoS to delimit reporting towns.

Ampersands and 'AND' that validly occur in a single geography (e.g. `King & Bartlett Twp`,
`TA R8 AND R9 WELS`) are shielded from these delimiters by
`mainegeo.patterns.VALID_CONJUNCTIONS_PATTERN`."""

MEANINGFUL_CHARACTERS: list[str] = ["(", ")", "-", "&", "/", ","]
""" Punctuation characters used by the SoS to communicate info about a reporting unit.

Examples:
    * BENEDICTA/SILVER RIDGE TWPS: forward slashes delimit towns.
    * T15 R6 TWP (EAGLE LAKE): parentheses indicate registration town
    * BLAINE -- E TWP: double hyphens indicate registration town

These characters should not be stripped until this info has been parsed out."""

PROTECTED_CONJUNCTION: str = "_AND_"
""" Placeholder for a protected '&' or 'AND' while delimiters are normalized."""

# Patterns
REGISTRATION_PATTERN: re.Pattern = re.compile(f'{PARENTHETICAL}|{PRECEDES_DASH}', re.I)
""" Compiled regex matching a substring of non-reporting registration towns.

Used in `mainegeo.elections.ResultString`.
"""

CLEAN_TOWNSHIP_PATTERN: re.Pattern = re.compile(f"[^\\w]|{LEADING_ZERO}")
""" Compiled regex matching non-word characters and leading zeroes.

Used in `mainegeo.townships.clean_code`."""

NON_ALIAS_PATTERN: re.Pattern = re.compile(
    f'{UNNAMED}(?: twps?)?|{PUNCTUATION}',
    re.I
    )
""" Compiled regex matching substrings that are not an unnamed township code or punctuation.

Used in `mainegeo.townships.has_alias` and `mainegeo.townships.extract_alias`."""

DROP_CHARACTERS_PATTERN: re.Pattern = re.compile(
    f"[^\\w\\s{''.join(map(re.escape, MEANINGFUL_CHARACTERS))}]"
    )
""" Matches all characters except word characters, whitespace, and meaningful punctuation.

Meaningful punctuation characters are those used by the SoS to communicate information
about a reporting unit (e.g. forward slashes to separate reporting towns). The full list
of meanginful characters is defined in `mainegeo.patterns.MEANINGFUL_CHARACTERS`.

Used in `mainegeo.elections.ResultString._drop_non_meaningful_characters`."""

NONSTANDARD_DELIMITER_PATTERN: re.Pattern = re.compile(
    '|'.join(map(re.escape, NONSTANDARD_DELIMITERS)),
    re.I
    )
""" Compiled regex matching non-standard result string delimiters used occasionally by the SoS.

Used in `mainegeo.elections.ResultString`."""

ORPHAN_PARENTHESIS_PATTERN: re.Pattern = re.compile(
    f'^(?P<result>[^(]+)(?P<orphan_parenthesis>[)])$'
    )
""" Compiled regex matching the orphaned closing parenthesis left after delimiter normalization.

Capture groups:
    * result
    * orphan_parenthesis

Used in `mainegeo.elections.ResultString`."""

## Name standardization
# Constants
GNIS_GEOTYPES: list[str] = ["CITY", "PLANTATION", "TOWNSHIP", "TOWN"]
""" Geotypes used by the Geographic Names Information System (GNIS)."""

ABBREVIATIONS: dict[str, str] = {
    "PLANTATION":       "PLT",
    "TOWNSHIP":         "TWP",
    "VOTING DISTRICT":  "VOTING DIST",
    "RESERVATION":      "RES"
}
""" Geotype suffixes used by the Maine SoS and their abbreviations."""

JUNIOR_SUFFIXES: list[str] = ['GORE', 'GRANT', 'ISLAND']
""" Geotypes which may precede another geotype suffix or be used alone.

For example, Moxie Gore and Moxie Gore Twp have subtly different meanings,
but refer to the same place and are often used interchangeably by the SoS."""

DIRECTIONS: list[str] = ['NORTH', 'SOUTH', 'EAST', 'WEST']
""" Direction words which may modify place names."""

VALID_HYPHEN_CONTEXTS = [
    ('DOVER', 'FOXCROFT')
]
""" Contexts where the hyphen character may occur in a valid town name, e.g. 
Dover-Foxcroft."""

VALID_CONJUNCTION_CONTEXTS = [
    ('KING', 'BARTLETT'),
    ('TAUNTON', 'RAYNHAM')
]
""" Contexts where '&' or 'AND' may occur in a valid town name, e.g.
`King & Bartlett Twp`.

Multi-range townships (e.g. `T20 R11 & R12 WELS`) do not need entries here;
they are covered by `mainegeo.patterns.RANGE_CONJUNCTION_CONTEXT`."""

RANGE_CONJUNCTION_CONTEXT: str = (
    "(?:(?:(?<=R\\d)|(?<=R\\d\\d)|(?<=R\\d )|(?<=R\\d\\d ))"
    "(?:&|\\bAND\\b)"
    "(?= ?R?\\d{1,2}(?!\\d)))"
)
""" Uncompiled regex matching the '&' or 'AND' between two ranges of a multi-range
township, e.g. the '&' in `T20 R11 & 12 WELS`."""

CONTAINS_FALSE_SUFFIX: list[str] = ['INDIAN TOWNSHIP', 'INDIAN RESERVATION']
""" Canonical place names that contain a word that is normally a suffix.

For example: Indian Township is the name of a town, not a township.
These false suffixes should be treated differently than true 
suffixes during processing."""

AMBIGUOUS_SUFFIXES: list[str] = ['RES']
""" Full or abbreviated suffixes that may occur as substrings in other contexts. """

# Factory functions
def generate_suffixes() -> dict[str, str]:
    replacements = []
    for name, abbr in ABBREVIATIONS.items():
        
        precedes_false = []
        for town in CONTAINS_FALSE_SUFFIX:
            if town.endswith((name, abbr)):
                precedes_false.append(re.sub(f' {name}|{abbr}$', '', town)) 
        
        if len(precedes_false) > 0:
            ignore_false = f"(?<!{'|'.join(precedes_false)} )"
        else:
            ignore_false = ''
        
        for suffix in (name, abbr):
            required_whitespace = ' ' if suffix in AMBIGUOUS_SUFFIXES else ' ?'
            terminator = '$' if suffix in AMBIGUOUS_SUFFIXES else 's?$'
            
            replacements.append({
                'suffix': suffix,
                'replacement': ' ' + abbr,
                'strip_pattern': required_whitespace + ignore_false + suffix + terminator,
                'clean_pattern': required_whitespace + suffix + f"(?={terminator})",
                'terminator': terminator
            })
    
    return replacements

# Templates
CONJUNCTIONS_TEMPLATE: str = r"(?:(?<=\g<leading>)(?:&|AND)(?=\g<trailing>))"
HYPHENS_TEMPLATE: str = r"\g<leading>-(?=\g<trailing>)"

# Building blocks
GNIS_NAME = f"(?P<geotype>{'|'.join(GNIS_GEOTYPES)}) of (?P<town>.+)"
JUNIOR_SUFFIX: str = f"\\b({'|'.join(JUNIOR_SUFFIXES)})"
SUFFIXES: list[dict] = generate_suffixes()

SUFFIX_REPLACEMENTS: dict[str, str] = {
    suffix['clean_pattern']: suffix['replacement']
    for suffix in SUFFIXES
}

VALID_CONJUNCTIONS: list[str] = [
    f"(?:(?<={leading} )(?:&|AND)(?= {trailing}))"
    for leading, trailing in VALID_CONJUNCTION_CONTEXTS
] + [RANGE_CONJUNCTION_CONTEXT]

VALID_HYPHENS: list[str] = [
    rf"{leading}-(?={trailing})"
    for leading, trailing in VALID_HYPHEN_CONTEXTS
]

# Patterns
GNIS_PATTERN: re.Pattern = re.compile(GNIS_NAME, re.I)
""" Matches place names with Geographic Names Information System (GNIS) formatting.

Capture groups:
    * geotype
    * town

Used in `mainegeo.townships.normalize_suffix`."""

SUFFIX_PATTERN: re.Pattern = re.compile(
    f"{'|'.join([suffix['strip_pattern'] for suffix in SUFFIXES])}", re.I
    )
""" Matches all valid terminal suffixes and suffix abbreviations.

Used in `mainegeo.townships.strip_suffix`."""

VALID_CONJUNCTIONS_PATTERN: re.Pattern = re.compile('|'.join(VALID_CONJUNCTIONS), re.I)
""" Matches conjunctions that are part of canonical town names and should
not be interpreted as SoS result string formatting.

Used in `mainegeo.townships.strip_town` (a helper for `mainegeo.townships.clean_town`)."""

INVALID_PUNCTUATION_PATTERN: re.Pattern = re.compile(
    f"{PUNCTUATION}(?<!{'|'.join(VALID_HYPHENS)})", re.I
    )
""" Matches all punctuation except hyphens that are part of canonical town names.

Used in `mainegeo.townships.strip_town` (a helper for `mainegeo.townships.clean_town`)."""

ENDSWITH_JUNIOR_SUFFIX_PATTERN: re.Pattern = re.compile(f".+{JUNIOR_SUFFIX}$", re.I)
""" Matches town name that ends with a junior suffix (gore, grant, island, etc).

Junior suffixes are listed in `mainegeo.patterns.JUNIOR_SUFFIXES`.

Used in `mainegeo.townships.toggle_suffix`."""

CONTAINS_JUNIOR_SUFFIX_PATTERN: re.Pattern = re.compile(f".+{JUNIOR_SUFFIX} TWP$", re.I)
""" Matches town name that contains a junior suffix (gore, grant, island, etc).

Junior suffixes are listed in `mainegeo.patterns.JUNIOR_SUFFIXES`.

Used in `mainegeo.townships.toggle_suffix`."""


## Unspecified groups
# Constants
UNSPECIFIED_FLAG: str = 'TWPS'
""" Substring that indicates an unspecified group may be present in a raw election result.

Used in multiple functions in `mainegeo.elections`. Most important use is in
`mainegeo.elections.ReportingUnit.has_unspecified_group`, which uses it in 
combination with other context clues to detect unspecified groups."""

STANDARD_FLAG: str = 'UNSPECIFIED'
""" Substring that will be applied to unspecified groups during formatting.

Chosen to avoid overlap with words that may occur naturally in election 
result strings."""

MULTI_COUNTY_REGISTRATION_TOWNS: list[str] = [
    'MILLINOCKET',
    'GREENVILLE',
    'MATTAWAMKEAG',
    'STACYVILLE'
]
""" Towns that host unspecified township groups from multiple counties.

As of 2026, the only town that is almost always reported this way is Millinocket,
e.g. Millinocket Penobscot Twps and Millinocket Piscataquis Twps. Several towns 
are reported this way occasionally."""

# Building blocks
PLURAL = UNSPECIFIED_FLAG
SINGULAR = re.sub('S$', '', UNSPECIFIED_FLAG)
UNSPECIFIED_REGTOWN = f"(?P<regtown>{'|'.join(MULTI_COUNTY_REGISTRATION_TOWNS)})"

COUNTY_NAMES = CountyData.get_lookup().county_name
COUNTY_CODES = CountyData.get_lookup().sos_county
COUNTY_TOKENS = list(map(str.upper, [*COUNTY_NAMES, *COUNTY_CODES]))
COUNTY_SHORTCODE = f"(?P<cty>{'|'.join(COUNTY_CODES)})"
COUNTY_GROUPS = [f"{county[0:3]}(?=(?:{county[3:]})?\\b)" for county in COUNTY_NAMES]
COUNTY = f"(?P<cty>{'|'.join(COUNTY_GROUPS)})\\w*"
""" Matches a three-letter county code, either by itself (PEN) or as part of a valid 
county string (matches PEN in PENOBSCOT, but not PEN in PENDLETON)"""

SOS_FLAG = f"(?P<sos_flag>{UNSPECIFIED_FLAG})"

# Patterns
PLURAL_PATTERN: re.Pattern = re.compile(f'\\b{PLURAL}\\b')
SINGULAR_PATTERN: re.Pattern = re.compile(f'\\b{SINGULAR}\\b')

PARENTHETICAL_COUNTY_PATTERN: re.Pattern = re.compile(f' ?\\({COUNTY_SHORTCODE}\\) ?')
""" Matches parenthetical county codes. """

MULTI_COUNTY_PATTERN: re.Pattern = re.compile(
    f"{UNSPECIFIED_REGTOWN} {COUNTY} {SOS_FLAG}", re.I
)
""" Matches raw, unformatted unspecified groups that contain a county.

Capture groups:
    * regtown
    * cty
    * sos_flag
"""

PARTIAL_GROUP_PATTERN_COUNTY: re.Pattern = re.compile(
    f"^{COUNTY} {SOS_FLAG}$", re.I
)
""" Matches a single reporting token that is a partial group with county, e.g. 'SOM TWPS'.

Capture groups:
    * cty
    * sos_flag
"""

PARTIAL_GROUP_PATTERN_REGTOWN: re.Pattern = re.compile(
    f"^{UNSPECIFIED_REGTOWN} {COUNTY}$", re.I
)
""" Matches a single reporting token that is a partial group with regtown, e.g. 'GREENVILLE PIS'.

Capture groups:
    * regtown
    * cty

Used in `mainegeo.elections.ReportingUnit._name_unspecified_group`."""

MULTI_COUNTY_FORMAT: str = r"\g<regtown> \g<sos_flag> [\g<cty>]"
""" Standardized format to apply to all multi-county unspecified groups."""

FORMATTED_GROUP_PATTERN: re.Pattern = re.compile(
    f'{STANDARD_FLAG} (?P<regtown>.+) {UNSPECIFIED_FLAG}( \\[{COUNTY_SHORTCODE}\\])?',
    re.I
)
""" Matches all formatted unspecified groups, including multi-county groups."""