"""Functions for parsing Maine Secretary of State election reporting units.

The Maine SoS uses reporting units that provide the following challenges for parsing:
    1. Reporting units may be composed of one or several towns.
    2. Reporting units may include a non-reporting registration town.
    3. Reporting units may include an unspecified group of all townships that register at a
       particular town, or in a particular county.
    4. Delimiters, indicators of reporting vs. registration, and indicators of township aliases
       are not standard over time.

This module provides methods for parsing Maine election result strings into consistent objects, 
extracting reporting and registration towns, and standardizing the format of unspecified town groups.

The entry point methods of this module can all be run on a delimited result string containing 
multiple towns.

Consider the following raw election result strings:
    * `T12/R13 & T9/R8 WELS (ASHLAND)`
    * `SHERMAN (AND BENEDICTA & SILVER RIDGE TWP) `
    * `BERRY/CATHANCE/MARION TWPS (EAST MACHIAS)`
    * `BARNARD TWP, EBEEMEE TWP (T5 R9 NWP), T4 R9 NWP TWP`
    * `Burlington/T3 ND (HAN)`
    * `MOUNT CHASE -- T5 R7 TWP`
    * `ISLAND FALLS -- T4-R3 TWP`
    * `DOVER-FOXCROFT`

These examples display huge variation in how formatting is used to convey information.


Parentheses are used in four different ways in these examples:

* In `T12/R13 & T9/R8 WELS (ASHLAND)`, parentheses convey that `Ashland`
    is a non-reporting registration town.
* In `EBEEMEE TWP (T5 R9 NWP)`, parentheses convey that `T5 R9 NWP` is 
    an alias of `EBEEMEE TWP`.
* In `SHERMAN (AND BENEDICTA & SILVER RIDGE TWP)`, parentheses convey that
    this reporting unit includes all of `SHERMAN`, `BENEDICTA`, and `SILVER RIDGE`,
    and that all three voted in `SHERMAN`.
* In `Burlington/T3 ND (HAN)`, parentheses contain the county abbreviation for
    a township in a different county from its registration town.


Ampersands, commas, and forward slashes are all used interchangeably to delimit 
geographies within a string:

* `BARNARD TWP, EBEEMEE TWP (T5 R9 NWP), T4 R9 NWP TWP` is delimited with commas.
* `BERRY/CATHANCE/MARION TWPS (EAST MACHIAS)` is delimited with forward slashes (`/`).
* `SHERMAN (AND BENEDICTA & SILVER RIDGE TWP) ` contains two different 
    delimiters--the ampersand character (`&`) and the substring `AND`.
    
    
Forward slashes are sometimes used as delimiters, but in `T12/R13` and
`T9/R8 WELS` they are used to separate township and range designators. Each of 
`T12/R13` and `T9/R8 WELS` is a single township, correctly written as `T12 R13` 
and `T9 R8 WELS`.


Hyphens and parentheses are used interchangeably to indicate 
a non-reporting registration town:

* In `MOUNT CHASE -- T5 R7 TWP`, `MOUNT CHASE` is the registration town and 
    `T5 R7 TWP` is the reporting town. `MOUNT CHASE` is not included in the vote totals 
    for this reporting unit. 
* In `BERRY/CATHANCE/MARION TWPS (EAST MACHIAS)`, `EAST MACHIAS` is the registration
    town and `BERRY TWP`, `CATHANCE TWP`, and `MARION TWP` are all reporting towns.
    `EAST MACHIAS` is not included in the vote totals for this reporting unit.
        
However, both characters are also used in other ways (see above).
    
    
Single hyphens occur in the canonical names of towns, such as 
`DOVER-FOXCROFT`, and are sometimes used non-canonically to separate township
and range designators, as in the case of `T4-R3 TWP` (correctly written as `T4 R3`).


Ampersands also occur in the canonical names of some townships,
e.g. `King & Bartlett Twp`.


Importantly, none of these variations are consistent across files and cycles.


Examples:
    **Example 1**
    >>> raw_string = 'T12/R13 & T9/R8 WELS (ASHLAND)'
    
    Variations present:
    
    * Ampersand (`&`) is used as a token boundary
    * parentheses (`()`) indicate a non-reporting registration town
    * Forward slash (`/`), a character that sometimes serves as a token boundary,
    is used non-canonically to separate the township and range designators in a 
    township name
    
    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'T12 R13, T9 R8 WELS (ASHLAND)'
    >>> result.reporting_town_names
    ['T12 R13', 'T9 R8 WELS']
    >>> result.registration_town_names
    ['ASHLAND']


    **Example 2**
    >>> raw_string = 'SHERMAN (AND BENEDICTA & SILVER RIDGE TWP) '
    
    Variations present:
    
    * Ampersand (`&`) and the substring `AND` are both used as token boundaries
    * Parentheses (`()`) used to group part of the reporting unit
    * Trailing whitespace
        
    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'SHERMAN, BENEDICTA, SILVER RIDGE TWP'
    >>> result.reporting_town_names
    ['SHERMAN', 'BENEDICTA', 'SILVER RIDGE TWP']
    >>> result.registration_town_names
    []
        

    **Example 3**
    >>> raw_string = 'BERRY/CATHANCE/MARION TWPS (EAST MACHIAS)'
    
    Variations present:
    
    * Forward slash (`/`) used as token boundary
    * Parentheses (`()`) used to indicate non-reporting registration town
        
    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'BERRY, CATHANCE, MARION TWPS (EAST MACHIAS)'
    >>> result.reporting_town_names
    ['BERRY', 'CATHANCE', 'MARION TWPS']
    >>> result.registration_town_names
    ['EAST MACHIAS']
    
    Note that the plural 'TWPS' is left unaltered. ResultString operations are 
    not concerned with what real-world geography or geographies a token represents 
    (e.g. whether MARION TWPS is a variation of MARION TWP or group of townships 
    that vote at MARION, whether MARION TWP is even a valid town name, etc).
    
    
    **Example 4**
    >>> raw_string = 'BARNARD TWP, EBEEMEE TWP (T5 R9 NWP), T4 R9 NWP TWP'
    
    Variations present:
    
    * Parentheses (`()`) used to indicate township alias, not registration
    town

    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'BARNARD TWP, EBEEMEE TWP (T5 R9 NWP), T4 R9 NWP TWP'
    >>> result.reporting_town_names
    ['BARNARD TWP', 'EBEEMEE TWP T5 R9 NWP', 'T4 R9 NWP']
    >>> result.registration_town_names
    []
        
        
    **Example 5**
    >>> raw_string = 'MOUNT CHASE -- T5 R7 TWP'
    
    Variations present:
    
    * Double hyphen (`--`) used to indicate non-reporting registration
    town

    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'MOUNT CHASE--T5 R7 TWP'
    >>> result.reporting_town_names
    ['T5 R7']
    >>> result.registration_town_names
    ['MOUNT CHASE']
    
    
    **Example 6**
    >>> raw_string = 'ISLAND FALLS -- T4-R3 TWP'
    
    Variations present:
    
    * Double hyphen (`--`) used to indicate non-reporting registration
    town
    * Hyphen, (`-`), a character that sometimes serves as a token boundary,
    is used non-canonically to separate the township and range designators 
    in a township name

    >>> result = ResultString(raw_string)
    >>> result.normalized_string
    'ISLAND FALLS--T4 R3 TWP'
    >>> result.reporting_town_names
    ['T4 R3']
    >>> result.registration_town_names
    ['ISLAND FALLS']
        

    **Example 7**
    >>> raw_string = 'DOVER-FOXCROFT'
    
    Variations present:
    
    * Hyphen, (`-`), a character that sometimes indicates a registration town,
    is used in the canonical name for a town

    >>> result = ResultString('DOVER-FOXCROFT')
    >>> result.normalized_string
    'DOVER-FOXCROFT'
    >>> result.reporting_town_names
    ['DOVER-FOXCROFT']
    >>> result.registration_town_names
    []
"""

__docformat__ = 'google'

__all__ = [
    'ResultString',
    'ReportingUnit'
]

import re
import json
from dataclasses import dataclass, asdict
from functools import cached_property
from typing import List, Type, ClassVar, Optional
from itertools import filterfalse

from mainegeo._vendor import replace_all, normalize_whitespace, chain_operations
from mainegeo.matching import get_town_database, MatchError
from mainegeo.entities import County, Cousub, TownType, ORGANIZED_TOWN_TYPES
from mainegeo.townships import (
    clean_code,
    clean_codes,
    clean_town,
    is_unnamed_township,
    has_alias,
    extract_alias,
    strip_county_code
)
from mainegeo.patterns import (
    KNOWN_TYPOS,
    AMBIGUOUS_GROUPS,
    DROP_CHARACTERS_PATTERN,
    STANDARD_DELIMITER,
    NONSTANDARD_DELIMITER_PATTERN,
    ORPHAN_PARENTHESIS_PATTERN,
    REGISTRATION_PATTERN,
    UNSPECIFIED_FLAG,
    STANDARD_FLAG,
    PARENTHETICAL_COUNTY_PATTERN,
    MULTI_COUNTY_PATTERN,
    MULTI_COUNTY_FORMAT,
    MULTI_COUNTY_REGISTRATION_TOWNS,
    COUNTY_CODES,
    PARTIAL_GROUP_PATTERN_COUNTY,
    PARTIAL_GROUP_PATTERN_REGTOWN,
    PLURAL,
    SINGULAR,
    PLURAL_PATTERN,
    SINGULAR_PATTERN,
    VALID_CONJUNCTIONS_PATTERN,
    PROTECTED_CONJUNCTION,
    FORMATTED_GROUP_PATTERN
)

@dataclass
class ResultString:
    """
    A string containing one or more geographies from raw election results.
    
    This dataclass performs initial normalization and parsing operations on a raw 
    election result string. It owns operations that are fully agnostic to which
    geographies the tokens in the string represent.
    
    These operations normalize variations in meaningful formatting (including 
    whitespace, delimiters, and other punctuation) so that two types of parsing can occur:

    1. The splitting of result strings into a list of tokens, each
        one representing a single geography.
    2. The separation of tokens representing reporting geographies from tokens 
        representing non-reporting registration towns.
    
    Args:
        raw_string: The raw string representation of the reporting unit
    """
    raw_string: str
    
    @cached_property
    def exists(self) -> bool:
        if self.raw_string is None:
            return False
        elif len(self.raw_string) > 5:
            return True
        elif re.search(r'\w', self.raw_string):
            return True
        else:
            return False
        
    @cached_property
    def normalized_string(self) -> str:
        """
        Result string with capitalization, whitespace and delimiters normalized.

        Errors entered in `mainegeo.lookups.Overrides.known_typos` and 
        `mainegeo.lookups.Overrides.ambiguous_groups` are also repaired.

        Example:
            >>> result = ResultString('FORT KENT/BIG TWENTY TWP/   T15 R15 WELS')
            >>> result.normalized_string
            'FORT KENT, BIG TWENTY TWP, T15 R15 WELS'
            
            >>> result = ResultString('T12/R13 WELS/T9 R8 WELS')
            >>> result.normalized_string
            'T12 R13 WELS, T9 R8 WELS'
            
            >>> result = ResultString('T10 SD TWP (CHERRYFIELD, FRANKLIN & MILBRIDGE)')
            >>> result.normalized_string
            'T10 SD TWP (CHERRYFIELD, FRANKLIN, MILBRIDGE)'
        """
        initial_cleanup = [
            str.upper
            , ResultString._fix_known_typos
            , ResultString._rename_ambiguous_groups
            , ResultString._sanitize
            , clean_codes
            , ResultString._normalize_delimiters
            , normalize_whitespace
        ]
        if self.exists:
            return chain_operations(self.raw_string, initial_cleanup)
    
    @cached_property
    def registration_town_names(self) -> List[str]:
        """
        List of registration town names extracted from result string.

        Note:
            Splits strings by package-level `STANDARD_DELIMITER`.

        Example:
            >>> result = ResultString('MOUNT CHASE -- T5 R7 TWP')
            >>> result.registration_town_names
            ['MOUNT CHASE']
            
            >>> result = ResultString('T7 SD TWP (STEUBEN)')
            >>> result.registration_town_names
            ['STEUBEN']
            
            >>> result = ResultString('CROSS LAKE TWP (T17 R5)')
            >>> result.registration_town_names
            []
            
            >>> result = ResultString('ARGYLE TWP (ALTON, EDINBURG)')
            >>> result.registration_town_names
            ['ALTON', 'EDINBURG']
            
            >>> result = ResultString('Medway/Molunkus Twp (ARO)')
            >>> result.registration_town_names
            []
            
            >>> result = ResultString('Andover North Surplus Twp (Andover)')
            >>> result.registration_town_names
            ['ANDOVER']
        """
        if self._registration_town_substring is None:
            return []
        else:
            reg_towns = self._registration_town_substring.split(STANDARD_DELIMITER)
            return list(dict.fromkeys(map(clean_town, reg_towns)))

    @cached_property
    def reporting_town_names(self) -> List[str]:
        """
        Extract list of reporting town names from result string.

        Note:
            Drops parentheses around township alias, but does not remove alias.

        Args:
            result_str: Delimited result string with one or more towns or townships

        Returns:
            List: De-duped reporting towns with formatting identifiers stripped

        Example:
            >>> ResultString('MOUNT CHASE--T5 R7 TWP').reporting_town_names
            ['T5 R7']
            
            >>> ResultString('HERSEYTOWN, SOLDIERTOWN TWPS (MEDWAY)').reporting_town_names
            ['HERSEYTOWN', 'SOLDIERTOWN TWPS']
            
            >>> ResultString('ARGYLE TWP (ALTON, EDINBURG)').reporting_town_names
            ['ARGYLE TWP']
            
            >>> ResultString('BARNARD TWP, EBEEMEE TWP (T5 R9 NWP), T4 R9 NWP TWP').reporting_town_names
            ['BARNARD TWP', 'EBEEMEE TWP T5 R9 NWP', 'T4 R9 NWP']
            
            >>> ResultString('BERRY/CATHANCE/MARIONTWPS (EAST MACHIAS)').reporting_town_names
            ['BERRY', 'CATHANCE', 'MARION TWPS']
            
            >>> ResultString('Van Buren Cove Twp (Van Buren)').reporting_town_names
            ['VAN BUREN COVE TWP']
        """
        if self._registration_town_substring is None:
            reporting_substr = self.normalized_string
        else:
            _registration_substr = re.escape(self._registration_town_substring)
            reporting_substr = re.sub(_registration_substr, '', self.normalized_string)
            
        raw_reporting = reporting_substr.split(STANDARD_DELIMITER)
        cleaning_methods = [strip_county_code, clean_town]
        reporting = map(lambda t: chain_operations(t, cleaning_methods), raw_reporting)
        
        return list(dict.fromkeys(reporting))

    @cached_property
    def _registration_town_substring(self) -> str:
        """
        Registration town substring extracted based on SoS formatting identifiers.

        SoS formatting identifiers include parentheticals and double dashes (--).
        Parentheticals that are township aliases are ignored. 

        Note:
            Substring includes formatting indicators.

        Raises:
            ValueError: If result string contains multiple registration town substrings.

        Examples:
            >>> result = ResultString('MOUNT CHASE -- T5 R7 TWP')
            >>> result._registration_town_substring
            'MOUNT CHASE--'
            
            >>> result = ResultString('T7 SD TWP (STEUBEN)')
            >>> result._registration_town_substring
            '(STEUBEN)'
            
            >>> result = ResultString('ARGYLE TWP (ALTON, EDINBURG)')
            >>> result._registration_town_substring
            '(ALTON, EDINBURG)'
        """
        if self.exists:
            flagged = REGISTRATION_PATTERN.findall(self.normalized_string)
            remove_township_codes = filterfalse(is_unnamed_township, flagged)
            remove_county_codes = filterfalse(self._county_code, remove_township_codes)
            substrings = list(remove_county_codes)
            
            if len(substrings) > 1:
                raise ValueError(f'Multiple registration town substrings found in result string: {self.normalized_string}')
            elif len(substrings) == 0:
                return None
            else:
                return substrings[0]

    @staticmethod
    def _fix_known_typos(result_str: str) -> str:
        """
        Fix known typos in-place in string.

        These typos are true misspellings, which are unique and unlikely to be repeated.
        They are stored in the KNOWN_TYPOS dict in the patterns module.

        Args:
            result_str: Delimited result string with one or more towns or townships
        """
        return replace_all(KNOWN_TYPOS, result_str, re.I)

    @staticmethod
    def _rename_ambiguous_groups(result_str: str) -> str:
        """
        Fix ambiguous unspecified group names in-place in string.

        These typos recur from time to time, but follow a general pattern. It simplifies
        unspecified group name detection significantly if they are corrected early in
        processing. They are stored in `lookups.Overrides.ambiguous_groups`.

        Args:
            result_str: Delimited result string with one or more towns or townships

        Example:
            >>> ResultString._rename_ambiguous_groups('MILLINOCKET -- PISCATAQUIS TWP')
            'MILLINOCKET -- PISCATAQUIS TWPS'
            
            >>> ResultString._rename_ambiguous_groups('PENOBSCOT TWPS')
            'MILLINOCKET PENOBSCOT TWPS'
        """
        return replace_all(AMBIGUOUS_GROUPS, result_str)

    @staticmethod
    def _sanitize(result_str: str) -> str:
        """
        Drop or replace special characters that don't communicate meaningful info.

        Non-meaningful characters include all punctuation characters not found in
        `mainegeo.patterns.MEANINGFUL_CHARACTERS`.

        Args:
            result_str: Delimited result string with one or more towns or townships
        """
        return DROP_CHARACTERS_PATTERN.sub('', normalize_whitespace(result_str))

    @staticmethod
    def _normalize_delimiters(result_str: str) -> str:
        """
        Replace all delimiters in result string with standard delimiter.

        An '&' or 'AND' that joins parts of a single geography is swapped for
        `mainegeo.patterns.PROTECTED_CONJUNCTION` before delimiters are replaced,
        then restored as 'AND'.

        Args:
            result_str: Delimited result string with one or more towns or townships

        Examples:
            >>> ResultString._normalize_delimiters('JACKMAN AND KING & BARTLETT TWP')
            'JACKMAN, KING AND BARTLETT TWP'

            >>> ResultString._normalize_delimiters('TA R8 AND R9 WELS AND T3 R4 BKP WKR')
            'TA R8 AND R9 WELS, T3 R4 BKP WKR'
        """
        protected = VALID_CONJUNCTIONS_PATTERN.sub(PROTECTED_CONJUNCTION, result_str)
        delimit = NONSTANDARD_DELIMITER_PATTERN.sub(STANDARD_DELIMITER, protected)
        restored = delimit.replace(PROTECTED_CONJUNCTION, 'AND')
        cleanup = ORPHAN_PARENTHESIS_PATTERN.sub(r'\g<result>', restored)
        return cleanup
    
    @staticmethod
    def _county_code(name: str) -> re.Match:
        return PARENTHETICAL_COUNTY_PATTERN.match(name)

@dataclass(frozen=True)
class ResultGeo:
    name: str
    county: County
    strict: bool = False
    
    @classmethod
    def from_strings(cls, name: str, county_code: str, strict: bool = False) -> "ResultGeo":
        return cls(
            name = name,
            county = County(code=county_code),
            strict = strict
        )
        
    @property
    def identity(self) -> tuple:
        return ('name', self.name.upper())

@dataclass(frozen=True)
class Municipality(ResultGeo):
    allowed_types: ClassVar[Optional[frozenset]] = None
    
    @cached_property
    def matched_town(self):
        match = get_town_database().match(
            self.name,
            self.county.fips,
            cleaned = True,
            strict = self.strict
        )
        if match is not None and self.allowed_types and match.town_type not in self.allowed_types:
            if self.strict:
                raise MatchError(message=f'{self.name} matched {match.name} '
                            f'({match.town_type.value}), which cannot be a registration town.')
            return None
        return match
        
    @property
    def identity(self) -> tuple:
        if self.matched_geocode:
            return ('geocode', self.matched_geocode)
        return super().identity
    
    @property
    def is_matched(self):
        return self.matched_town is not None
    
    @property
    def is_resolved(self) -> bool:
        return self.is_matched
    
    @property
    def canonical_name(self):
        if self.matched_town:
            return self.matched_town.name

    @property
    def consensus_name(self):
        return self.canonical_name or self.name
    
    @cached_property
    def matched_geocode(self) -> str:
        if self.matched_town:
            return self.matched_town.geocode
        
    @cached_property
    def matched_cousub(self) -> Cousub:
        return self.matched_town.cousub if self.matched_town else Cousub()
        
    @cached_property
    def matched_county(self) -> County:
        return self.matched_town.county if self.matched_town else County()
    
    def to_dict(self) -> dict[str]:
        return {
            'name':             self.consensus_name,
            'county':           asdict(self.matched_county),
            'cousub':           asdict(self.matched_cousub),
            'geocode':          self.matched_geocode,
            'resultgeotype':    self.__class__.__name__,
            'is_resolved':      self.is_resolved,
            'is_matched':       self.is_matched
        }

@dataclass(frozen=True)
class NamedTownship(Municipality):
    pass

@dataclass(frozen=True)
class RegistrationTown(NamedTownship):
    allowed_types: ClassVar[Optional[frozenset]] = ORGANIZED_TOWN_TYPES
    
@dataclass(frozen=True)
class UnnamedTownship(Municipality):
    @property
    def has_alias(self):
        return has_alias(self.name)
    
    @property
    def alias(self):
        return extract_alias(self.name)
    
    @property
    def code(self):
        return clean_code(self.name)

@dataclass(frozen=True)
class UnspecifiedGroup(ResultGeo):
    @cached_property
    def _format_match(self) -> re.Match:
        return FORMATTED_GROUP_PATTERN.match(self.name)
    
    @property
    def identity(self) -> tuple:
        if self._format_match is None:
            return super().identity
        return ('group', self.group_registration_town.identity, self.group_county.fips)
    
    @property
    def is_resolved(self) -> bool:
        return False
    
    @property
    def is_matched(self) -> bool:
        return all((self._format_match, self.group_registration_town.is_matched))

    @property
    def group_county(self) -> County:
        county_code = self._format_match.group('cty') or self.county.code
        return County(code = county_code)
    
    @cached_property
    def group_registration_town(self) -> NamedTownship:
        reg_town_name = self._format_match.group('regtown')
        return RegistrationTown(
            name = reg_town_name,
            county = self.county,
            strict = self.strict
        )
    
    @property
    def canonical_name(self):
        regtown = self.group_registration_town.consensus_name
        
        if regtown.upper() in MULTI_COUNTY_REGISTRATION_TOWNS:
            county = f' {self.group_county.name} County '
        else:
            county = ' '
            
        formatted = f'{STANDARD_FLAG}{county}{UNSPECIFIED_FLAG} [{regtown}]'
        return formatted.title()
    
    @property
    def consensus_name(self):
        return self.canonical_name or self.name
    
    def to_dict(self):
        return {
            'name':                     self.consensus_name,
            'county':                   asdict(self.group_county),
            'group_registration_town':  self.group_registration_town.to_dict(),
            'resultgeotype':            self.__class__.__name__,
            'is_resolved':              self.is_resolved,
            'is_matched':               self.is_matched
        }

@dataclass
class ReportingUnit:
    """A collection of towns and unspecified groups parsed from a `ResultString`.
        
    This class performs normalization operations on individual fragments of a 
    delimited string, coerces them into objects representing different geography
    types, and attempts to match them to known Maine geographies. It provides several
    options for representing the fully parsed unit as a string or dictionary.

    Args:
        result_string: A `ResultString` object
        county: A `County` object
        strict: True if exception should be raised when a match fails
    """
    result_string: ResultString
    county: County
    strict: bool = False

    @classmethod
    def from_strings(
        cls,
        result_str: str,
        county_code: str,
        strict: bool = False
    ) -> "ReportingUnit":
        """ Factory method to create a fully processed ReportingUnit.
        
        Examples:
            >>> result = ReportingUnit.from_strings('PRENTISS TWP (WEBSTER PLT)', 'PEN')
            >>> result.formatted_string
            'Prentiss Twp T7 R3 NBPP [Webster Plt]'
            >>> result.reporting_town_names
            ['Prentiss Twp T7 R3 NBPP']
            >>> result.registration_town_names
            ['Webster Plt']
            >>> result.unspecified_groups
            []
            
            >>> result = ReportingUnit.from_strings('MEDWAY -- GRINDSTONE/SOLDIERTOWN TWPS', 'PEN')
            >>> result.formatted_string
            'Grindstone Twp [Medway], Soldiertown Twp T2 R7 WELS [Medway]'
            >>> result.reporting_town_names
            ['Grindstone Twp', 'Soldiertown Twp T2 R7 WELS']
            >>> result.registration_town_names
            ['Medway']
            
            >>> result = ReportingUnit.from_strings('FRANKLIN/T9/T10 SD TWPS', 'HAN')
            >>> result.formatted_string
            'Franklin, T9 SD BPP, T10 SD BPP'
            >>> result.reporting_town_names
            ['Franklin', 'T9 SD BPP', 'T10 SD BPP']
            >>> result.registration_town_names
            []
            
            >>> result = ReportingUnit.from_strings('MILLINOCKET/PISCATAQUIS TWPS', 'PEN')
            >>> result.formatted_string
            'Millinocket, Unspecified Piscataquis County Twps [Millinocket]'
            >>> result.reporting_town_names
            ['Millinocket', 'Unspecified Piscataquis County Twps [Millinocket]']
            >>> result.registration_town_names
            ['Millinocket']
            >>> len(result.unspecified_groups)
            1
            
            >>> result = ReportingUnit.from_strings('MILLINOCKET/PIS TWPS/PEN TWPS', 'PEN')
            >>> result.reporting_town_names # doctest: +NORMALIZE_WHITESPACE
            ['Millinocket',
            'Unspecified Piscataquis County Twps [Millinocket]',
            'Unspecified Penobscot County Twps [Millinocket]']
            >>> result.registration_town_names
            ['Millinocket']
            >>> len(result.unspecified_groups)
            2

            >>> result = ReportingUnit.from_strings('GREENVILLE/PIS AND SOM TWPS', 'PIS')
            >>> result.reporting_town_names # doctest: +NORMALIZE_WHITESPACE
            ['Greenville',
            'Unspecified Piscataquis County Twps [Greenville]',
            'Unspecified Somerset County Twps [Greenville]']
            >>> len(result.unspecified_groups)
            2

            >>> result = ReportingUnit.from_strings('MEDWAY TOWNSHIPS', 'PEN')
            >>> result.formatted_string
            'Unspecified Twps [Medway]'
            >>> result.reporting_town_names
            ['Unspecified Twps [Medway]']
            >>> result.registration_town_names
            ['Medway']
            >>> len(result.unspecified_groups)
            1
            
            >>> result = ReportingUnit.from_strings('MILLINOCKET -- MILLINOCKET PEN TWPS', 'PEN')
            >>> result.formatted_string
            'Unspecified Penobscot County Twps [Millinocket]'
            >>> result.reporting_town_names
            ['Unspecified Penobscot County Twps [Millinocket]']
            >>> result.registration_town_names
            ['Millinocket']
            >>> len(result.unspecified_groups)
            1
            
            >>> result = ReportingUnit.from_strings('Burlington/T3 ND (HAN)', 'PEN')
            >>> result.formatted_string
            'Burlington, T3 ND BPP'
            
            """
        unit = cls(
            result_string = ResultString(result_str),
            county = County(code = county_code),
            strict = strict
        )
        return unit
    
    @property
    def raw_string(self) -> str:
        """
        Original SoS name for this reporting unit.
        
        Examples:
            >>> unit = ReportingUnit.from_strings('WEBSTER PLT -- PRENTISS TWP', 'PEN')
            >>> unit.raw_string
            'WEBSTER PLT -- PRENTISS TWP'
        """
        return self.result_string.raw_string

    @cached_property
    def formatted_string(self) -> str:
        """
        A formatted string representation of this reporting unit.
        
        Examples:
            >>> args = ('T12/R13 & T9/R8 WELS (ASHLAND)', 'ARO')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'T12 R13 WELS [Ashland], T9 R8 WELS [Ashland]'
            
            >>> args = ('GRINDSTONE/HERSEYTOWN/SOLDIERTOWN TWP', 'PEN')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'Grindstone Twp, Herseytown Twp, Soldiertown Twp T2 R7 WELS'
            
            >>> args = ('SHERMAN (AND BENEDICTA & SILVER RIDGE TWPS) ', 'ARO')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'Sherman, Benedicta Twp, Silver Ridge Twp'
            
            >>> args = ('JACKMAN TWPS', 'SOM')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'Unspecified Twps [Jackman]'
            
            >>> args = ('MILLINOCKET/PISCATAQUIS TWPS', 'PEN')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'Millinocket, Unspecified Piscataquis County Twps [Millinocket]'
            
            >>> args = ('Burlington, T3 ND BPP', 'PEN')
            >>> ReportingUnit.from_strings(*args).formatted_string
            'Burlington, T3 ND BPP'
        """
        reporting = [
            name + f' [{self.registration_string}]'
            if
                len(self.registration_town_names) > 0
                and name not in self.registration_town_names
                and (
                    not town.is_matched
                    or (
                        (match := getattr(town, 'matched_town', None))
                        and (ttype := getattr(match, 'town_type', None))
                        and ttype in {TownType.UNORGANIZED, TownType.ISLAND}
                    )
                )
            else name
            for town, name in zip(self.reporting_towns, self.reporting_town_names)
        ]
        return STANDARD_DELIMITER.join(reporting)
    
    @cached_property
    def reporting_string(self) -> str:
        """
        A formatted string representation of reporting towns in this unit.

        Examples:
            >>> args = ('WEBSTER PLT -- PRENTISS TWP', 'PEN')
            >>> ReportingUnit.from_strings(*args).reporting_string
            'Prentiss Twp T7 R3 NBPP'
            
            >>> args = ('T12/R13 & T9/R8 WELS (ASHLAND)', 'ARO')
            >>> ReportingUnit.from_strings(*args).reporting_string
            'T12 R13 WELS, T9 R8 WELS'
            
            >>> args = ('JACKMAN TWPS', 'SOM')
            >>> ReportingUnit.from_strings(*args).reporting_string
            'Unspecified Twps [Jackman]'
            
            >>> args = ('MILLINOCKET/PISCATAQUIS TWPS', 'PEN')
            >>> ReportingUnit.from_strings(*args).reporting_string
            'Millinocket, Unspecified Piscataquis County Twps [Millinocket]'
            
            >>> args = ('MILLINOCKET/PEN TWPS/PIS TWPS', 'PEN')
            >>> ReportingUnit.from_strings(*args).reporting_string   # doctest: +NORMALIZE_WHITESPACE
            'Millinocket, 
            Unspecified Penobscot County Twps [Millinocket], 
            Unspecified Piscataquis County Twps [Millinocket]'
            
            >>> args = ('Steuben/T7 SD (HAN)/T10 SD (HAN)', 'WAS')
            >>> ReportingUnit.from_strings(*args).reporting_string
            'Steuben, T7 SD BPP, T10 SD BPP'
        """
        return STANDARD_DELIMITER.join(self.reporting_town_names)
    
    @cached_property
    def registration_string(self) -> str:
        """
        A formatted string representation of registration towns in this unit.
        
        Examples:
            >>> args = ('WEBSTER PLT -- PRENTISS TWP', 'PEN')
            >>> ReportingUnit.from_strings(*args).registration_string
            'Webster Plt'
            
            >>> args = ('WYMAN TWP (CARRABASSETT VALLEY & EUSTIS)', 'FRA')
            >>> ReportingUnit.from_strings(*args).registration_string
            'Carrabassett Valley, Eustis'
            
            >>> args = ('JACKMAN TWPS', 'SOM')
            >>> ReportingUnit.from_strings(*args).registration_string
            'Jackman'
            
            >>> args = ('MILLINOCKET/PISCATAQUIS TWPS', 'PEN')
            >>> ReportingUnit.from_strings(*args).registration_string
            'Millinocket'
            
            >>> args = ('MILLINOCKET/PIS TWPS/PEN TWPS', 'PEN')
            >>> ReportingUnit.from_strings(*args).registration_string
            'Millinocket'
        """
        return STANDARD_DELIMITER.join(self.registration_town_names)
                
    @cached_property
    def reporting_town_names(self) -> list[str]:
        """
        List of reporting town names. Canonical name if match was found, else raw name.
        
        Examples:
            >>> args = ('WEBSTER PLT -- PRENTISS TWP', 'PEN')
            >>> ReportingUnit.from_strings(*args).reporting_town_names
            ['Prentiss Twp T7 R3 NBPP']
            
            >>> args = ('WYMAN TWP (CARRABASSETT VALLEY & EUSTIS)', 'FRA')
            >>> ReportingUnit.from_strings(*args).reporting_town_names
            ['Wyman Twp']
            
            >>> args = ('WYMAN TWP, WYMAN TWP', 'FRA')
            >>> ReportingUnit.from_strings(*args).reporting_town_names
            ['Wyman Twp']
            
            >>> args = ('Springfield/Kingman/Prentiss, SPRINGFIELD/ KINGMAN TWP / PRENTISS TWP', 'PEN')
            >>> ReportingUnit.from_strings(*args).reporting_town_names
            ['Springfield', 'Kingman Twp', 'Prentiss Twp T7 R3 NBPP']
        """
        return [town.consensus_name for town in self.reporting_towns]
    
    @cached_property
    def registration_town_names(self) -> list[str]:
        """
        List of registration town names. Canonical name if match was found, else raw name.
        """
        return [town.consensus_name for town in self.registration_towns]

    @cached_property
    def registration_towns(self) -> List[NamedTownship]:
        """
        List of registration towns as `NamedTownship` objects.
        """
        towns = set()
        for name in self.result_string.registration_town_names:
            regtown = RegistrationTown(name, self.county, strict = self.strict)
            towns.add(regtown)
        
        for group in self.unspecified_groups:
            towns.add(group.group_registration_town)
        
        return sorted(towns, key=lambda town: town.consensus_name)

    @cached_property
    def reporting_towns(self) -> List[ResultGeo]:
        """
        List of reporting towns, townships and groups as `ResultGeo` child objects.
        """
        towns = []
        
        if self.result_string.exists:
            formatted_reporting_names = ReportingUnit._format_reporting_towns(
                self.result_string.reporting_town_names,
                self.result_string.registration_town_names,
                self.has_unspecified_group
            )
            for name in formatted_reporting_names:
                ResultClass = ReportingUnit._classify_fragment(name)
                reporting_town = ResultClass(name, self.county, strict = self.strict)
                towns.append(reporting_town)
                
            all_towns = ReportingUnit._deduplicate(towns)
            unique_towns = all_towns[0]
        
        return unique_towns
    
    @cached_property
    def specified_reporting_towns(self) -> List[Municipality]:
        """
        List of reporting units that are not unspecified groups.
        
        Examples:
            >>> unit = ReportingUnit.from_strings('WYMAN TWP/SPRING LAKE TWP', 'FRA')
            >>> [town.name for town in unit.specified_reporting_towns]
            ['WYMAN TWP', 'SPRING LAKE TWP']
            
            >>> unit = ReportingUnit.from_strings('WYMAN TWP (CARRABASSETT VALLEY)', 'FRA')
            >>> [town.name for town in unit.specified_reporting_towns]
            ['WYMAN TWP']

            >>> unit = ReportingUnit.from_strings('MILLINOCKET/TWPS', 'PEN')
            >>> [town.name for town in unit.specified_reporting_towns]
            ['MILLINOCKET']
            
            >>> unit = ReportingUnit.from_strings('MILLINOCKET TWPS', 'PEN')
            >>> [town.name for town in unit.specified_reporting_towns]
            []
        """
        return [t for t in self.reporting_towns if type(t) != UnspecifiedGroup]
    
    @cached_property
    def unspecified_groups(self) -> List[ResultGeo]:
        """
        List of reporting units that are unspecified groups.
        
        Examples:
            >>> unit = ReportingUnit.from_strings('MILLINOCKET/PEN TWPS', 'PEN')
            >>> groups = unit.unspecified_groups
            >>> [group.name for group in groups]
            ['UNSPECIFIED MILLINOCKET TWPS [PEN]']
            >>> [group.canonical_name for group in groups]
            ['Unspecified Penobscot County Twps [Millinocket]']
            >>> [group.group_registration_town.canonical_name for group in groups]
            ['Millinocket']
        """
        return [t for t in self.reporting_towns if type(t) == UnspecifiedGroup]
    
    @cached_property
    def has_unspecified_group(self) -> bool:
        """
        Return True if the result object includes an unspecified group, else False.

        Examples:
            >>> unit = ReportingUnit.from_strings
            >>> unit('MEDWAY/TOWNSHIPS', 'PEN').has_unspecified_group
            True
            
            >>> unit('ADAMSTOWN/LOWER CUPSUPTIC TWPS (RANGELEY)', 'OXF').has_unspecified_group
            False
            
            >>> unit('MILLINOCKET PISCATAQUIS TWPS', 'PIS').has_unspecified_group
            True
            
            >>> unit('MILLINOCKET/PEN TWPS', 'PEN').has_unspecified_group
            True
            
            >>> unit('LEXINGTON & SPRING LAKE TWPS', 'SOM').has_unspecified_group
            False
            
            >>> unit('GREENVILLE/SAPLING TWP/PIS TWPS', 'PIS').has_unspecified_group
            True
        """
        reporting = self.result_string.reporting_town_names
        registration = self.result_string.registration_town_names
        group_name = ' '.join([t for t in [*registration, *reporting] if t])

        if len(registration) > 1:
            return False
        elif len(reporting) in (1, 2) and UNSPECIFIED_FLAG in reporting:
            return True
        elif all(UNSPECIFIED_FLAG in town for town in reporting):
            return True
        elif len(reporting) in (1, 2) and SINGULAR in reporting:
            return True
        elif MULTI_COUNTY_PATTERN.match(group_name):
            return True
        elif any(MULTI_COUNTY_PATTERN.fullmatch(town) for town in reporting):
            return True
        elif (
            any(group_name.startswith(r) for r in MULTI_COUNTY_REGISTRATION_TOWNS)
            and any(PARTIAL_GROUP_PATTERN_COUNTY.match(town) for town in reporting)
            ):
            return True
        else:
            return False
        
    @cached_property
    def is_matched(self) -> bool:
        """True if every named geography in this unit matched a known town."""
        if not self.result_string.exists:
            return False
        else:
            tokens = [*self.reporting_towns, *self.registration_towns]
            return bool(tokens) and all(t.is_matched for t in tokens)
        
    def to_dict(self) -> dict[str]:
        return {
            'formatted_str':    self.formatted_string,
            'raw_str':          self.raw_string,
            'reporting':        [town.to_dict() for town in self.reporting_towns],
            'registration':     [town.to_dict() for town in self.registration_towns],
            'county':           asdict(self.county),
            'is_matched':       self.is_matched,
            'n_reporting':      len(self.reporting_towns),
            'n_registration':   len(self.registration_towns),
            'n_groups':         len(self.unspecified_groups)
        }
        
    def to_json(self) -> str:
        return json.dumps(self.to_dict())

    @staticmethod
    def _format_reporting_towns(
            reporting_town_names: List[str], 
            registration_town_names: List[str], 
            has_unspecified_group: bool) -> List[str]:
        """
        Apply consistent format to towns and unspecified groups.

        Args:
            reporting_towns: List of one or more towns
            registration_towns: List of non-reporting registration towns (if any)
            has_unspecified_group: True if unit contains unspecified group, else False

        Returns:
            list: Reporting towns with standard formatting applied.

        Examples:
            >>> ReportingUnit._format_reporting_towns(['LEXINGTON', 'SPRING LAKE TWPS'], [], False)
            ['LEXINGTON', 'SPRING LAKE TWP']
            
            >>> ReportingUnit._format_reporting_towns(['FRANKLIN', 'TWPS'], [], True)
            ['FRANKLIN', 'UNSPECIFIED FRANKLIN TWPS']
            
            >>> ReportingUnit._format_reporting_towns(['PENOBSCOT TWPS'], ['MILLINOCKET'], True)
            ['UNSPECIFIED MILLINOCKET TWPS [PEN]']
            
            >>> ReportingUnit._format_reporting_towns(['BENEDICTA TWP', 'TWPS'], [], True)
            ['BENEDICTA TWP', 'UNSPECIFIED BENEDICTA TWP TWPS']
        """
        reporting = [
            ReportingUnit._format_plural(town, has_unspecified_group)
            for town in reporting_town_names
        ]
        
        if has_unspecified_group:
            return ReportingUnit._name_unspecified_group(reporting, registration_town_names)
        else:
            return reporting

    @staticmethod    
    def _format_plural(town: str, has_unspecified_group: bool) -> str:
        """
        Correct errors of pluralization in town or group names.

        After this function is used, the presence or absence of a plural in a town name
        reliably indicates whether it is an unspecified group.
        """  
        if has_unspecified_group:
            if town.startswith(SINGULAR):
                return SINGULAR_PATTERN.sub(PLURAL, town)
            else:
                # Pluralization errors here are idiosyncratic and rare
                # Need to be handled by overrides
                return town
        else:
            return PLURAL_PATTERN.sub(SINGULAR, town)

    @staticmethod
    def _format_unspecified_group(group_name: str) -> str:
        """
        Apply special format to unspecified groups that include a county.
        """
        return MULTI_COUNTY_PATTERN.sub(MULTI_COUNTY_FORMAT, group_name)
        
    @staticmethod
    def _name_unspecified_group(
            reporting_town_names: List[str], 
            registration_town_names: List[str]) -> List[str]:
        """
        Label unspecified groups with their reporting town and a standard 'unspecified' flag.
        
        This method is only applied to units confirmed to contain an unspecified group with 
        `ReportingUnit.has_unspecified_group`.
        
        Args:
            reporting_town_names: List of reporting town names from `ResultString`
            registration_town_names: List of registration town names from `ResultString`

        Examples:
            >>> ReportingUnit._name_unspecified_group(['GREENVILLE', 'PIS', 'SOM TWPS'], [])
            ['GREENVILLE', 'UNSPECIFIED GREENVILLE TWPS [PIS]', 'UNSPECIFIED GREENVILLE TWPS [SOM]']

            >>> ReportingUnit._name_unspecified_group(['PIS', 'SOM TWPS'], ['GREENVILLE'])
            ['UNSPECIFIED GREENVILLE TWPS [PIS]', 'UNSPECIFIED GREENVILLE TWPS [SOM]']

            >>> ReportingUnit._name_unspecified_group(['GREENVILLE PIS', 'SOM TWPS'], [])
            ['UNSPECIFIED GREENVILLE TWPS [PIS]', 'UNSPECIFIED GREENVILLE TWPS [SOM]']
            
            >>> ReportingUnit._name_unspecified_group(['MILLINOCKET PIS TWPS', 'MILLINOCKET PEN TWPS'], [])
            ['UNSPECIFIED MILLINOCKET TWPS [PIS]', 'UNSPECIFIED MILLINOCKET TWPS [PEN]']

            >>> ReportingUnit._name_unspecified_group(['FRANKLIN', 'TWPS'], [])
            ['FRANKLIN', 'UNSPECIFIED FRANKLIN TWPS']
            
            >>> ReportingUnit._name_unspecified_group(['FRANKLIN TWPS'], [])
            ['UNSPECIFIED FRANKLIN TWPS']

            >>> ReportingUnit._name_unspecified_group(['GREENVILLE', 'PISCATAQUIS TWPS', 'SAPLING TWP'], [])
            ['GREENVILLE', 'UNSPECIFIED GREENVILLE TWPS [PIS]', 'SAPLING TWP']
            
            >>> ReportingUnit._name_unspecified_group(['GREENVILLE', 'SAPLING TWP', 'TOMHEGAN TWP', 'PIS TWPS'], [])
            ['GREENVILLE', 'SAPLING TWP', 'TOMHEGAN TWP', 'UNSPECIFIED GREENVILLE TWPS [PIS]']
            
            >>> ReportingUnit._name_unspecified_group(['EAST MACHIAS', 'TWPS'], [])
            ['EAST MACHIAS', 'UNSPECIFIED EAST MACHIAS TWPS']

            >>> ReportingUnit._name_unspecified_group(['MEDWAY TWPS', 'WOODVILLE TWPS'], [])
            ['UNSPECIFIED MEDWAY TWPS', 'UNSPECIFIED WOODVILLE TWPS']

            >>> ReportingUnit._name_unspecified_group(['MILLINOCKET PENOBSCOT TWPS', 'PISCATAQUIS TWPS'], [])
            ['UNSPECIFIED MILLINOCKET TWPS [PEN]', 'UNSPECIFIED MILLINOCKET TWPS [PIS]']
        """
        all_names = [*registration_town_names, *reporting_town_names]

        def _make_regtown():
            first_town = all_names[0]
            multi_county = (
                MULTI_COUNTY_PATTERN.fullmatch(first_town)
                or PARTIAL_GROUP_PATTERN_REGTOWN.fullmatch(first_town)
            )
            if multi_county:
                return multi_county.group('regtown')
            disallowed = [*COUNTY_CODES, UNSPECIFIED_FLAG]
            regtown_tokens = [t for t in first_town.split() if t not in disallowed]
            return ' '.join(regtown_tokens)

        proposed_regtown = _make_regtown()

        def _needs_host(town):
            return (
                town == UNSPECIFIED_FLAG
                or town in COUNTY_CODES
                or bool(PARTIAL_GROUP_PATTERN_COUNTY.match(town))
            )

        def _make_name(town):
            name_tokens = [
                STANDARD_FLAG,
                proposed_regtown if _needs_host(town) and proposed_regtown not in town else None,
                town,
                UNSPECIFIED_FLAG if UNSPECIFIED_FLAG not in town else None
            ]
            unformatted = ' '.join([token for token in name_tokens if token])
            group_name = ReportingUnit._format_unspecified_group(unformatted)
            return group_name

        is_group_token = [
            True if UNSPECIFIED_FLAG in town
            else False if town == proposed_regtown
            else False if proposed_regtown not in MULTI_COUNTY_REGISTRATION_TOWNS
            else True if town in COUNTY_CODES
            else True if PARTIAL_GROUP_PATTERN_REGTOWN.match(town)
            else False
            for town in reporting_town_names
        ]
        
        formatted_tokens = [
            _make_name(token) if needs_action else token
            for token, needs_action in zip(reporting_town_names, is_group_token)
        ]
        
        return formatted_tokens
    
    @staticmethod
    def _classify_fragment(fragment_name: str) -> Type[ResultGeo]:
        """
        Return correct ResultGeo child class for a reporting towns string fragment.
        """
        if is_unnamed_township(fragment_name):
            return UnnamedTownship
        elif UNSPECIFIED_FLAG in fragment_name:
            return UnspecifiedGroup
        else:
            return NamedTownship
        
    @staticmethod
    def _deduplicate(towns: list[ResultGeo]):
        seen, unique, duplicates = set(), [], []
        for town in towns:
            if town.identity in seen:
                duplicates.append(town)
            else:
                seen.add(town.identity)
                unique.append(town)
        return unique, duplicates