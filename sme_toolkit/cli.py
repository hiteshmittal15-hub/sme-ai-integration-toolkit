from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import sys
from .core import DataError, anonymize, draft_reminders, read_csv, read_json, read_tally_xml, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Offline SME invoice integration toolkit")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("normalize", help="Convert CSV or supported Tally XML to JSON")
    p.add_argument("source", type=Path)
    p.add_argument("--format", choices=["csv", "tally-xml"], required=True)
    p.add_argument("--currency", help="Required for Tally XML; verify against ledger.")
    p.add_argument("--pseudonymize", action="store_true", help="Use SME_PSEUDONYM_KEY from environment.")
    p.add_argument("-o", "--output", type=Path)
    p = sub.add_parser("report", help="Summarize invoices by currency")
    p.add_argument("source", type=Path)
    p.add_argument("--as-of", required=True)
    p.add_argument("-o", "--output", type=Path)
    p = sub.add_parser("draft", help="Create overdue follow-up drafts; never sends messages")
    p.add_argument("source", type=Path)
    p.add_argument("--as-of", required=True)
    p.add_argument("--channel", choices=["email", "whatsapp"], required=True)
    p.add_argument("-o", "--output", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "normalize":
            if args.format == "tally-xml" and not args.currency:
                raise DataError("--currency is required for Tally XML.")
            rows = read_csv(args.source) if args.format == "csv" else read_tally_xml(args.source, args.currency)
            if args.pseudonymize:
                rows = anonymize(rows, os.environ.get("SME_PSEUDONYM_KEY", ""))
            result = [r.as_dict() for r in rows]
        else:
            rows = read_json(args.source)
            result = report(rows, args.as_of) if args.command == "report" else draft_reminders(rows, args.as_of, args.channel)
        output = json.dumps(result, indent=2, ensure_ascii=False) + "\n"
        if args.output:
            # Exclusive creation prevents overwriting input files or existing reports.
            with args.output.open("x", encoding="utf-8") as f:
                f.write(output)
        else:
            sys.stdout.write(output)
        return 0
    except (DataError, OSError) as e:
        # Avoid echoing input data, credentials, or full filenames.
        print(f"Error: {e if isinstance(e, DataError) else type(e).__name__}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
