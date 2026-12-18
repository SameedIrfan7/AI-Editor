# D4VNCI · After Hours

This is the local Remotion project for AI Editor. The 30-second composition uses 900 frames at 1080 × 1920 and 30 fps. Its only timed media input is Second-Hand.wav. The paper records, typography, eclipse, product demonstrations and website are built with React, SVG and CSS. The logo geometry follows the supplied local d4vnci dark wordmark. The invoice rows are demo data. No footage, accounts or live services are required.

## Run inside AI Editor

From the AI Editor root, list the compositions or choose a new output path for each render.

```sh
./vlog remotion list
./vlog remotion proof --composition D4vnci --frames 0,90,180,360,510,750,899 --out out/d4vnci-proofs
./vlog remotion render --composition D4vnci --out out/d4vnci-new-cut.mp4
```

Use Ctrl+C to stop the foreground render. This explicit command uses the project registry in renderer.json. It does not change the renderer of existing FilmCraft edits.

## Edit

The entry point in src/index.jsx registers D4vnci and sets each Sequence start and length. Put additional compositions in that registration to reuse the local renderer. The package scripts use the local installation. Start the editor from this directory with npm run studio. The project uses local fonts with licenses in public/fonts.

- Paper.jsx contains the stamped reports, paper vortex and red typographic cut.
- Work.jsx contains report matching, the waveform and the offline practice card.
- Finale.jsx contains the studio, website, question and contact shots.
- design.jsx contains the logo, lighting, particles, fonts and animation helpers.

The included score runs at 120 BPM. One beat is 15 frames. Major accents land at frames 90, 135, 180, 240, 285, 360, 420, 510, 570, 630, 750, 810 and 840. The quiet passage begins at 690. The impact stem and orchestra are separate in FilmCraft.

## Portable copy

On a new machine use npm ci from this directory with Node 24 and the included lockfile. The local renderer uses the matching Remotion browser if installed or the system Chromium on this Linux machine. Where neither is available, install the matching browser with the Remotion CLI. No dependency download occurs in the AI Editor render command. Run npm run render for a fresh MP4 in build. The output must not already exist.
