# Sidecar subtitles

This fork extends MegaStreamer 0.6 with automatic Kodi sidecar subtitles for
private MEGA accounts and files played from public MEGA folders.

Supported subtitle formats are `.srt`, `.ass`, `.ssa`, and `.vtt`. Put them:

- beside the video, using the same basename (`Movie.mkv`, `Movie.pt-BR.srt`); or
- in a direct child folder named `Subs`, `Subtitles`, or `Legendas`.

When a folder contains multiple videos, subtitles in the subtitle subfolder
must keep the corresponding video basename. Brazilian Portuguese and Portuguese
names are presented before other languages. Standalone public file links cannot
discover sibling files and therefore do not support automatic sidecars.
