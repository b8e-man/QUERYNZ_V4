import sys

from support import schema


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["check"]:
        bad = schema.check()
        print("\n".join(bad) or f"schema: {len(schema.files_here())} standing file(s), nothing wrong")
        return 1 if bad else 0
    if argv[:2] == ["apply", "--job"]:
        return schema.job()
    if argv[:1] == ["apply"]:
        from support import db
        with db.connect(db.OWNER_KEY, "querynz_v4") as conn:
            try:
                out = schema.apply(conn, schema.files_here(), first=True)
            except schema.Refused as exc:
                print(f"schema: not applied: {exc}")
                return 1
        print(f"schema: {out['action']}; applied {', '.join(out['applied']) or 'nothing'}; {out['unchanged']} unchanged")
        return 0
    print("python -m support.schema check | apply")
    return 2


if __name__ == "__main__":
    sys.exit(main())
