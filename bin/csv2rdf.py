import argparse
import csv
import hashlib
import json
import logging
import sys
from collections import Counter, defaultdict
from datetime import datetime

from rdflib import DCTERMS, BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.namespace import ORG, RDF, RDFS, SKOS, XSD, DefinedNamespace

LOG = logging.getLogger(__name__)
logging.basicConfig(level=logging.DEBUG)

# ANGELEGT_AM,TATZEIT_ANFANG_DATUM,TATZEIT_ANFANG_STUNDE,TATZEIT_ENDE_DATUM,TATZEIT_ENDE_STUNDE,LOR,SCHADENSHOEHE,VERSUCH,ART_DES_FAHRRADS,DELIKT,ERFASSUNGSGRUND

EXPECTED_STRUCTURE = [
    "ANGELEGT_AM",
    "TATZEIT_ANFANG_DATUM",
    "TATZEIT_ANFANG_STUNDE",
    "TATZEIT_ENDE_DATUM",
    "TATZEIT_ENDE_STUNDE",
    "LOR",
    "SCHADENSHOEHE",
    "VERSUCH",
    "ART_DES_FAHRRADS",
    "DELIKT",
    "ERFASSUNGSGRUND"
]

with open("data/mapping/crime_types.json", encoding="utf-8") as f:
    CRIME_TYPE_MAPPING = json.load(f)

with open("data/mapping/bike_types.json", encoding="utf-8") as f:
    BIKE_TYPE_MAPPING = json.load(f)


# Namespaces
BERLIN_BASE = Namespace("https://berlin.github.io/")
BO_BASE = Namespace("https://berlinonline.github.io/")

BT = Namespace(f"{BERLIN_BASE}lod-bicycle_theft/")
BTTHEFT = Namespace(f"{BT}theft/")
BTSET = Namespace(f"{BT}set/")

BLNAL = Namespace(f"{BERLIN_BASE}lod-vocabulary/blnal/")
LORVOC = Namespace(f"{BERLIN_BASE}lod-vocabulary/lorunits/")
LOR = Namespace(f"{BO_BASE}lod-berlin-lor/")

class CUBE(DefinedNamespace):
    Constraint: URIRef
    Cube: URIRef
    KeyDimension: URIRef
    MeasureDimension: URIRef
    Observation: URIRef
    ObservationSet: URIRef
    Undefined: URIRef
    observation: URIRef
    observationConstraint: URIRef
    observationSet: URIRef
    observedBy: URIRef

    _NS = Namespace("https://cube.link/")

class CRIMEVOC(DefinedNamespace):
    PKSKey: URIRef
    hasAmountOfDamage: URIRef
    hasCrimeType: URIRef
    wasAttempted: URIRef

    pks_xxxxxx: URIRef
    pks_3xxx00: URIRef
    pks_3xx300: URIRef
    pks_340300: URIRef
    pks_350x00: URIRef
    pks_4xxx00: URIRef
    pks_4xx300: URIRef
    pks_440300: URIRef
    pks_450x00: URIRef

    _NS = Namespace('https://berlin.github.io/lod-vocabulary/crimevoc/')

class BTVOC(DefinedNamespace):
    BicycleTheftEvent: URIRef
    
    hasBicycleType: URIRef
    
    bicycle: URIRef
    bmxBike: URIRef
    cargoBike: URIRef
    cityBike: URIRef
    dutchBicycle: URIRef
    foldingBike: URIRef
    kidsBike: URIRef
    mensBike: URIRef
    mountainBike: URIRef
    racingBike: URIRef
    trekkingBike: URIRef
    variousBikes: URIRef
    womensBike: URIRef

    _NS = Namespace(f"{BT}vocab/")


def parse_args():
    parser = argparse.ArgumentParser(
        description="Convert fahrraddiebstahl.csv to RDF"
    )

    parser.add_argument(
        "input",
        help="Path to the input CSV file"
    )

    return parser.parse_args()

def convert_german_date(german_date: str) -> str:
    """Convenience function to convert a German date string (DD.MM.YYYY) to
    an ISO8601 string (YYYY-MM-DD).

    Args:
        german_date (str): The German date string

    Returns:
        str: The ISO8601 string
    """
    # TODO: this should move to a library of helper functions, can be used elsewhere
    parsed_date = datetime.strptime(german_date.strip(), '%d.%m.%Y').date()
    return parsed_date.isoformat()

def pad_time(time_string) -> str:
    """Accept a partial time string of either "HH", "HH:MM" or "HH:MM:SS".
    Return a complete time string by padding the missing parts with "00".

    Args:
        time_string (_type_): the partial time string

    Returns:
        str: the complete time string
    """
    # TODO: this should move to a library of helper functions, can be used elsewhere
    format = {
        0: "%H",
        1: "%H:%M",
        2: "%H:%M:%S",
    }[time_string.count(":")]
    return str(datetime.strptime(time_string, format).time())

def booleanize(value: str, truthy: str, falsy: str) -> bool:
    # TODO: this should move to a library of helper functions, can be used elsewhere
    if value == truthy:
        return True
    if value == falsy:
        return False
    raise ValueError(f"{value} must be either '{truthy}' or '{falsy}'.")

def standard_row_hash(row: dict, hash_columns, delimiter: str = "-") -> str:
    """Generate a hash value for a `row` by concatenating the row's values for
    each column in `hash_columns`, delimited by `delimiter`, then computing
    a blake2b over the resulting string.

    Args:
        row (dict): the row to compute the hash for
        hash_columns (bool): the column names to use for the hash
        delimiter (str, optional): the delimiter for concatenating the values
        . Defaults to "-".

    Returns:
        str: the computed hash
    """
    # delimiter prevents ambiguities such as ("ab", "c") and ("a", "bc").
    value = delimiter.join(row[column] for column in hash_columns)
    hash_value = hashlib.blake2b(
        value.encode("utf-8"),
        digest_size=8
    ).hexdigest()
    return hash_value


def parse_stolen_goods(text: str) -> list[str]:
    """Parse a semicolon-separate list of stolen goods. Complication:
    Some elements are comma-separated lists themselves. I'm assuming that's
    an entry error, but its a very prominent one.
    Raise a ValueError if input is empty or "unbekannt".

    Args:
        text (str): the input list string

    Returns:
        list[str]: the output list
    """
    if not text or text == "unbekannt":
        raise ValueError(f" '{text}' cannot be parsed into a list of goods.")

    # annoying corner cases:
    # "Navigationssystem (Einbaugerät, fest)"
    # "Navigationssystem (Handgerät, mobil)"

    # handle annoying corner cases:
    # this is super inefficient, but I don't care
    # it's a data entry problem that should be fixed at the source, then I can remove this code here and
    # just split once by ;
    text = text.replace(", fest", "| fest")
    text = text.replace(", mobil", "| mobil")

    # split by ;
    elements = [element.strip() for element in text.split(';')]

    # nested list:
    elements = [[item.strip() for item in element.split(',')] for element in elements]
    # flattened list:
    flattened = [*sublist for sublist in elements]

    # handle annoying corner cases:
    flattened = [element.replace("| fest", ", fest") for element in flattened]
    flattened = [element.replace("| mobil", ", mobil") for element in flattened]

    return flattened

def main():
    args = parse_args()

    graph = Graph()

    with open(args.input, newline="", encoding="utf-8-sig") as infile:
        reader = csv.DictReader(infile)

        if reader.fieldnames is None:
            sys.exit("Error: input file has no header.")

        if EXPECTED_STRUCTURE != reader.fieldnames:
            LOG.warning(f" header of {args.input} is not equal to {EXPECTED_STRUCTURE}!")

        # Calculate the hash for each row.
        hashes = []
        # hash on everything
        hash_columns = EXPECTED_STRUCTURE
        rows = list(reader)
        
        for row in rows:
            hash_value = standard_row_hash(row, hash_columns)
            hashes.append(hash_value)

        # Determine which hashes occur more than once.
        hash_counts = Counter(hashes)
        # Keep track of the current occurrence of duplicate hashes.
        duplicate_counters = defaultdict(int)

        for index, (row, hash_value) in enumerate(zip(rows, hashes)):
            if hash_counts[hash_value] > 1:
                counter = duplicate_counters[hash_value]
                duplicate_counters[hash_value] += 1

                row_id = f"{hash_value}-{counter:02d}"
            else:
                row_id = hash_value

            theft_res = BTTHEFT[row_id]
            graph.add( (theft_res, RDF.type, CUBE.Observation) )
            graph.add( (theft_res, RDF.type, BTVOC.BicycleTheftEvent) )
            LOG.info(f" {index}: {theft_res}")

            creation_date = convert_german_date(row['ANGELEGT_AM'])
            graph.add( (theft_res, DCTERMS.created, Literal(creation_date, datatype=XSD.date)) )

            start_date = convert_german_date(row['TATZEIT_ANFANG_DATUM'])
            graph.add( (theft_res, BLNAL.hasStartDate, Literal(start_date, datatype=XSD.date)) )
            year = start_date.split('-')[0]
            graph.add( (BTSET[f'os_{year}'], CUBE.observation, theft_res) )

            try:
                start_time = row['TATZEIT_ANFANG_STUNDE'].strip()
                padded_start_time = pad_time(start_time)
                property = BLNAL.hasStartTime
                graph.add( (theft_res, property, Literal(padded_start_time, datatype=XSD.time)) )
            except ValueError as e:
                LOG.warning(f" '{start_time}' is not a valid time string, leaving {property} empty: {e}")

            try:
                end_date = row['TATZEIT_ENDE_DATUM'].strip()
                iso_start_date = convert_german_date(end_date)
                property = BLNAL.hasEndDate
                graph.add( (theft_res, property, Literal(iso_start_date, datatype=XSD.date)) )
            except ValueError as e:
                LOG.warning(f" '{end_date}' is not a valid date string, leaving {property} empty: {e}")

            try:
                end_time = row['TATZEIT_ENDE_STUNDE'].strip()
                padded_end_time = pad_time(end_time)
                property = BLNAL.hasEndTime
                graph.add( (theft_res, property, Literal(padded_end_time, datatype=XSD.time)) )
            except ValueError as e:
                LOG.warning(f" '{end_time}' is not a valid time string, leaving {property} empty: {e}")

            lor_string = row['LOR'].strip()
            lor_res = LOR[f'plr_{lor_string}']
            graph.add( (theft_res, LORVOC.lorRef, lor_res) )

            damages = row['SCHADENSHOEHE']
            graph.add( (theft_res, CRIMEVOC.hasAmountOfDamage, Literal(damages, datatype=XSD.int)) )

            try:
                attempted = row['VERSUCH'].strip()
                property = CRIMEVOC.wasAttempted
                graph.add( (theft_res, property, Literal(booleanize(attempted, "Ja", "Nein"), datatype=XSD.boolean)) )
            except ValueError as e:
                LOG.warning(f" '{attempted}' cannot be converted to a boolean, leaving {property} empty: {e}")

            try:
                bicycle_type = row["ART_DES_FAHRRADS"].strip()
                bicycle_code = BIKE_TYPE_MAPPING[bicycle_type]
                property = BTVOC.hasBicycleType
                graph.add( (theft_res, property, BTVOC[bicycle_code]) )
            except KeyError as e:
                LOG.warning(f" '{bicycle_type}' not found in bicycle type mapping: {e}")

            try:
                crime_type = row["ERFASSUNGSGRUND"].strip()
                crime_code = CRIME_TYPE_MAPPING[crime_type]
                property = CRIMEVOC.hasCrimeType
                graph.add( (theft_res, property, CRIMEVOC[crime_code]) )
            except KeyError as e:
                LOG.warning(f" '{crime_type}' not found in crime type mapping: {e}")

    graph.bind('blnal', BLNAL)
    graph.bind('cube', CUBE)
    graph.bind('bt', BT)
    graph.bind('bttheft', BTTHEFT)
    graph.bind('btset', BTSET)
    graph.bind('btvoc', BTVOC)
    graph.bind('crimevoc', CRIMEVOC)
    graph.bind('lor', LOR)
    graph.bind('lorvoc', LORVOC)

    # Write Turtle to stdout
    print(graph.serialize(format="turtle"))
    
if __name__ == "__main__":
    main()