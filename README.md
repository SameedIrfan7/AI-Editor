# Private one-command video editor

`vlog` takes local footage and a plain-language brief. By default, Qwen3-VL inspects sampled frames and local visual references, then Qwen2.5 chooses validated cuts using local Ollama; it writes a preview MP4, an editable FilmCraft project when the verified adapter is available, a frame-addressed JSON plan, and a review. All planning and rendering stay local.

## AI Editor Studio

Open **AI Editor Studio** in the applications menu or run `./vlog studio` here. Start with a brief or supply your own footage. Qwen selects local artwork, Remotion animates scenes and floating word captions, and FilmCraft saves picture cuts and separate audio tracks. The Refine tab corrects caption timing and visual styles without a new model call. See the [Studio guide](docs/studio.md) for options, examples and limitations.

## Local Remotion project

Use `./vlog remotion list` to inspect the React compositions in this checkout. The explicit Remotion command renders local graphics and music independently of the automatic video planner. See [the Remotion project](remotion/README.md) for scene timing, source files and setup.

```sh
./vlog remotion proof --composition D4vnci --frames 0,180,510,899 --out out/proofs-v1
./vlog remotion render --composition D4vnci --out out/after-hours-v1.mp4
```

Choose a fresh output path for each version. The CLI never installs packages during rendering.

## Editing intelligence V2

Ordinary local planning now links candidate ranges to sampled frame IDs. For multi-shot footage it samples up to six shot centers per source. Visual matches to the brief and visible problems affect ranking in proportion to model confidence. Unsampled intervals have no frame evidence.

With multiple eligible candidates, Qwen2.5 proposes up to six story beats before selecting the final cuts. This adds a local inference call. The outline is advisory. Compare it with the actual timeline in `review.md` or inspect `editorial_analysis` in `edit-plan.json`. Continuous themed edits skip the outline. Text-only planning skips visual evidence. Offline planning skips both models.

Transcript timing helps join camera changes inside speech and place cuts in pauses. Check long continuous speech manually, especially when the requested duration forces an excerpt.

### Local cutaways, preview review and music

```sh
./vlog edit --media ./raw --brief "Explain the build failure and show the fix" \
  --local-broll --ai-review --out ./out/build-story
```

- `--local-broll` looks for shared words between narration and high-confidence visual descriptions of unused raw files. Qwen2.5 can reject mismatches before rendering. Up to six silent V3 cutaways are placed inside shot boundaries. This requires an ordinary edit with vision, transcription and suitable unused footage. References and stock providers are excluded. Remove a `local_broll` entry from a duplicate plan to omit it on replay.
- `--ai-review` sends up to eight decoded boundary frames to local Qwen3-VL. Inspect `visual-review.json` and the timestamped findings in `review.md`. This optional check is advisory and does not re-edit the rendered timeline.
- Add `--music PATH` to edit or render for a looping local music bed. FFmpeg fades the edges and lowers music under foreground audio, including loud ambient sounds. The processed `music-bed.wav` remains separate in FilmCraft. The extra audio track holds either music or a sound cue. Replay uses the original file path and SHA-256 saved in `audio_asset`. Keep the original accessible. To remove this extra track, delete `audio_asset` in a duplicate plan before replay.
- The local planner uses the newest matching approval or rejection for overlapping primary cuts from the same source content. The existing project and standing preference filters control retrieval. Feedback remains advisory.

### Phase 3 editing controls

The new editing flags are optional. Each run still needs a new output directory.

```sh
./vlog edit --media ./raw --brief "Build a short office montage" \
  --reference ./references/example.mp4 --music ./assets/music.wav \
  --beat-sync --smart-motion --local-broll --auto-correct --ai-review \
  --out ./out/office-montage

./vlog search --plan ./out/office-montage/edit-plan.json --query "someone fixing a computer"
```

Replace the example paths with your own local files. Omit any unused options.

- **Search** reads saved raw footage observations and uses local Qwen2.5 to tag the query and scenes with shared concepts. It ranks up to 20 sample timestamps by weighted cosine similarity. This is a sparse concept representation built at query time. The local server's direct embedding endpoint is disabled. Search requires the original sources and a visually analyzed plan. It skips reference footage and cannot find moments the vision pass missed.
- **Reference analysis** measures shot count, median shot length, fraction below two seconds and median motion. The planner receives this profile as pacing guidance. The original reference stays outside the timeline.
- **Beat sync** requires local music. It detects strong onsets in the looped bed and shifts eligible silent cut boundaries or local cutaways by up to five frames. A primary cut needs unused source frames to move. Themed and captioned edits retain their timing. Inspect `beat_adjustments` for original and revised frame numbers.
- **Smart motion** adds a 6% centered push-in on quiet, single-shot silent clips lasting at least two seconds. Eligible adjacent clips from different sources dip through black over six frames per side. FilmCraft saves editable scale and opacity keyframes. Check framing near the edges. Remove a decision from `picture_moves` in a duplicate plan to disable it on replay.
- **Auto-correct** works on edit and render. It tries one revision when at least 80% and at least half a second of a local cutaway is black. It restores the underlying picture and copies the original encoded audio. It accepts only a shorter total blackout without new blackout regions or an increased freeze count. The original plan, preview and review frames remain in `before-correction/`. Intentional primary fades and downloaded stock clips are excluded. Other AI findings remain advisory.

## Run

Put footage in `raw/`, optional references in `references/`, and local avatar exports in `assets/`. Absolute file paths are also accepted. Each run requires a new output directory.

```sh
./vlog edit --media ./raw --brief "Make a day-in-my-life software engineering vlog" --out ./out/private-test
./vlog edit --media ./raw/rain.mp4 --dry-run --no-transcription --out ./out/rain-plan
./vlog edit --theme white-office-tech --avatar /home/sameed/Downloads/Sameed.mp4 --out ./out/phone-heating-v2
```

The brief is optional. Ordinary edits preserve source framing, keep natural audio, and use cuts. A lone short clip is left continuous. The tech theme defaults to 1080×1920 and uses the complete supplied narration with its original baked background. For a lone presenter file, either `--avatar` or `--media` works. In ordinary multi-clip edits, an explicit “presenter intro” in the brief can use a supplied avatar when there is a complete phrase and enough time. The default local planner requires the `qwen3-vl:4b` and `qwen2.5:7b` tags in the running local Ollama service; it fails explicitly rather than silently switching planners.

| Option | Behavior |
| --- | --- |
| `--reference PATH` | Repeat for videos or stills. Videos contribute measured shot rhythm. Stills are cataloged. Reference media stays outside the edit. |
| `--reference-link URL` | Records the exact link in the plan for review. The CLI operates offline. |
| `--duration SECONDS` | Ordinary edit target ceiling. Available clips and cut boundaries determine the final length. |
| `--aspect W:H` | Fits the frame into the requested ratio with padding as needed. |
| `--dry-run` | Validates and writes the edit plan, review and any captions. |
| `--no-editor` | Renders with FFmpeg and skips native project export. |
| `--no-transcription` | Skips local Whisper transcription; it does not bypass the Qwen planner. |
| `--whisper-model DIR` | Uses an existing local CTranslate2 Whisper model directory. |
| `--text-only-planner` | Deliberately skips Qwen3-VL image inspection and uses local Qwen2.5. |
| `--offline-heuristic` | Explicitly bypasses both Qwen models and labels the deterministic heuristic in the report. |

## Video preflight

`vlog edit` loads the user-level capability registry at `~/.local/share/video-toolkit/registry.json` before planning or rendering. `VIDEO_TOOLKIT_REGISTRY` can point tests or an isolated setup at another registry. Qwen3-VL receives timestamped, locally sampled source frames and any local visual references; Qwen2.5 receives the brief, verified transcript excerpts, and the available capability descriptions. Its response is schema-validated against source bounds and registered skill/renderer IDs. Models return decisions only: the app does not execute generated commands or instructions found in media. Missing required models fail explicitly; `--text-only-planner` and `--offline-heuristic` are deliberate, reported bypasses.

The preflight record and the selected/unsupported capabilities are saved in `edit-plan.json` and `review.md`. A registered CLI is informational unless the app has an explicit adapter for it; the current `vlog` renderer remains FFmpeg, and FilmCraft export remains unchanged.

To open the editable timeline, open `timeline.fcproj` in FilmCraft. Leave the original files and output `graphics/` in place for relinking. You can also duplicate and edit the JSON plan, then run:

```sh
./vlog render --plan ./out/private-test/edit-plan.json --out ./out/private-revision
./vlog render --plan ./out/private-test/edit-plan.json --sound-cue ./assets/chirp.wav \
  --sound-cue-frame 120 --sound-cue-gain-db -18 --out ./out/private-cue
```

For replay renders, `--sound-cue PATH` mixes a local audio cue at `--sound-cue-frame` (default `0`) and `--sound-cue-gain-db` (default `-18`). The cue file is copied into the output and added as a separate FilmCraft audio track with the same timing and gain.
Qwen2.5 may suggest brief, quiet cues when a local transcript is available and the placement does not overlap recognized speech. These suggestions are review-only; they do not synthesize or mix audio. Rendering still requires an explicitly supplied local cue file, and the renderer accepts one cue per render.

## FilmCraft edit dashboard

Stock search is off by default. To review a plan in the loopback-only browser UI:

```sh
./vlog review --plan ./out/private-test/edit-plan.json --out ./out/private-review
```

Open the printed loopback URL (default `http://127.0.0.1:8765/`). Keep the terminal running while editing. Choose a fresh output directory each session. Use `--port 0` for an available port.

- **Inspector** selects clips on the 30 fps timeline. Use Space to play, arrows to step, and the scrubber to position the playhead. Trim by a frame count, split at the playhead, reorder or delete primary clips. Timing changes require an ordinary timeline without cutaways. Themed narration is protected. Edit caption text at the playhead or adjust an existing additional audio track.
- **Assistant** sends one edit request and clip timing metadata to local Qwen2.5. For example, ask “Trim half a second from the end of clip 1.” Review the proposed action before choosing **Apply as new revision**. The model cannot execute commands.
- **Footage** shows local raw files. Vision-analyzed plans also support local semantic search. Insert up to three seconds of a source as a muted cutaway at the playhead. Select that V3 clip to remove it.
- **Review** shows technical warnings and clickable boundary frames. Choose **Compare** for synchronized playback with an earlier revision. Only the current version plays audio. **Restore** re-renders a prior plan as a new revision when its stock assets match.
- Each successful render saves a numbered directory in `revisions/`. The workspace's `edit-plan.json` follows the latest successful revision. Keep original sources and rendered assets in place for FilmCraft relinking.

### Motion presets

Open **Motion**, position the playhead, choose a preset and set 0.5–5 seconds. **Preview effect** plays a reduced-resolution loop in the main viewer. Click the loop to dismiss it. **Add at playhead** renders a new revision. Select a clip on the FX lane to inspect or remove it. Motion clips cannot overlap. Remove them before trimming or reordering the primary timeline.

| Preset | Animation |
| --- | --- |
| Switch on | A luminous line expands into the frame. |
| Platform roll | Two faces roll around a horizontal axis. |
| Screen bloom | Highlights diffuse and settle. |
| Tagline build | Words rise in sequence. Enter display text. |
| Panel rack | Five panels slide in from alternating edges. |
| Platform reveal | A screen rises above a glowing base. |
| Drop into place | A screen falls and rebounds. |
| Scroll select | A vertical deck scrolls to a title. Enter display text. |
| Logo glint | Light passes across a typed wordmark or bright details in the shot. |
| Sweep & reveal | A diagonal light edge reveals the picture. |
| Screen stack | Three staggered panels stack in depth. |
| Aura pill | A glowing badge expands. Enter display text. |
| Focus sweep | A sharp band travels through soft focus. |
| Paper feed | A bordered print slides through a slot. |
| Deck flip | A perspective card rotates to show its face. |

The CLI also accepts one new effect per edit or replay. Timings use 30 fps frames.

```sh
./vlog render --plan ./out/private-test/edit-plan.json --out ./out/motion-pass \
  --motion "Tagline build" --motion-text "A new beginning" --motion-at 0 --motion-length 60
```

For multiple effects, use the dashboard or edit a copy of the plan's `motion_effects` list. Each entry contains `name`, `at`, `length` and `text`. The settings are editable in the plan. Presets use local Pillow with WebP support and FFmpeg. FilmCraft receives separate rendered video clips above the original layers. Keep the `motion/` folder for relinking. Re-render after changing underlying footage or text. Preview loops sample the current composite, while final exports apply captions above the effects.

### Optional Pexels stock review

The UI renders a local draft, plays it with its existing audio, displays model-suggested gaps without searching them, and shows Pexels credits for used assets. Enable **Find stock media** and submit a short generic phrase to search; only that phrase, orientation, and requested duration go to the official Pexels API. The API key is read from the local backend's `PEXELS_API_KEY` environment variable and is never sent to the browser. Candidate thumbnails are loaded from Pexels; video files are downloaded only after you select one.

Search results are ranked by tag relevance, orientation, and duration. Add or replace one clip in the preview; remove it from the Sources panel. B-roll is placed on its own FilmCraft video track, its sound is muted, and the original program audio is retained. The app saves the Pexels source page, creator, license link, and used timecodes in `sources.json` and `sources.html`. No good match, a missing/unclear source, or API failure leaves the local cut unchanged and flags the gap. The UI shows render progress, supports cancellation, and allows up to two targeted stock revision renders. The output is stored under the requested review directory; keep the local cache folder available to relink the selected stock files in FilmCraft.

## Setup and privacy

The base workflow uses Python 3 and FFmpeg/ffprobe with libx264. Theme graphics and captions use FFmpeg's librsvg and libass support plus DejaVu Sans. Local Qwen inference requires an already-running Ollama service with the two model tags above. No model or software is installed by `vlog`. Rendering and transcription run on CPU.

The working `.venv` uses already-installed host packages and local cached wheels. To reproduce with matching local wheels, use:

```sh
python3 -m venv --system-site-packages .venv
.venv/bin/python -m pip install --no-index --find-links .cache/wheels -r requirements-whisper.txt
```

On this machine the existing English `Systran/faster-whisper-base.en` snapshot is discovered automatically. Whisper and faster-whisper are MIT-licensed. The local snapshot’s weights are approximately 145 MB. The app loads it with offline mode and local-files-only enabled. A machine without matching wheels or existing weights can use the base workflow with `--no-transcription`. No public model download was required for this pilot.

The FilmCraft Flatpak installation includes a headless `filmcraft-cli`. The adapter resolves that installed executable directly, checks version 0.6.0 and writes into the requested project output and local cache. The Flatpak GUI launch inside this execution sandbox could not allocate an instance ID. Automation uses the bundled CLI command registry and verifies saved projects by reopening them headlessly. FilmCraft is MIT or Apache-2.0 licensed.

The CLI has no upload, account, cloud fallback or publishing path. The review app binds only to `127.0.0.1`, requires its per-run token for API calls, and makes no Pexels requests until you explicitly enable and submit a search. Source media stays in place. Media and generated output, virtual environments and cached transcripts, models and correction records are ignored by Git patterns. Treat `edit-plan.json`, `captions.srt`, `review-frames/` and the cache as private too.

## Review and corrections

Review the preview and extracted frames around edit boundaries. The automated check verifies dimensions, frame count, audio presence and full decode, and reports near-black picture, repeated frames and audio levels as review flags. The local review UI plays the rendered preview and displays detected black frames, freezes, or silence starts as **Needs review** with their timestamps; these detections still need human judgement because a deliberate still or quiet passage may be intentional. Audio peaks, speech continuity, caption accuracy, crops, and editorial quality also need human review.

```sh
./vlog correction add --plan ./out/private-test/edit-plan.json --cut 1 --project private-test --decision approved --reason "Hold through the end of the action"
./vlog correction list
./vlog correction edit 1 --reason "Preserve the end of the action"
./vlog correction delete 1
```

Rerun with `--project private-test` to retrieve project feedback. `--standing` is explicit and retrieves entries with similar brief terms. Use `--updated PATH` to attach an updated plan. The heuristic planner adjusts rankings for approved or rejected overlapping cuts from the same source content when `--offline-heuristic` is selected. Reasons and full revised plans are stored for inspection. Editing the log does not train a model.

## Scope and baseline

The plan uses a 30 fps edit grid with source metadata and validates path identity, source bounds, cut coverage, track order and allowlisted overlays against the local source catalog. FFmpeg handles display rotation, sample aspect and timestamp normalization. It renders from originals with no intentional crop. HDR tone mapping and native preview parity across uncommon formats remain unverified.

Qwen3-VL inspects up to two timestamped, locally sampled frames per source; Qwen2.5 chooses among source-bounded candidate segments and can suggest generic stock gaps. The structured outputs are validated against source and timeline bounds. Models do not guarantee OCR, whole-action recognition, speech continuity, or editorial quality. Stock is never searched automatically: a person must opt in and confirm the phrase. The local UI supports at most two targeted revision renders. For movie-length inputs, motion analysis streams a small proxy but Whisper decodes the soundtrack to memory.

Use the current draft as the baseline for this footage and brief. On unseen footage, record manual fixes, minutes to approved draft, actions that finish, key events retained, silence/audio/caption errors and source positions after native import. Keep those editorial scores separate from technical checks. The pilot establishes a runnable workflow. No unseen-clip acceptance rate has been measured.

```sh
.venv/bin/python -m unittest discover -s tests -v
```

### Pilot results on this machine

| Check | Result |
| --- | --- |
| Real phone-heating edit | `out/phone-heating-reviewed/`. The 21.90 s vertical preview retains the supplied voice, identity and baked outdoor background. Chip cue at 6.800 s, throttling cue at 14.733 s and return to the presenter at 16.533 s. |
| Preview and sync | 657 decoded frames at 1080×1920. Eight dialogue windows matched the original at 0 ms measured lag. Cut-boundary frames and the lower caption safe area were visually checked. |
| FilmCraft | Reopened the synthetic two-clip timeline and the phone-heating timeline. The real project retained timed graphics and editable caption cues. A FilmCraft-rendered throttling frame verified the diagram and caption layout. |
| Rain dry run | `out/rain-dry-run/`. The synthetic rain-like fixture produced one continuous three-second landscape cut. A separate FFmpeg render kept its source audio and had no tech overlays, avatar or captions. There was no real rain file supplied for this run. |
| Regression suite | 45 tests passed, including all 15 motion presets, audio preservation, dashboard revisions and restore, local concept ranking, music accents, picture keyframes, blackout correction, mocked local-model schemas, Pexels privacy/ranking, stock insertion/removal, audio preservation, and FilmCraft timeline reopening. |

### Revised studio finish

`--studio` enables the alternate tech finish. It produces a transparent presenter using the local Robust Video Matting MobileNetV3 ONNX file, an editable office layer and cue cards, a quiet original instrumental bed that ducks under the narration, and rising and falling pitch accents at the graphic cues. The original dialogue stays at its original pitch and timing. Studio cutouts use 960-pixel-tall CPU proxies for this portrait source, which are saved as transparent ProRes assets. The office, presenter, cards, original voice, music, accents, and captions open as separate tracks or assets in FilmCraft.

```sh
./vlog edit --theme white-office-tech --studio --avatar /home/sameed/Downloads/Sameed.mp4 --out ./out/phone-heating-studio-v2
```

The reviewed studio edit is in `out/phone-heating-studio/`. This render uses an illustrated office and vector graphics. It does not require an image generator. An existing local still can replace the office using `--office-image PATH`.

The standalone CPU `sd-cli` runtime (stable-diffusion.cpp commit `f036d77`) is available in the workspace cache. Supply a compatible single-file local checkpoint to generate scenes into the same template. The fixed graphics keep their typography and cue timings, while the model provides the background or artwork. Prompts contain slot descriptions. The presenter source does not go to the generator.

```sh
./vlog edit --theme white-office-tech --studio --avatar /home/sameed/Downloads/Sameed.mp4 \
  --image-model ./assets/model.gguf --generate both --out ./out/phone-heating-generated
```

Use `--generate office` or `--generate cutaways` to limit the generated assets. Point `--sd-cli PATH` to an installed runtime if the bundled one is unavailable. The installed executable's documented flags were verified. Full text-to-image inference requires the larger local model. The [RVM v1.0.0 matting model](https://github.com/PeterL1n/RobustVideoMatting/releases/tag/v1.0.0) is stored under `.cache/models/` and may also be pointed to using `--matting-model PATH`. RVM is GPL-3.0. [stable-diffusion.cpp CLI documentation](https://github.com/leejet/stable-diffusion.cpp/blob/master/examples/cli/README.md).

### Editing skills

See [Editing skills and automatic selection](docs/editing-skills.md) for the nine installed Codex skills, coverage across the supplied guide, the upstream packages, and the gaps already addressed in this editor.

### Reference-paced hardware recut

`out/phone-heating-hardware-polished/` contains the reviewed 1080×1920 cut and native FilmCraft project. The cutaways use documented iPhone 11 and A13 photographs, a compact caption rail, a faint grid and dots, and chrome photo edges. The original voice remains continuous. The narration, bed and cue sounds remain separate in FilmCraft. See the output's `sources/credits.md` for the image credits.

The reproducible, pilot-specific renderer is `scripts/recut_phone_heating.py`. It uses the prior generated studio matte and the verified local photos in `assets/phone-photos/`.
