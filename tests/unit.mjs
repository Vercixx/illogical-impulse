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
