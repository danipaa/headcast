# Headcast
Face capture and 3D heads in the browser, built on Google's GNM. By Daxator.

- `bash build.sh` downloads the official GNM files and builds the site into `dist/` (Vercel runs this).
- `npm run dev` starts a local copy after that.
- `src/skin`: procedural skin maps and shader. `src/hair`: strand groomer and renderer. `src/engine/skinread.js`: reads skin and hair from a photo.
- `addon/headcast_link`: Blender add-on (live link and kit import). `tools/`: the full 3.5 GB pipeline scripts.
