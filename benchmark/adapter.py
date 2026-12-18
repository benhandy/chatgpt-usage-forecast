"""Only this isolated child imports the implementation. Use synthetic inputs only."""
import base64
import contextlib
import io
import json
import sys


def main():
    sys.path.insert(0, sys.argv[1])
    from evidence.ordinary import review
    for line in sys.stdin:
        payload = json.loads(line)
        files = [base64.b64decode(b) for name, b in payload['files']]
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                preview = review(files, choices=payload['choices'], memory={})[0]
                response = json.dumps(preview)
        except Exception as exc:
            response = json.dumps({'adapter_exception': type(exc).__name__})
        print(response, flush=True)


if __name__ == '__main__':
    main()
