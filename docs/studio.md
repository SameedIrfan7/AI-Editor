# AI Editor Studio

Open **AI Editor Studio** from your applications menu. Inside the AI Editor folder you can also launch it with `./vlog studio`. The launcher uses the local Python environment. No Codex session, browser account, API key or remote rendering service is required.

## Choose a workflow

- **Topic or raw footage** takes either a written topic or one or more clips. Keep your own audio on camera. For a topic without video, choose **mine** to synthesize new English narration from the saved voice.
- **Rebuild one video** takes a finished reference through **Your videos**. Leave Seconds blank. Add an optional logo and score. The entire source duration is analyzed and retained. The editor can select, retime and recomposite excerpts. This changes what is visible, so use the raw-footage workflow for a talk where every image must remain.
- Leave **Ask before rendering** off for automatic creation. Turn it on to see Qwen’s proposed titles, styles, visual sample count, caption count, logo and closing destination after analysis. Choosing No opens the complete proposal in **Refine a project**. Double-click to adjust it, then choose **Rebuild**.
- Press **Cancel** to stop a job. Completed observations are cached by content hash. Repeating the same brief and media in a new folder can reuse them.

## Make a film

1. Describe what should happen, the audience and any lines or facts you want included. For example, “Introduce my offline video editor. Show editing on a laptop, highlighting spoken words and exporting a finished film. Close with FilmCraft.”
2. To enhance your own footage, select **Your videos**. Multiple files play in selection order, or alphabetical order for a folder. The editor keeps the original voice and framing. Leave **Seconds** blank to keep everything. A duration limit takes the opening part of the sequence and can end mid-sentence.
3. Choose **Related visuals** to supply a folder of photos and video clips. Qwen3-VL inspects sampled frames. Qwen2.5 chooses a matching visual or leaves the scene without an insert. Choose **Replace the presenter background** to isolate the person with local RVM and put visuals behind them. This works best with one clearly visible person. Without a match the backdrop is animated graphics.
4. **Generate missing stills locally** uses the installed SD 1.5 model for scenes without an assigned visual. Qwen describes a relevant subject. The local runtime generates a 512 × 512 image using the installed Vulkan backend when available or CPU otherwise. Both draft and final use the same cached still. This can take several minutes per scene. Inspect the results for accuracy. Video inserts come from your files. The video job stays offline. It does not generate live-action footage or download stock. Public research uses a separate set of fixed queries.
5. **Float captions** is on by default. Local English Whisper supplies word times. The current word changes color and lifts slightly. White words fade out between phrases. **Accent** chooses the color manually. **Auto** samples a scene image or uses the film palette.
6. Add your own music or use the synthesized instrumental. The mix lowers the score under speech. **Keep only voice or source audio** disables additional music and sound effects. Clear a selected music file before enabling this option. Use **Voice for brief** only without primary footage. Personal Pocket TTS or the two offline English Flite voices record individual lines. The editor measures the audio duration before setting scene timing. The requested seconds determine the initial scene count.
7. Choose **Draft** for half resolution, then **Create video**. CPU inference may take several minutes. Repeated source observations and validated plans are cached locally. Cancel stops the active job and keeps its working folder. **Open output** reveals the files in a new dated folder under `out`.

## Voice studio

Select **Record** to start the system’s default microphone. Only the record button starts capture. Use the peak meter while speaking and lower the input level in the system sound settings if it clips. **Stop** saves the dry mono WAV. **Import audio or video** also accepts an existing recording. Move gain, bass and treble to taste. Denoise and compression are optional. **8D orbit** moves the stereo image for headphones. **Orbit · Hz** adjusts movement speed. Zero depth disables it. This is stereo panning and widening, not a multichannel spatial master.

**Export WAV** creates a new 48 kHz stereo file with a peak limiter. **Save for narration** uses the mix for personal topic videos. **Play dry** and **Play mix** compare versions. Raw recordings, exports and generated previews are under `out/Voice-Studio`. Saved mixes never overwrite the dry recording.

Record 8 to 15 seconds of clear speech in a quiet room, with no music or other speakers. Confirm the recording is your voice, then choose **Use recording**. The editor selects up to 11 seconds from the first 30 seconds and rejects very short, quiet or badly clipped input. A short mono reference is stored in `.cache/voice/personal`. Preview the voice with a test line containing names and terms you use frequently. **Forget voice** removes derived references. Existing source files, test audio and exports are retained.

Personal narration uses the locally installed Kyutai Pocket TTS model, exported to ONNX by KevinAHM under CC BY 4.0. Its reference conditioning does not train new weights. See `voice-credit.txt` and the model licence in `.cache/voice/sherpa-onnx-pocket-tts-2026-01-26`. Synthetic narration can change pronunciation, cadence and accent. Listen before sharing.

## Daily ideas

Open **Daily ideas** to see ten specialist desks. Instagram Reels, YouTube Shorts and Facebook track platform coverage. Music charts covers Apple Music India and iTunes India. Phonk & sounds covers catalogue tracks and press. Topic radar, Marketing, Sales, Motion design and Free tools use their own source pools and scoring rules. Free tools checks Reddit and GitHub. These are local research and ranking modules that share one local Qwen planner when you choose **Ask Qwen**. They do not run ten copies of the model.

The editor checks for the India date at startup and while open. The first open each day fetches fixed public feeds unless today’s report already exists. **Refresh feeds** forces a new check. Open the dated HTML in `out/Creator-Briefs` for dates and links. Cached data remains available offline. Only numbered results are positions on the indicated charts. Arrows show movement when yesterday’s saved list includes the same item. News coverage, catalogue entries and Reddit suggestions need verification. The editor cannot read a private Instagram feed, guarantee virality, licence songs or auto-install tools. It never publishes.

Choose **Use selected idea** to prepare an editable brief or **Ask Qwen** for a tailored opening, demonstration, closing and fact-check note. Inspect any public claims before creating. A separate 8 AM India-time scheduled check runs through Codex on this device. It is optional for the editor’s own startup refresh. Public requests contain no local filenames, scripts, voice, footage or profile. Opening a result visits its public website.

## Personalization and checks

In **My style**, enter your topics, audience, preferred platform and creative direction. **Remember style** in Refine saves pacing, design choices and up to three lines from a project you approve. The latest five approved examples can influence future Qwen prompts. **Clear examples** removes those examples while keeping preferences. No model training happens automatically.

For a longer-term tuning set, keep paired original material, rejected outputs, corrections and approved exports from varied projects. Hold out entire videos for evaluation. Compare transcription errors, wrong names, missing shots, inaccurate claims, caption drift and the amount of manual correction against the current editor. Consider a text-planner adapter only when the evaluation shows a recurring planning error and there are enough clean examples. Keep OCR, voice-reference quality and media rendering checks separate.

The scanner measures scene changes on a 30 fps proxy. It selects sharp frames throughout the source with windows up to 2.1 seconds long. Qwen3-VL reads representative images in order. Tesseract reads higher-resolution English text. Whisper adds English speech timing. Qwen2.5 selects shots and layouts from constrained IDs. Very brief events, stylized words and fast speech may still be missed. A matching sibling logo with the project prefix can be auto-detected in rebuild mode. An explicit logo wins. Use transparent PNG or a plain path-only SVG. Repeated closing domains are preferred over guesses. Inspect `observations.json`, `qwen-decisions.json` and `creative-checks.json` to trace reference decisions.

## Review and revise

**Review film** opens a local page. Use the arrow keys, frame slider or scene list to check transitions and spoken words. The scene notes show the selected design, media and sound cue. Frame numbers start at zero and end times are exclusive.

Choose **Refine a project**, open the output folder, and double-click a word or scene. Correct spelling, frame boundaries, color or visual design. Changed word times must stay inside the film and cannot overlap. **Rebuild** writes a new version using the saved media and audio. Clear **Draft** for full resolution. Changing a title does not record a new voice or replace the soundtrack. For different narration or inputs, start a new film.

Keep the entire folder together. FilmCraft links to media on disk. `timeline.fcproj` contains picture cuts and separate foreground, music and effects tracks. Graphics and captions are rendered into the picture and remain editable in Studio via `director.json`. `edit-plan.json` describes the rendered picture for the original FilmCraft workflow. `sources.json` and `observations.json` record source paths and what Qwen saw. Keep these files private.

The delivery includes `video.mp4`, an offline `review.html`, WebVTT captions, per-frame `timing.csv`, an animated `sculpture.glb`, a sound manifest and `checks.json`. **Stills ZIP** adds one JPEG per frame and needs additional disk space. The checks decode the film and reopen the timeline. They cannot verify artistic quality, word recognition or the accuracy of generated imagery. Review before sharing. Files stay local, including cached analyses in `.cache/vlog/director`.

## Command line

Run from the AI Editor folder with fresh output directories.

```sh
./vlog create --brief "Introduce a local video editor called FilmCraft. Finish with Export your film." \
  --duration 12 --aspect 9:16 --voice slt --draft --out out/my-first-film

./vlog create --media /path/to/talk.mp4 --assets /path/to/photos-and-clips \
  --brief "Keep my explanation, show the hardware as I name it." \
  --accent '#76E4FF' --out out/my-talk

./vlog rebuild --project out/my-first-film --out out/my-film-final

./vlog create --reference /path/to/finished.mp4 --brief "Rebuild with the original branding and a cinematic score." \
  --review-plan --draft --out out/reference-proposal

./vlog create --brief "Show how to frame a talking-head video in a small room." \
  --voice mine --duration 18 --out out/my-narration

./vlog trends --refresh
```

Use `./vlog create --help` for all switches. The local Ollama service must be running with `qwen2.5:7b` and, for images or footage, `qwen3-vl:4b`. If a required model fails the job stops. There is no hidden cloud or heuristic fallback. The renderer uses local Remotion 4.0.544 and Chromium. The existing `./vlog edit` command remains available for traditional source trimming and dashboard projects.

## Creative tools

The **Tools** tab contains the 113 entries and 20 starred selections from the supplied creative tools directory. Search by name, category or purpose. **Integrated** means Studio has an implementation and its local prerequisites have been detected. The creation job verifies model and renderer availability. **Reference only** entries do not execute, install or upload. The source document did not link Stable Diffusion 1.5. The other project links are supplied references, not a licence audit. Check terms for your own use.

Choose **kokoro** for English narration without using a personal recording. It uses the local int8 English Kokoro model with a separate compatible sherpa-onnx environment. **mine** continues to use your own enrolled Pocket TTS reference. Studio will stop on a synthesis error instead of changing speakers.

OpenCV and PySceneDetect check each exported frame, measure detail and brightness, and record near-static intervals and detected scene changes in `picture-check.json`. The detection timestamps are visual estimates. A dissolve or a graphic animated over a continuous shot may not be marked as a cut. The timing manifest is the authority for intended edit points. OpenTimelineIO adds `timeline.otio` with cuts linked to the rendered picture and separate foreground, music and effects files. Keep the output folder together. Use Studio to edit the original Remotion graphics. Check `checks.json` for the results of both timeline reopen operations.
