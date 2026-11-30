"""Generate synthetic SAV inputs or independently check the complete converted files."""
import argparse
import struct
import zlib
from pathlib import Path

import pandas as pd
import pyreadstat

BLOCK = 0x3FF000
END = struct.pack("<ii", 999, 0)


def extension(subtype, data):
    return struct.pack("<4i", 7, subtype, 1, len(data)) + data


def generate(folder):
    for rows in (0, 1, 40):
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
    end = data.index(END) + len(END)
    payload = data[end:]
    assert len(payload) % 8 == 0
    for offset in (-8, 0, 8):
        target = BLOCK + offset
        (folder / f"boundary-{target}.sav").write_bytes(
            data[:end] + bytes(target - len(payload)) + payload)

    # Multiple dichotomy set over two numeric variables. Include an extension
    # the readers may ignore; exact restoration still checks its contents.
    mrset = folder / "multiple-response.sav"
    pyreadstat.write_sav(pd.DataFrame({"a": [1., 0.], "b": [0., 1.]}), mrset, row_compress=True)
    data = mrset.read_bytes()
    at = data.index(END)
    mrset.write_bytes(data[:at] + extension(7, b"$ANS=D1 1 7 Answers a b\n") +
                      extension(900, b"unused synthetic extension") + data[at:])


def check(path):
    source = path.read_bytes()
    output = path.with_suffix(".zsav").read_bytes()
    prefix = source.index(END) + 8
    zheader, trailer, size = struct.unpack_from("<3q", output, prefix)
    bias, reserved, block, count = struct.unpack_from("<qqii", output, trailer)
    assert (bias, reserved, block, zheader) == (-100, 0, BLOCK, prefix)
    assert size == 24 + count * 24 and trailer + size == len(output)
    assert output[:4] == b"$FL3" and struct.unpack_from("<i", output, 72)[0] == 2
    recovered = bytearray(output[:prefix])
    recovered[3] = ord("2")
    struct.pack_into("<i", recovered, 72, 1)
    cursor = prefix + 24
    for i in range(count):
        raw, packed, n, m = struct.unpack_from("<qqii", output, trailer + 24 * (i + 1))
        assert raw == len(recovered) and packed == cursor
        decoder = zlib.decompressobj()
        restored = decoder.decompress(output[packed:packed + m]) + decoder.flush()
        assert decoder.eof and not decoder.unused_data
        assert len(restored) == n == min(BLOCK, len(source) - raw)
        recovered.extend(restored)
        cursor += m
    assert cursor == trailer and recovered == source
    original, expected = pyreadstat.read_sav(path, user_missing=True)
    actual, metadata = pyreadstat.read_sav(path.with_suffix(".zsav"), user_missing=True)
    pd.testing.assert_frame_equal(original, actual, check_exact=True)
    assert vars(expected) == vars(metadata), path.name
    if path.name == "multiple-response.sav":
        assert expected.mr_sets, "the input must expose a multiple-response set"
    print(f"{path.name}: {len(source)} -> {len(output)} bytes, {count} blocks, metadata and rows matched")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("operation", choices=["generate", "verify"])
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.operation == "generate":
        generate(args.directory)
    else:
        for sav in sorted(args.directory.glob("*.sav")):
            check(sav)
