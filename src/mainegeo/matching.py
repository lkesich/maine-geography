"""This module generates or loads a database of Maine town names and their
aliases, and provides a function for matching.
"""

__docformat__ = 'google'

__all__ = [
    'TownReference',
    'TownDatabase',
    'get_town_database'
]

from dataclasses import dataclass
from functools import cached_property
from typing import List, Dict, Optional, ClassVar
from pathlib import Path
import json
import threading
import yaml
from mainegeo.paths import TOWNSHIPS_JSON, TOWNSHIPS_YAML
from mainegeo.entities import (County, Cousub, TownType)
from mainegeo.townships import (
    clean_code,
    clean_town,
    strip_suffix,
    strip_region,
    toggle_suffix,
    extract_alias
)

_YamlLoader = getattr(yaml, 'CSafeLoader', yaml.SafeLoader)

class _YamlDumper(yaml.SafeDumper):
    """
    SafeDumper that always quotes strings made only of digits.

    PyYAML follows YAML 1.1, where a code like 07801 is not a valid number, so it
    would write the string unquoted. YAML 1.2 readers parse that as the integer
    7801 and lose the leading zero. Quoting keeps geocodes as strings for every
    reader, and keeps `TownDatabase.save_to_yaml` output identical to the shipped
    townships.yaml.
    """

def _represent_str(dumper: yaml.SafeDumper, value: str) -> yaml.ScalarNode:
    style = "'" if value.isdigit() else None
    return dumper.represent_scalar('tag:yaml.org,2002:str', value, style=style)

_YamlDumper.add_representer(str, _represent_str)

class MatchError(Exception):
    def __init__(self, message):
        super().__init__(message)

@dataclass
class TownReference:
    name: str
    geocode: str
    gnis_id: int
    town_type: TownType
    county: County
    cousub: Cousub
    aliases: List[str]
    processed: Optional[bool] = False

    def __post_init__(self):
        if not self.processed:
            self._clean_aliases()
            self._infer_aliases()
            self.processed = True

    def _clean_aliases(self):
        aliases = sum(self.aliases, [])
        aliases = map(str.upper, filter(None, aliases))
        self.aliases = list(set(aliases))
        
    def _infer_aliases(self):
        aliases = self.aliases
        
        aliases.extend(list(map(clean_code, aliases)))
        aliases.extend(list(map(clean_town, aliases)))
        aliases.extend(list(map(strip_suffix, aliases)))
        aliases.extend(list(map(strip_region, aliases)))
        aliases.extend(list(map(strip_region, aliases))) # 2x

        township_aliases = filter(None, map(extract_alias, aliases))
        aliases.extend(list(township_aliases))

        if self.town_type in (TownType.UNORGANIZED, TownType.ISLAND):
            aliases.extend(list(map(toggle_suffix, aliases)))
        
        self.aliases = list(set(aliases))
        self.aliases.sort()
        
    def to_dict(self):
        return {
            'name': self.name,
            'geocode': self.geocode,
            'town_type': self.town_type.value,
            'gnis_id': self.gnis_id,
            'county': {
                'fips': self.county.fips,
                'name': self.county.name,
                'code': self.county.code
            },
            'cousub' : {
                'geocode': self.cousub.geocode,
                'name': self.cousub.name,
                'basename': self.cousub.basename,
                'geoclass': self.cousub.geoclass
            },
            'aliases': self.aliases
        }
        
    def to_json(self):
        return json.dumps(self.to_dict())
        
    @staticmethod
    def json_object_hook(json_record, processed = False):
        return TownReference(
            name = json_record['town'],
            geocode = json_record['town_geocode'],
            gnis_id = json_record['gnis_id'],
            town_type = TownType(json_record['geotype']),
            county = County(
                fips = json_record['county_fips'], 
                name = json_record['county_name'],
                code = json_record['sos_county']
            ),
            cousub = Cousub(
                geocode = json_record['cousub_geocode'],
                name = json_record['cousub_name'],
                basename = json_record['cousub_basename'],
                geoclass = json_record['classfp']
            ),
            aliases = [
                [
                    json_record['maine_gis_name'],
                    json_record['town'],
                    json_record['cousub_basename'],
                    json_record['voting_name'],
                    json_record['tribal_name']
                ],
                json_record['gnis_variants'],
                json_record['historical_names'],
                json_record['misspellings'],
                json_record['islands'],
                json_record['villages']
            ],
            processed = processed
        )
        
@dataclass(frozen=True)
class TownAlias:
    """ A lightweight frozen container holding the minimum elements required for matching.
    """
    name: str
    county_fips: Optional[int] = None

@dataclass
class TownDatabase:
    data: List[TownReference] = None
    processed: bool = False
    
    YAML_PATH: ClassVar[Path] = TOWNSHIPS_YAML
    JSON_PATH: ClassVar[Path] = TOWNSHIPS_JSON
    
    def __post_init__(self):
        if self.processed is False:
            self._process_data()
            self._validate_data()

    @classmethod
    def build(cls):
        file_path = cls.YAML_PATH    
        # first call
        if Path(file_path).exists():
            return cls.load_from_yaml(file_path)
        # subsequent calls
        else:
            towndb = cls.create_from_raw_data()
            towndb.save_to_yaml(file_path)
            return towndb

    @classmethod
    def create_from_raw_data(cls, json_path: Path = None):
        import json
        
        if json_path is None:
            json_path = cls.JSON_PATH
            
        with open(json_path) as file:
            towns = json.load(file, object_hook = TownReference.json_object_hook)
            return cls(towns, processed = False)
    
    @classmethod
    def load_from_yaml(cls, file_path = None):
        file_path = file_path or cls.YAML_PATH
         
        with open(file_path, 'r') as f:
            data = yaml.load(f, Loader = _YamlLoader)
            towns = []
            
            for yml in data['towns']:
                town = TownReference(
                    name = yml['name'],
                    geocode = yml['geocode'],
                    gnis_id = yml['gnis_id'],
                    town_type = TownType(yml['town_type']),
                    county = County(
                        fips = yml['county']['fips'], 
                        name = yml['county']['name'],
                        code = yml['county']['code']
                    ),
                    cousub = Cousub(
                        geocode = yml['cousub']['geocode'],
                        name = yml['cousub']['name'],
                        basename = yml['cousub']['basename'],
                        geoclass = yml['cousub']['geoclass']
                    ),
                    aliases = yml['aliases'],
                    processed = True
                )
                towns.append(town)
            
            return cls(towns, processed = True)
        
    def save_to_yaml(self, file_path = None):
        file_path = file_path or self.YAML_PATH
        
        serializable_data = {
            'towns': [
                town.to_dict() for town in self.data
            ]
        }

        file_path.parent.mkdir(parents = True, exist_ok = True)
        
        with open(file_path, 'w') as f:
            yaml.dump(
                serializable_data,
                f,
                Dumper = _YamlDumper,
                sort_keys = False,
                allow_unicode = True
            )

    def _process_data(self):
        if self.data is not None:
            self._remove_duplicate_aliases()
            self.data.sort(key=lambda x: x.name)
            self.processed = True

    def _validate_data(self):
        geocodes = [town.geocode for town in self.data]
        if not all(geocodes):
            raise ValueError("Missing geocodes in source data")
        elif len(geocodes) != len(set(geocodes)):
            raise ValueError("Non-unique geocodes in source data")

    def _remove_duplicate_aliases(self):
        for town in self.data:
            town.aliases = [
                alias_name for alias_name in town.aliases
                if TownAlias(alias_name, town.county.fips) in self.alias_lookup.keys()
            ]

    @cached_property
    def _suggested_aliases(self) -> List[TownAlias]:
        all = []
        for town in self.data:
            for alias_name in town.aliases:
                all.append(TownAlias(alias_name))
                all.append(TownAlias(alias_name, town.county.fips))
        return all
    
    @cached_property
    def _unique_aliases(self) -> List[TownAlias]:
        counts = {}
        for alias in self._suggested_aliases:
            counts[alias] = counts.get(alias, 0) + 1
        return [alias for alias, count in counts.items() if count == 1]
    
    @cached_property
    def alias_lookup(self) -> Dict[TownAlias, TownReference]:
        records = {}
        for town in self.data:
            canonical = town.name.upper()
            
            for alias_name in town.aliases:
                state_alias = TownAlias(alias_name)
                county_alias = TownAlias(alias_name, town.county.fips)
                
                for alias in (state_alias, county_alias):
                    if alias in self._unique_aliases or alias_name == canonical:
                        records[alias] = town
        return records
            
    def search(self, **kwargs) -> List[TownReference]:
        return [
            town for town in self.data
            if all(getattr(town, k) == v for k, v in kwargs.items())
        ]
            
    def match(
        self,
        town: str,
        county_fips: int = None,
        cleaned: bool = False,
        strict: bool = False
    ) -> TownReference:
        """
        Clean and match a town name to the alias database and return the `TownReference` object.
        
        For faster matches on already clean data, 
        pass `cleaned = True` to match without cleaning.

        Args:
            town: A single town or township name
            county_fips: Integer code for county. If used, will improve match rate.
            cleaned: True if the town name is already clean, False if it should be cleaned.
            strict: True if exception should be raised when a match fails

        Examples:
            >>> towndb = TownDatabase.build()
            >>> towndb.match('Cross Lake Twp (T17 R5)').name
            'Cross Lake Twp'
            >>> towndb.match('Prentiss Twp', cleaned = True) is None
            True
            >>> towndb.match('Prentiss Twp', county_fips = 19, cleaned = True).name
            'Prentiss Twp T7 R3 NBPP'
            >>> towndb.match('TA R8 & R9 WELS', cleaned = True).name
            'Long A Twp'
        """
        town_name = town.upper() if cleaned else clean_town(town.upper())

        def lazy_get_code(unmatched_town: str):
            township_code = clean_code(unmatched_town)
            if township_code != unmatched_town:
                return township_code
            
        def lazy_get_alias(unmatched_town: str):
            township_alias = extract_alias(unmatched_town)
            if township_alias != unmatched_town:
                return township_alias
        
        # lazy evaluation
        names = [
            lambda: town_name,
            lambda: lazy_get_code(town_name),
            lambda: lazy_get_alias(town_name)
        ]

        for get_name in names:
            name = get_name()
            if name:           
                state_alias = TownAlias(name)
                state_match = self.alias_lookup.get(state_alias)
                
                if state_match:
                    return state_match
                
                if county_fips is None:
                    continue

                county_alias = TownAlias(name, county_fips)
                county_match = self.alias_lookup.get(county_alias)

                if county_match:
                    return county_match
                
        if strict:
            message = f'No match found for {town}.'
            raise MatchError(message = message)
            
    def canonical_name(self, town: str, county_fips: int = None, cleaned: bool = False) -> str:
        """
        Match a town to the alias database and return the canonical name only.
        
        Convenience method; equivalent to `TownDatabase.build().match(...).name`.
        
        For faster matches on already clean data, 
        pass `cleaned = True` to match without cleaning.

        Args:
            town: A single town or township name
            county_fips: Integer code for county. If used, will improve match rate.
            cleaned: True if the town name is already clean, False if it should be cleaned.

        Examples:
            >>> towndb = TownDatabase.build()
            >>> towndb.canonical_name('Cross Lake Twp (T17 R5)')
            'Cross Lake Twp'
            >>> towndb.canonical_name('Soldiertown Twp') is None
            True
            >>> towndb.canonical_name('Soldiertown Twp', county_fips = 25)
            'Soldiertown Twp T2 R3 NBKP'
        """
        match = self.match(town, county_fips, cleaned = cleaned)
        if match:
            return match.name

_town_database: Optional[TownDatabase] = None
_town_database_lock = threading.Lock()

def get_town_database() -> TownDatabase:
    """
    Return the shared `TownDatabase`, building it on first use.

    Safe to call from multiple threads: the database is built once, and every
    caller receives the same instance.

    Examples:
        >>> get_town_database() is get_town_database()
        True
    """
    global _town_database
    if _town_database is None:
        with _town_database_lock:
            if _town_database is None:
                towndb = TownDatabase.build()
                towndb.alias_lookup  # finish lazy setup before other threads can see it
                _town_database = towndb
    return _town_database