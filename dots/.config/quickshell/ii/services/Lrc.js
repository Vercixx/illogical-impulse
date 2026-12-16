.pragma library

function parse(source) {
    const offset = Number(source.match(/^\s*\[offset:([+-]?\d+)\]/im)?.[1] ?? 0);
    const lines = [];
    for (const rawLine of source.split(/\r?\n/)) {
        const line = rawLine.trim();
        const tags = line.match(/^(?:\[\d+:[0-5]?\d(?:\.\d{1,3})?\])+/)?.[0];
        if (!tags)
            continue;
        const source = line.slice(tags.length).trim();
        const words = [];
        let text = "";
        let last = 0;
        let time = null;
        const cues = /<(\d+):([0-5]?\d)(?:\.(\d{1,3}))?>/g;
        for (let cue = cues.exec(source); cue; cue = cues.exec(source)) {
            const chunk = source.slice(last, cue.index);
            const cueTime = Number(cue[1]) * 60000 + Number(cue[2]) * 1000 + Number((cue[3] ?? "").padEnd(3, "0")) - offset;
            if (time !== null && chunk.trim())
                words.push({ time, until: cueTime, start: text.length, end: text.length + chunk.length });
            text += chunk;
            time = cueTime;
            last = cue.index + cue[0].length;
        }
        const tail = source.slice(last);
        if (time !== null && tail.trim())
            words.push({ time, start: text.length, end: text.length + tail.length });
        text += tail;
        const timestamps = /\[(\d+):([0-5]?\d)(?:\.(\d{1,3}))?\]/g;
        let firstTime;
        for (let match = timestamps.exec(tags); match; match = timestamps.exec(tags)) {
            const fraction = (match[3] ?? "").padEnd(3, "0");
            const time = Number(match[1]) * 60000 + Number(match[2]) * 1000 + Number(fraction) - offset;
            const line = { time, text };
            if (words.length) {
                if (firstTime === undefined)
                    firstTime = time;
                line.words = match.index === 0 ? words : words.map(word => ({
                    start: word.start, end: word.end, time: word.time + time - firstTime,
                    until: Number.isFinite(word.until) ? word.until + time - firstTime : undefined
                }));
            }
            lines.push(line);
        }
    }
    return lines.some(line => line.text.length > 0) ? lines.sort((a, b) => a.time - b.time) : [];
}

function activeLine(lines, position) {
    const time = Math.round(position * 1000);
    let index = -1;
    while (index + 1 < lines.length && lines[index + 1].time <= time)
        index++;
    return index;
}

function highlightedText(line, position, color, wordColor) {
    const escape = text => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
    const time = Math.round(position * 1000);
    let text = "";
    let end = 0;
    for (let index = 0; index < line.words.length; index++) {
        const word = line.words[index];
        if (word.time > time)
            continue;
        text += escape(line.text.slice(end, word.start));
        const chunk = line.text.slice(word.start, word.end);
        const until = word.until > word.time ? word.until : word.time + 350;
        if (!wordColor || time >= until) {
            text += `<font color="${color}">${escape(chunk)}</font>`;
        } else {
            const progress = (time - word.time) / (until - word.time);
            const trimmed = chunk.replace(/\s+$/, "");
            const letters = /^[\u0020-\u024f\u0300-\u052f\u2000-\u206f]+$/.test(trimmed)
                ? (trimmed.match(/.[\u0300-\u036f]*/g) ?? [])
                : [trimmed];
            const swept = letters.length * progress;
            for (let letter = 0; letter < letters.length; letter++) {
                const blend = Math.max(0, Math.min(1, (swept - letter + progress) / 2));
                text += `<font color="${wordColor(blend)}">${escape(letters[letter])}</font>`;
            }
            text += escape(chunk.slice(trimmed.length));
        }
        end = word.end;
    }
    return text + escape(line.text.slice(end));
}
