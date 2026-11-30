"""Generate synthetic SAV inputs or independently check the complete converted files."""
import argparse
import struct
import zlib
from pathlib import Path

import pandas as pd
import pyreadstat

BLOCK = 0x3FF000
END = struct.pack("<ii", 999, 0)


def dictionary_end(data):
    """Walk counted records to the first payload byte in a supported SAV fixture."""
    pos = 176

    def take(length):
        nonlocal pos
        if length < 0 or length > len(data) - pos:
            raise ValueError(f"Invalid dictionary field at byte {pos}")
        start = pos
        pos += length
        return start

    def integer():
        return struct.unpack_from("<i", data, take(4))[0]

    while True:
        kind = integer()
        if kind == 999:
            require(integer() == 0, "Invalid dictionary terminator")
            return pos
        if kind == 2:
            _, label, missing = struct.unpack_from("<3i", data, take(28))
            if label:
                take((integer() + 3) & ~3)
            take(8 * abs(missing))
        elif kind == 3:
            for _ in range(integer()):
                take(8)
                length = data[take(1)]
                take(((length + 8) & ~7) - 1)
        elif kind == 4:
            take(4 * integer())
        elif kind == 6:
            take(80 * integer())
        elif kind == 7:
            take(4)
            width, count = struct.unpack_from("<ii", data, take(8))
            take(width * count)
        else:
            raise ValueError(f"Unexpected dictionary record {kind} at byte {pos - 4}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


READSTAT_ROWS = (0, 1, 40, 998, 999, 1000)
CASE_COUNTS = {**{f"readstat-{n}": n for n in READSTAT_ROWS},
               **{f"curiosity-{n}": n for n in (0, 1, 100_000)},
               **{f"boundary-{n}": 1 for n in (BLOCK - 8, BLOCK, BLOCK + 8)},
               "multiple-response": 2}


def verify(folder):
    paths = sorted(folder.glob("*.sav"))
    missing = set(CASE_COUNTS) - {p.stem for p in paths}
    require(not missing, f"Missing required inputs: {sorted(missing)}")
    for path in paths:
        check(path)


def extension(subtype, data):
    return struct.pack("<4i", 7, subtype, 1, len(data)) + data


def generate(folder):
    for rows in READSTAT_ROWS:
        df = pd.DataFrame({"score": pd.Series([float(i % 15) for i in range(rows)], dtype=float),
                           "note": pd.Series(["Пример " + "long text " * 42] * rows, dtype=str)})
        path = folder / f"readstat-{rows}.sav"
        pyreadstat.write_sav(df, path, row_compress=True, note="Synthetic document",
                             column_labels={"score": "Recorded score"},
                             variable_value_labels={"score": {1: "One", 2: "Two"}},
                             missing_ranges={"score": [{"lo": 10, "hi": 12}, 99]})

    # Build genuine one-case files with payload sizes immediately around a full
    # block in the bytecode format's 8-byte alignment. Prefix control groups of
    # eight no-op opcodes leave the producer's case and end marker intact.
    data = (folder / "readstat-1.sav").read_bytes()
    end = dictionary_end(data)
    payload = data[end:]
    require(len(payload) % 8 == 0 and len(payload) <= BLOCK - 8, "Unaligned or oversized fixture payload")
    for offset in (-8, 0, 8):
        target = BLOCK + offset
        (folder / f"boundary-{target}.sav").write_bytes(
            data[:end] + bytes(target - len(payload)) + payload)

    # Multiple dichotomy set over two numeric variables. Include an extension
    # the readers may ignore; exact restoration still checks its contents.
    mrset = folder / "multiple-response.sav"
    pyreadstat.write_sav(pd.DataFrame({"a": [1., 0.], "b": [0., 1.]}), mrset, row_compress=True)
    data = mrset.read_bytes()
    at = dictionary_end(data) - len(END)
    mrset.write_bytes(data[:at] + extension(7, b"$ANS=D1 1 7 Answers a b\n") +
                      extension(900, b"unused synthetic extension" + END) + data[at:])


def check(path):
    source = path.read_bytes()
    output = path.with_suffix(".zsav").read_bytes()
    prefix = dictionary_end(source)
    zheader, trailer, size = struct.unpack_from("<3q", output, prefix)
    require(prefix + 24 <= trailer <= len(output) - 24, "Trailer offset outside file")
    bias, reserved, block, count = struct.unpack_from("<qqii", output, trailer)
    require((bias, reserved, block, zheader) == (-100, 0, BLOCK, prefix), "Unexpected compression header or trailer")
    require(size == 24 + count * 24 and trailer + size == len(output), "Incorrect trailer size")
    require(output[:4] == b"$FL3" and struct.unpack_from("<i", output, 72)[0] == 2, "Invalid converted signature or compression flag")
    require(count == (len(source) - prefix + BLOCK - 1) // BLOCK, "Incorrect block count")
    if path.stem.startswith("boundary-"):
        require(len(source) - prefix == int(path.stem.split("-")[1]), "Incorrect boundary fixture size")
    recovered = bytearray(output[:prefix])
    recovered[3] = ord("2")
    struct.pack_into("<i", recovered, 72, 1)
    cursor = prefix + 24
    for i in range(count):
        raw, packed, n, m = struct.unpack_from("<qqii", output, trailer + 24 * (i + 1))
        require(raw == len(recovered) and packed == cursor, "Block offset mismatch")
        require(0 < m <= trailer - cursor, "Compressed block size outside payload")
        decoder = zlib.decompressobj()
        restored = decoder.decompress(output[packed:packed + m]) + decoder.flush()
        require(decoder.eof and not decoder.unused_data, "Incomplete or trailing zlib data")
        require(len(restored) == n == min(BLOCK, len(source) - raw), "Uncompressed block size mismatch")
        recovered.extend(restored)
        cursor += m
    require(cursor == trailer and recovered == source, "Restored file differs from the source or has undescribed bytes")
    original, expected = pyreadstat.read_sav(path, user_missing=True)
    actual, metadata = pyreadstat.read_sav(path.with_suffix(".zsav"), user_missing=True)
    pd.testing.assert_frame_equal(original, actual, check_exact=True)
    require(vars(expected) == vars(metadata), f"Metadata differs for {path.name}")
    if path.stem in CASE_COUNTS:
        require(len(original) == CASE_COUNTS[path.stem], f"Incorrect fixture case count for {path.name}")
    if path.name == "multiple-response.sav":
        require(expected.mr_sets and b"unused synthetic extension" + END in source[:prefix],
                "Fixture is missing its multiple-response set or opaque extension")
    print(f"{path.name}: {len(source)} -> {len(output)} bytes, {count} blocks, metadata and rows matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["generate", "verify"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.operation == "generate":
        generate(args.directory)
    else:
        verify(args.directory)
