// Research-only projection. All string indices returned to callers count Unicode scalars.
function sourceUnits(bytes) {
    const units = [];
    let i = bytes.charCodeAt(0) === 3 ? 1 : 0;
    while (i < bytes.length) {
        const start = i;
        const b = bytes.charCodeAt(i++);
        if (b === 0 || b === 2) return units;
        if (b === 1 || b === 10 || (b === 92 && bytes.charCodeAt(i) === 110)) {
            if (b === 92) i++;
            units.push({ char: "\n", start, end: i });
        } else if (b === 0x11 || b === 0x0e) {
            i += b === 0x11 ? 4 : 2;
        } else if (b >= 32) {
            const size = b < 128 ? 1 : b < 224 ? 2 : b < 240 ? 3 : 4;
            i = start + size;
            const encoded = Array.from(bytes.slice(start, i),
                s => "%" + s.charCodeAt(0).toString(16).padStart(2, "0")).join("");
            units.push({ char: decodeURIComponent(encoded), start, end: i });
        } else if (![4, 6, 7, 8, 11, 12, 16, 24, 25].includes(b)) {
            throw new Error("unmodeled binary source control");
        }
    }
    throw new Error("missing page boundary");
}

// Every monotone embedding lies between these two. Equal endpoints prove the
// origin of an individual captured scalar even if a different scalar is ambiguous.
function captureOrigins(units, text) {
    const chars = Array.from(text);
    const earliest = [];
    let j = 0;
    for (const ch of chars) {
        while (j < units.length && units[j].char !== ch) j++;
        if (j === units.length) return null;
        earliest.push(j++);
    }
    j = units.length;
    const result = new Array(chars.length);
    for (let i = chars.length - 1; i >= 0; i--) {
        do { j--; } while (units[j].char !== chars[i]);
        result[i] = j === earliest[i] ? units[j] : null;
    }
    return result;
}

// Only consider contiguous, scalar-aligned source locations. Count alternatives
// before consulting the reference trace. Splits across inline controls can miss.
function runCandidates(bytes, starts, run) {
    const result = [];
    if (!run.length) return result;
    for (let i = bytes.indexOf(run); i >= 0; i = bytes.indexOf(run, i + 1)) {
        if (starts.has(i)) {
            const end = i + run.length;
            let p = i;
            while (p < end && starts.has(p)) p = starts.get(p);
            if (p === end) result.push([i, end]);
        }
    }
    return result;
}

function bracketRanges(units, text, lower, upper) {
    if (!Number.isInteger(upper) || upper <= lower) return null;
    const origins = captureOrigins(units.filter(u => u.start >= lower && u.end <= upper), text);
    if (!origins?.length || origins.includes(null)) return null;
    const ranges = [];
    for (const { start, end } of origins) {
        if (ranges.at(-1)?.[1] === start) ranges.at(-1)[1] = end;
        else ranges.push([start, end]);
    }
    return ranges;
}

if (typeof module !== "undefined" && module.exports) {
    module.exports = { sourceUnits, captureOrigins, runCandidates, bracketRanges };
}
