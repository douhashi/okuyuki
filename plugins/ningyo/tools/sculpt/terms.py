"""Reads the model version, the author names and the terms of use that go into the VRM from the project settings. Runs on standard Python only.

The location and the format are described in docs/sculpting.md#export-toolssculptvrmpy. Missing items are not filled with defaults, so that no VRM ships with the wrong author or terms of use.
"""

import json
import sys

from places import PROJECT


def text(value):
    return isinstance(value, str) and value.strip() != ""


def texts(value):
    return isinstance(value, list) and value != [] and all(map(text, value))


def one_of(*words):
    return lambda value: value in words, "one of " + ", ".join(words)


LICENSE = "https://vrm.dev/licenses/1.0/"
FLAG = (lambda value: isinstance(value, bool), "true or false")
# For each item, the function that checks the value and a description of the allowed values. The names and choices are those of VRMC_vrm.meta in VRM 1.0, and they are written to the VRM in this order
ITEMS = {
    "version": (text, "a non-empty string that states the version of this model"),
    "authors": (texts, "an array of one or more non-empty names"),
    "licenseUrl": (lambda value: value == LICENSE, LICENSE),  # The viewer and the capture tools refuse to load a VRM with any other URL
    "avatarPermission": one_of("onlyAuthor", "onlySeparatelyLicensedPerson", "everyone"),
    "allowExcessivelyViolentUsage": FLAG,
    "allowExcessivelySexualUsage": FLAG,
    "commercialUsage": one_of("personalNonProfit", "personalProfit", "corporation"),
    "allowPoliticalOrReligiousUsage": FLAG,
    "allowAntisocialOrHateUsage": FLAG,
    "creditNotation": one_of("required", "unnecessary"),
    "allowRedistribution": FLAG,
    "modification": one_of("prohibited", "allowModification", "allowModificationRedistribution"),
}


# Settings shared by all characters. Besides the terms of use, it can have the name that goes into generator of the exported files
COMMON = PROJECT / "characters/vrm-meta.json"


def read(path):
    """One settings file. If it does not exist, it counts as empty. Missing items are checked after the files are combined."""
    if not path.exists():
        return {}
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as e:
        sys.exit(f"✗ cannot read {path} as JSON: {e}")
    if not isinstance(items, dict):
        sys.exit(f"✗ {path} does not contain an object with items ({{ … }})")
    if unknown := [item for item in items if item not in ITEMS and not (path == COMMON and item == "generator")]:
        sys.exit(f"✗ {path} has unknown items: {', '.join(unknown)}")
    return items


def generator():
    """The project name that goes into generator of the exported files. tools/motion/vrma.ts reads the same item."""
    name = read(COMMON).get("generator", "ningyo")
    if not text(name):
        sys.exit(f"✗ generator in {COMMON}: {json.dumps(name, ensure_ascii=False)} cannot be used. Make it a non-empty string, or remove the item")
    return name


def meta(name, folder):
    """The content of VRMC_vrm.meta. name is the display name, and folder is the name of the folder in characters/. If the settings have a mistake, show the items and stop."""
    generator()  # Stop before the modeling, not just before the export
    paths = [COMMON, PROJECT / "characters" / folder / "vrm-meta.json"]
    common, mine = map(read, paths)
    items = common | mine
    where = f"{paths[0]} (shared) or {paths[1]} (this character only)"
    if missing := [item for item in ITEMS if item not in items]:
        sys.exit(f"✗ items are missing from the VRM version, author names and terms of use: {', '.join(missing)}\n  write them in {where}")
    if wrong := [f"  {item}: {json.dumps(items[item], ensure_ascii=False)} cannot be used. Use {how}" for item, (fits, how) in ITEMS.items() if not fits(items[item])]:
        sys.exit("\n".join(["✗ the VRM version, author names and terms of use have values that cannot be used", *wrong, f"  fix {where}"]))
    return {"name": name} | {item: items[item] for item in ITEMS}
