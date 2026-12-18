# Sample edits and sound-design review

Three MP4 files were visible in the Samples folder during analysis. Timing below is in source seconds. I decoded each AAC stereo track end to end, inspected representative frames and cut candidates, measured loudness, and used local YAMNet classifications and stereo transients to locate possible sound cues. Because these are compressed final mixes, the measurements identify relationships and candidates. Exact SFX names, isolated stems, and edit provenance cannot be recovered reliably from the mix. No source audio or artwork was reused.

## Video-85096 · 84.10 s · Claude Code skills explainer

| Time | Edit and soundtrack evidence |
| --- | --- |
| 0:00–0:06 | Presenter plus icons over black, followed by a stacked plugin/title card and a short demo. Music scores are strongest near this opening, especially 0:02–0:06, and the stereo contribution drops when the walkthrough begins. The opening grabs attention without setting the speaking level for the full edit. |
| 0:06–0:26 | An alternating problem-and-solution sequence enlarges terminal text, a concept visualization and the more readable output. Stable dark frames let the viewer follow the word-level captions. Speech dominates, with music scoring consistently lower than the opening. |
| 0:26–0:45 | Centered command input, agent graph and terminal results turn an abstract feature into a sequence the viewer can trace. The classifier finds sustained music activity around 0:28–0:40 underneath speech. Use continuity in sound when the visuals already do most of the work. |
| 0:45–0:60 | Interface proof changes sharply. A stereo transient at **0:45.75** comes just before bright demo frames at **0:46.51–0:48.05**. A second at **0:51.20** aligns with the progress/result section. Those are strong spots to audition an original short accent. The exact source effects are unconfirmed. |
| 1:00–1:24 | Source playback, commands and output preview alternate while captions remain anchored. A major return to the presenter occurs at **1:21.75**. Let an audible phrase or bed carry the viewer into that closer. |

**Best technique:** show the messy state, one action, then the visible result. Keep proof readable for the exact narration phrase. Save accents for the result reveal. Integrated loudness was **−14.3 LUFS**, with a **+0.3 dBTP** peak. The pace is worth adapting, while the peak ceiling needs more headroom in an original mix.

## Video-37368 · 94.92 s · GTA technical explainer

| Time | Edit and soundtrack evidence |
| --- | --- |
| 0:00–0:08 | Split-screen proof first, quick title and presenter reset, then full-screen context. There are seven significant cut candidates before 0:08.5. Speech leads. The stereo transient near **0:08.35** is close to the news-evidence transition around 0:08.41. |
| 0:08–0:30 | Staged evidence cards move from news and files to repository, device, code and architecture. Short stereo swells/transients cluster around **0:10.50, 0:13.40, 0:17.95, 0:20.05, 0:21.25–0:21.65 and 0:29.75**. Narration remains the stable spine. Audition the first code cue as an optional quiet terminal chirp in an original edit. |
| 0:30–0:51 | The longer comparison and contributor sequence trades rapid cuts for readable steps. Stereo transients around **0:36.15, 0:44.60 and 0:46.20** coincide with changes in the visual explanation. |
| 0:51–1:17 | Benchmark table, annotated footage, evidence card and a return to moving footage break up technical detail. The **0:52.90, 1:00.25 and 1:04.40** signals are candidate accent points. Holding tables long enough to read is more important than increasing the cut count. |
| 1:17–1:35 | Full-frame action gives way to source documents and a short presenter close at **1:33.36**. Music activity grows late, but speech stays forward. |

**Best technique:** size each source to its information. Full-screen data for reading, split screen when the presenter adds context, then return to the presenter for the human beat. Integrated loudness was **−14.1 LUFS**, with a **−0.4 dBTP** peak.

## Video-58508 · 64.15 s · Jakob’s law explainer

| Time | Edit and soundtrack evidence |
| --- | --- |
| 0:00–0:05 | The presenter opens on a visual question, then two white UI mockups make the viewer choose. Strong isolated stereo transients at **0:02.10 and 0:03.00** accompany the UI interaction area. A small click or pop is an appropriate original analogue. |
| 0:05–0:16 | Back to presenter, followed by short editorial portraits and the supporting organization identifier. Music activity is detectable without displacing speech. |
| 0:16–0:26 | The definition holds beside the presenter, then redirects attention to the original mockup. Selective caption styling draws attention to the idea while the visual stays readable. Music becomes more apparent under this middle section. |
| 0:26–0:43 | Examples progress from retailer comparisons and highlighted cart location to deliberately misplaced UI and then the familiar version. The **0:32.55** isolated transient sits inside the cart demonstration. That timing and the earlier UI interactions are stronger use cases for accent sounds than arbitrary image changes. |
| 0:43–1:04 | Reaction B-roll makes the confusion observable. The presenter then clarifies the lesson, the checkout proof fills the frame, and the close returns to the presenter. The bed has stronger stereo presence later, but the narration remains dominant. |

**Best technique:** show the viewer a choice, prove why it matters with a before/after, then let the presenter explain the takeaway. Integrated loudness was **−14.2 LUFS**, with a **−0.8 dBTP** peak.

## What to carry into original edits

1. Start with proof on screen quickly, then let speech supply the narrative context. Start quieter if the footage or intent is observational.
2. Use cue-specific sound. Try a soft click for an actual interface response, a short rising/falling accent for meaningful reveals or releases, and a sparse terminal chirp only for a relevant code panel. Keep each cue independently editable.
3. Keep speech centered and dominant. Let the bed build across a section, then use ducking, gaps and small accents to support the exact beat. Useful cues should survive playback on a phone without masking a syllable.
4. Hold the technical evidence while it is described. Keep real data and labels separate from generated art, keep captions phrase-sized, and reserve full-screen footage for evidence or a change of scale.
5. Treat approximately −14 LUFS as an observed reference level, not a required delivery spec. Leave true-peak headroom and verify the actual platform or client spec. Use our own music, effects, template components and source imagery.

Raw measurements were retained locally under `.cache/sample-review`. The filenames are used as identifiers because the local metadata did not establish which file corresponds to which Instagram link.
