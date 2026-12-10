#!/usr/bin/env python3
import json, sys
sys.path.insert(0, "tools")
import two_witnesses

def fail(msg):
    print("FAIL " + msg)
    sys.exit(1)

def main():
    units = two_witnesses.build_units()
    with open("data/two-witness-declared.json", encoding="utf-8") as f:
        data = json.load(f)
    declared = data.get("declared", [])
    baseline = data.get("baseline", {})

    actual_notes = {(u["edition"], u["article"]) for u in units if u["outcome"] == "nota"}
    declared_keys = {(d["edition"], d["article"]) for d in declared}

    for key in sorted(actual_notes - declared_keys):
        u = next((u for u in units if (u["edition"], u["article"]) == key), None)
        if u is not None:
            print(f"FAIL undeclared nota {key[0]} article {key[1]}")
            print("witness_a: " + u["text_a"])
            print("witness_b: " + u["text_b"])
        else:
            print(f"FAIL undeclared nota {key[0]} article {key[1]} not found")
        sys.exit(1)

    for d in declared:
        key = (d["edition"], d["article"])
        if key not in actual_notes:
            u = next((u for u in units if (u["edition"], u["article"]) == key), None)
            if u is None:
                fail(f"declared {key[0]} article {key[1]} not found")
            else:
                print(f"FAIL declared {key[0]} article {key[1]} is not a nota")
                print("witness_a: " + u["text_a"])
                print("witness_b: " + u["text_b"])
            sys.exit(1)

    editions = sorted({u["edition"] for u in units})
    for ed in editions:
        if ed not in baseline:
            fail(f"missing baseline for {ed}")
        identica = sum(1 for u in units if u["edition"] == ed and u["outcome"] == "identica")
        if identica < baseline[ed]:
            fail(f"identica count for {ed} is {identica}, below baseline {baseline[ed]}")

    for ed in editions:
        total = sum(1 for u in units if u["edition"] == ed)
        identica = sum(1 for u in units if u["edition"] == ed and u["outcome"] == "identica")
        nota = sum(1 for u in units if u["edition"] == ed and u["outcome"] == "nota")
        print(f"{ed}: total={total} identica={identica} nota={nota}")

if __name__ == "__main__":
    main()
