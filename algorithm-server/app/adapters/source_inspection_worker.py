"""Private line protocol for source inspections; stdout contains protocol frames only."""
import sys

import orjson

from .source_inspection import _inspect


def main():
    output = sys.stdout.buffer
    for line in sys.stdin.buffer:
        try:
            args = orjson.loads(line)
            result = _inspect(*args)
            output.write(b'O')
            output.write(result)
            output.write(b'\n')
        except MemoryError:
            raise
        except Exception as error:
            output.write(b'E' + orjson.dumps({'message': str(error)}) + b'\n')
        output.flush()


if __name__ == '__main__':
    main()
