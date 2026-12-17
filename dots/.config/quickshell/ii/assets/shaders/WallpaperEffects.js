.pragma library

const names = ["disc", "stripes", "tiles", "pixelate", "ripple", "melt"];

function sourceUrl(path) {
    return path.startsWith("/") ? "file://" + path.split("/").map(encodeURIComponent).join("/") : path;
}
