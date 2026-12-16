.pragma library

function timestamp(value) {
    if (!/^\d+(?::[0-5]?\d){0,2}(?:\.\d+)?$/.test(value ?? ""))
        return NaN;
    return Math.round(value.split(":").reduce((seconds, part) => seconds * 60 + Number(part), 0) * 1000);
}

function attribute(node, name) {
    const attributes = node.attributes;
    for (let i = 0; i < (attributes?.length ?? 0); i++) {
        const attr = attributes[i];
        if (attr.nodeName.split(":").pop() === name)
            return attr.nodeValue;
    }
    return null;
}

function children(node) {
    return Array.from(node.childNodes ?? []);
}

function name(node) {
    return node.nodeName?.split(":").pop();
}

function parse(document) {
    const lines = [];
    function visit(node) {
        if (name(node) !== "p") {
            for (const child of children(node))
                visit(child);
            return;
        }

        const time = timestamp(attribute(node, "begin"));
        if (!Number.isFinite(time))
            return;

        let text = "";
        const words = [];
        function append(child) {
            if (child.nodeType === 3 || child.nodeType === 4) {
                text += child.nodeValue;
                return;
            }
            if (["x-bg", "x-translation", "x-roman"].includes(attribute(child, "role")))
                return;
            const start = text.length;
            for (const nested of children(child))
                append(nested);
            const begin = timestamp(attribute(child, "begin"));
            if (name(child) === "span" && Number.isFinite(begin) && text.length > start
                    && (words.length === 0 || words[words.length - 1].end <= start))
                words.push({ time: begin, until: timestamp(attribute(child, "end")), start, end: text.length });
        }
        for (const child of children(node))
            append(child);
        if (text.trim())
            lines.push(words.length ? { time, text, words } : { time, text });
    }

    const body = document?.documentElement && children(document.documentElement).find(node => name(node) === "body");
    if (body)
        visit(body);
    return lines.sort((a, b) => a.time - b.time);
}

function candidates(hits) {
    if (!Array.isArray(hits))
        return [];
    const songs = [];
    for (let index = 0; index < hits.length; index++) {
        const hit = hits[index];
        if (typeof hit?.isrc !== "string" || !/^[A-Z]{2}[A-Z0-9]{3}\d{7}$/.test(hit.isrc) || typeof hit.artist !== "string")
            continue;
        songs.push({
            id: index + 1,
            name: hit.title,
            artists: [{ name: hit.artist }],
            album: { name: hit.album },
            duration: typeof hit.duration === "number" && hit.duration > 0 ? hit.duration * 1000 : NaN
        });
    }
    return songs;
}
