"""Record one requested image-tool attempt before dispatch. Does not call the tool."""
import argparse
import json
from pathlib import Path


def reserve(scene: Path, limit: int, layer: str) -> int:
    if limit < 1 or not layer.strip():
        raise ValueError("No budget or missing layer name")
    log = scene / "attempts"
    log.mkdir(exist_ok=True)
    for number in range(1, limit + 1):
        record = log / f"{number:03}.json"
        try:
            with record.open("x", encoding="utf-8") as out:
                json.dump(dict(limit=limit, attempt=number, layer=layer), out, ensure_ascii=False)
            return number
        except FileExistsError:
            if json.loads(record.read_text(encoding="utf-8"))["limit"] != limit:
                raise ValueError("Use the original limit for this run")
    raise ValueError("No attempts left. Stop generation and report missing layers.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("scene", type=Path)
    cli.add_argument("limit", type=int)
    cli.add_argument("layer")
    args = cli.parse_args()
    try:
        number = reserve(args.scene, args.limit, args.layer)
    except ValueError as e:
        cli.error(str(e))
    print(f"Reserved {number}/{args.limit} for {args.layer}. Send one request only.")
