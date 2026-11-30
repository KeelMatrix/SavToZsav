import assert from "node:assert/strict";
import { readdir, readFile } from "node:fs/promises";
import { join } from "node:path";
import { readSav } from "datareader-spss";

const directory = process.argv[2];
for (const name of (await readdir(directory)).filter(name => name.endsWith(".sav"))) {
    const parse = async file => {
        const bytes = await readFile(join(directory, file));
        return readSav(bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.length));
    };
    const source = await parse(name);
    const converted = await parse(name.replace(/\.sav$/, ".zsav"));
    assert.deepEqual(converted, source, name);
    console.log(name, source.sheets[0].rows.length, "rows matched");
}
