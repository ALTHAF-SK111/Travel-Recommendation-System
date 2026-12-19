const fs = require("node:fs");
const path = require("node:path");

const source = path.resolve("node_modules/leaflet/dist");
const destination = path.resolve("static/vendor/leaflet");

fs.mkdirSync(destination, { recursive: true });
fs.copyFileSync(path.resolve("node_modules/leaflet/LICENSE"), path.join(destination, "LICENSE"));
for (const filename of ["leaflet.css", "leaflet.js", "leaflet.js.map"]) {
  fs.copyFileSync(path.join(source, filename), path.join(destination, filename));
}
fs.cpSync(path.join(source, "images"), path.join(destination, "images"), {
  recursive: true,
});
