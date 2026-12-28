"""Report missing Chinese descriptions by stable ID. Never import published prose."""

import sys
from catalog import CATALOG, load_yaml
from zh_localization import LOCALE, load_locale, validate_locale


def missing(selection, locale):
    existing = locale.get("descriptions", {})
    return sorted({item["registry_id"] for section in selection["sections"]
                   for item in section.get("items", [])} - existing.keys())


def main():
    selection = load_yaml(CATALOG)
    if not LOCALE.exists():
        with LOCALE.open("x", encoding="utf-8") as stream:
            stream.write("schema: awesome-zh/v1\ngroups: {}\nsections: {}\ndescriptions: {}\n")
    locale = load_locale(LOCALE)
    for rid in missing(selection, locale):
        print("Needs Chinese review:", rid)
    errors = validate_locale(selection, locale, strict=True)
    for message in errors:
        print(message)
    print(f"Chinese review issues: {len(errors)}")
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
