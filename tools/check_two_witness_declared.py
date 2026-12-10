#!/usr/bin/env python3
import json, sys
sys.path.insert(0, "tools")
import two_witnesses

def main():
    units = two_witnesses.build_units()
    actual = {}
    for u in units:
        if u["outcome"] == "nota":
            actual[(u["edition"], u["article"])] = u

    with open("data/two-witness-declared.json", encoding="utf-8") as f:
        declared = json.load(f)["declared"]

    declared_keys = {(d["edition"], d["article"]) for d in declared}
    failures = False

    for d in declared:
        key = (d["edition"], d["article"])
        if key not in actual:
            u = next((x for x in units if x["edition"] == key[0] and x["article"] == key[1]), None)
            if u is not None:
                print(f"FAIL declared {key[0]} article {key[1]} is not a nota")
                print("witness_a: " + u["text_a"])
                print("witness_b: " + u["text_b"])
            else:
                print(f"FAIL declared {key[0]} article {key[1]} not found")
            failures = True

    for key, u in actual.items():
        if key not in declared_keys:
            print(f"FAIL nota {key[0]} article {key[1]} is not declared")
            print("witness_a: " + u["text_a"])
            print("witness_b: " + u["text_b"])
            failures = True

    if failures:
        sys.exit(1)

    total = len(units)
    identical = sum(1 for u in units if u["outcome"] == "identica")
    noted = sum(1 for u in units if u["outcome"] == "nota")
    print(f"total {total}, identical {identical}, noted {noted}")

if __name__ == "__main__":
    main()
