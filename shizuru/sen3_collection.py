"""Local, explicit assessment operations for private Sen3 collection evidence."""

import argparse
from contextlib import closing
import json
import sqlite3

from .engines.phyre.sen3.sen3_archive import collection_root
from .engines.phyre.sen3.sen3_collection import counts, database, freeze, inventory, preview, process


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True, dest="command")
    show = commands.add_parser("status", help="show pending counts and recording gaps")
    show.add_argument("--launch", help="include counts for a specific overlay launch")
    show.add_argument("--inventory", action="store_true", help="include private pending occurrence IDs and reasons")
    select = commands.add_parser("freeze", help="freeze all pending IDs or an explicit selection and preview it")
    choice = select.add_mutually_exclusive_group()
    choice.add_argument("--session", help="one attachment ID")
    choice.add_argument("--occurrence", nargs="+", default=[], metavar="ID",
                        help="one or more IDs as printed by status --inventory")
    commands.add_parser("preview", help="check the frozen IDs against the current ledger").add_argument("batch_id")
    apply = commands.add_parser("process", help="apply an owner-accepted assessment exactly once")
    apply.add_argument("batch_id")
    apply.add_argument("--owner-accepted", required=True, metavar="REFERENCE", help="owner acceptance reference")
    args = parser.parse_args(argv)
    try:
        with closing(database(collection_root())) as db:
            if args.command == "status":
                db.execute("BEGIN")
                result = counts(db, args.launch)
                if args.inventory:
                    result["inventory"] = inventory(db)
            elif args.command == "freeze":
                result = freeze(db, session=args.session, occurrences=args.occurrence)
            elif args.command == "preview":
                db.execute("BEGIN")
                result = preview(db, args.batch_id)
            else:
                result = process(db, args.batch_id, args.owner_accepted)
        print(json.dumps(result, indent=2, sort_keys=True))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.exit(1, f"CS3 collection: {error}\n")


if __name__ == "__main__":
    main()
