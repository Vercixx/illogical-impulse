import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { runInNewContext } from "node:vm";

function load(name) {
    const source = readFileSync(new URL(`../dots/.config/quickshell/ii/services/${name}.js`, import.meta.url), "utf8");
    const scope = {};
    runInNewContext(source.replace(/^\.pragma library\r?\n/, ""), scope);
    return scope;
}

const lrc = load("Lrc");
const netease = load("NetEase");
const lrcRed = load("LrcRed");

test("LRC timestamps, offsets, metadata and malformed lines", () => {
    const lines = lrc.parse("[00:10.2]Second\r\n[ar:Artist]\r\n[00:02.010][00:15]First\r\n[00:20.25]\r\n[offset:+100]");
    assert.deepEqual(Array.from(lines, line => [line.time, line.text]), [
        [1910, "First"], [10100, "Second"], [14900, "First"], [20150, ""]
    ]);
    assert.equal(lrc.parse("[offset:invalid]\n[00:70]Bad seconds\n[bad]No time\n[00:20]").length, 0);
});

test("LRC position after forward and reverse seeks", () => {
    const lines = lrc.parse("[00:02]First\n[00:04]Second\n[00:06]");
    assert.deepEqual([0, 2, 4, 8, 3].map(position => lrc.activeLine(lines, position)), [-1, 0, 1, 2, 0]);
});

test("Enhanced LRC preserves text and shifts word cues for repeated lines", () => {
    const lines = lrc.parse("[offset:+100]\n[00:02][00:12]<00:02.2>Hi & <00:02.6><you><00:03>");
    assert.deepEqual(Array.from(lines, line => line.text), ["Hi & <you>", "Hi & <you>"]);
    assert.deepEqual(Array.from(lines, line => Array.from(line.words, word => word.time)), [
        [2100, 2500], [12100, 12500]
    ]);
    assert.equal(lrc.highlightedText(lines[0], 2.5, "red"),
        '<font color="red">Hi &amp; </font><font color="red">&lt;you&gt;</font>');
    assert.equal(lrc.highlightedText(lines[0], 2, "red"), "Hi &amp; &lt;you&gt;");
    assert.equal(lines[1].words[1].until, 12900);
    const shades = [];
    lrc.highlightedText(lines[0], 2.7, "red", amount => {
        shades.push(amount);
        return "pink";
    });
    assert.deepEqual(shades, [1, 1, 0.5, 0, 0]);
});

function element(nodeName, attributes, ...childNodes) {
    return {
        nodeName, nodeType: 1, childNodes,
        attributes: Object.entries(attributes).map(([name, value]) => ({ nodeName: name, nodeValue: value }))
    };
}

function textNode(nodeValue) {
    return { nodeType: 3, nodeValue };
}

test("LRC.RED parses word and line TTML while skipping backing vocals", () => {
    const documentElement = element("tt", {}, element("body", {}, element("div", {},
        element("p", { begin: "1:03.5" },
            element("span", { begin: "1:03.5", end: "1:04" }, textNode("Hi")),
            textNode(" "),
            element("span", { begin: "1:04" }, textNode("there!")),
            element("span", { "ttm:role": "x-bg" }, textNode("echo"))),
        element("p", { begin: "66" }, textNode("Line only")),
        element("p", { begin: "bad" }, textNode("Invalid")))));
    const lines = lrcRed.parse({ documentElement });
    assert.deepEqual(Array.from(lines, line => [line.time, line.text]), [[63500, "Hi there!"], [66000, "Line only"]]);
    assert.deepEqual(Array.from(lines[0].words, word => [word.time, word.start, word.end]), [
        [63500, 0, 2], [64000, 3, 9]
    ]);
    assert.equal(lines[1].words, undefined);
    assert.equal(lines[0].words[0].until, 64000);
    assert.equal(lrcRed.parse(null).length, 0);
});

const track = { track_name: "Time & Space", artist_name: "Second, First", album_name: "Original", duration: 180 };
function song(id, name, duration, artists, album = "Original") {
    return { id, name, duration, artists: artists.map(name => ({ name })), album: { name: album } };
}

test("NetEase ranks album matches and falls back to duration", () => {
    const compilation = song(1, "Time & Space", 180100, ["First", "Second"], "Compilation");
    const original = song(2, "Ｔｉｍｅ & Space", 181000, ["First", "Second"], "ORIGINAL");
    assert.equal(netease.matchTrack([compilation, original], track), 2);
    assert.equal(netease.matchTrack([original, compilation], { ...track, album_name: undefined }), 1);
});

test("NetEase rejects wrong recordings and invalid results", () => {
    const songs = [
        song(1, "Time & Space (Live)", 180000, ["First", "Second"]),
        song(2, "Time & Space", 180000, ["First"]),
        song(3, "Time & Space", 183001, ["First", "Second"]),
        song("../../other", "Time & Space", 180000, ["First", "Second"]),
        song(4, 5, 180000, ["First", "Second"]),
        null
    ];
    assert.equal(netease.matchTrack(songs, track), null);
    assert.equal(netease.matchTrack(null, track), null);
});

test("LRC.RED matching retains source indexes and rejects invalid ISRCs", () => {
    const hit = { title: "Time & Space", artist: "First, Second", duration: 180, album: "Original" };
    const hits = [
        { ...hit, isrc: "../../bad" },
        { ...hit, isrc: "USABC0100001", duration: 190 },
        { ...hit, isrc: "USABC0100002", album: "Compilation" },
        { ...hit, isrc: "USABC0100003", duration: 182 }
    ];
    assert.equal(netease.matchTrack(lrcRed.candidates(hits), track), 4);
});

function lyricsService() {
    const source = readFileSync(new URL("../dots/.config/quickshell/ii/services/Lyrics.qml", import.meta.url), "utf8");
    const requests = [];
    class FakeRequest {
        static DONE = 4;
        open(method, url) { this.url = url; }
        setRequestHeader() {}
        send() { requests.push(this); }
        abort() { this.aborted = true; }
        reply(status, body) {
            this.status = status;
            this.responseText = body;
            this.readyState = FakeRequest.DONE;
            this.onreadystatechange?.();
        }
    }
    const key = "track_name=Example&artist_name=Artist";
    const timer = { restart() {}, stop() {} };
    const root = { users: new Map([[key, 1]]), results: {}, nextRequestAt: 0, lrcRedRetryAt: 0 };
    const functions = source.slice(source.indexOf("    function trackQuery"), source.indexOf("    Timer {"));
    const scope = { root, XMLHttpRequest: FakeRequest, Lrc: lrc, LrcRed: lrcRed, NetEase: netease,
        wake: timer, timeout: timer, cooldown: timer };
    runInNewContext(functions, scope);
    for (const [name, value] of Object.entries(scope)) {
        if (typeof value === "function" && name !== "XMLHttpRequest")
            root[name] = value;
    }
    root.fetchNext();
    return { root, key, requests };
}

test("LRC.RED lyrics credit links to the matched song page", () => {
    const { root, key, requests } = lyricsService();
    requests[0].reply(200, JSON.stringify({
        hits: [{ isrc: "USABC0100001", title: "Example", artist: "Artist", duration: 180 }]
    }));
    requests[1].responseXML = {
        documentElement: element("tt", {}, element("body", {},
            element("p", { begin: "2" }, textNode("Example lyric"))))
    };
    requests[1].reply(200);
    assert.equal(root.results[key].sourceUrl, "https://lrc.red/s/USABC0100001");
    assert.equal(root.results[key].lines[0].text, "Example lyric");
});

test("LRC.RED failures fall back to LRCLIB and then NetEase", () => {
    for (const fail of [(root, request) => request.reply(200, "{"), root => root.timeoutHandler()]) {
        const { root, key, requests } = lyricsService();
        assert.match(requests[0].url, /^https:\/\/lrc\.red\//);
        fail(root, requests[0]);
        assert.match(requests[1].url, /^https:\/\/lrclib\.net\//);
        requests[1].reply(404);
        assert.match(requests[2].url, /^https:\/\/music\.163\.com\//);
        requests[2].reply(200, '{"code":200,"result":{"songs":[]}}');
        assert.equal(root.results[key].status, "unavailable");
    }
});

test("Fallback providers credit the matched track, including plain LRCLIB lyrics", () => {
    const lrclib = lyricsService();
    lrclib.requests[0].reply(404);
    lrclib.requests[1].reply(200, '{"id":42,"plainLyrics":"Example lyric"}');
    assert.equal(lrclib.root.results[lrclib.key].sourceName, "LRCLIB");
    assert.equal(lrclib.root.results[lrclib.key].sourceUrl, "https://lrclib.net/tracks/42");

    const netease = lyricsService();
    netease.requests[0].reply(404);
    netease.requests[1].reply(404);
    netease.requests[2].reply(200, JSON.stringify({
        code: 200, result: { songs: [song(43, "Example", 180000, ["Artist"])] }
    }));
    netease.requests[3].reply(200, '{"code":200,"lrc":{"lyric":"[00:02]Example lyric"}}');
    assert.equal(netease.root.results[netease.key].sourceName, "NetEase");
    assert.equal(netease.root.results[netease.key].sourceUrl, "https://music.163.com/song?id=43");
});

test("Releasing a track cancels its request without starting a fallback", () => {
    const { root, key, requests } = lyricsService();
    root.release(key);
    root.fetchNext();
    assert.equal(requests[0].aborted, true);
    requests[0].reply(404);
    assert.equal(requests.length, 1);
    assert.equal(root.results[key], undefined);
});
